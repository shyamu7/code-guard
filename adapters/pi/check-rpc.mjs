// Verify host registration without an API key, prompt, project or model request.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

function verify(host, home) {
  const entry = fileURLToPath(new URL("../" + host + "/index.ts", import.meta.url));
  const record = join(home, "registered");
  const extension = join(home, "probe.ts");
  // Delegate registration to the actual extension API, recording successful calls only.
  writeFileSync(extension, `import { appendFileSync } from "node:fs";
import setup from ${JSON.stringify(entry)};
export default function probe(api) {
  setup({ on(name, handler) {
    api.on(name, handler);
    appendFileSync(${JSON.stringify(record)}, name + "\\n");
  } });
}
`);
  if (host === "omp") {
    mkdirSync(join(home, ".omp", "agent"), { recursive: true });
    writeFileSync(join(home, ".omp", "agent", "models.yml"), `providers:
  fixture:
    baseUrl: http://127.0.0.1:1/v1
    api: openai-completions
    apiKey: fixture
    models:
      - id: offline
        name: offline
`);
  }
  const flags = host === "omp" ? ["--cwd", home, "--no-lsp", "--no-rules", "--model", "fixture/offline"] : ["--no-mcp"];
  const result = spawnSync(host, ["--mode", "rpc", "--no-session", "--no-extensions",
    "--no-skills", "--no-context-files", ...flags, "-e", extension], {
    cwd: home, timeout: 20000, killSignal: "SIGKILL", encoding: "utf8",
    env: { HOME: home, PATH: process.env.PATH, PI_OFFLINE: "1", PI_SKIP_VERSION_CHECK: "1" },
    input: '{"type":"get_state","id":"probe"}\n',
  });
  if (result.error) throw result.error;
  assert.equal(result.status, 0, host + " exited " + result.status);
  const output = result.stdout.split("\n").filter(line => line.startsWith("{")).map(JSON.parse);
  assert.ok(output.some(msg => msg.command === "get_state" && msg.success), host + " RPC failed");
  assert.deepEqual(readFileSync(record, "utf8").trim().split("\n").sort(),
    ["agent_end", "agent_start", "session_shutdown"]);
  process.stdout.write(host + " RPC and hook registration passed\n");
}

const hosts = process.argv.length > 2 ? process.argv.slice(2) : ["pi", "omp"];
for (const host of hosts) {
  assert.ok(["pi", "omp"].includes(host));
  const home = mkdtempSync(join(tmpdir(), "code-guard-rpc-"));
  try {
    verify(host, home);
  } finally {
    rmSync(home, { recursive: true, force: true });
  }
}
