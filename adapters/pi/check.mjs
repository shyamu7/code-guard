// Run with Node 24 or Bun. The fake CLI records the transport, never a model request.
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import pi from "./index.ts";
import omp from "../omp/index.ts";

const cwd = mkdtempSync(join(tmpdir(), "guard adapter "));
const bin = join(cwd, "guard stub");
const original = process.env.CODE_GUARD_BIN;
try {
  writeFileSync(bin, `#!/usr/bin/env node
const fs = require("node:fs");
const input = JSON.parse(fs.readFileSync(0, "utf8"));
fs.appendFileSync("calls", JSON.stringify([process.argv.slice(2), input]) + "\\n");
console.log(JSON.stringify(input.phase === "end" ? { decision: "block", reason: "check this" } : {}));
`, {mode: 0o700});

  for (const [host, setup] of [["pi", pi], ["omp", omp]]) {
    process.env.CODE_GUARD_BIN = bin;
    const calls = join(cwd, "calls");
    writeFileSync(calls, "");
    const events = new Map();
    const messagesSeen = [];
    setup({ on: (name, handler) => events.set(name, handler) });
    const fire = (name, id = "abc", messages = [], aborted = false) =>
      events.get(name)({ prompt: "private", messages }, {
        cwd: name === "agent_start" ? cwd : "/changed", signal: { aborted },
        sessionManager: { getSessionId: () => id },
        ui: { notify: msg => messagesSeen.push(msg) },
      });
    await fire("agent_end");
    await fire("agent_start", " ");
    await Promise.all(["agent_start", "agent_start", "agent_end", "agent_end"].map(name => fire(name)));
    await fire("agent_start");
    await fire("agent_start", "second");
    await fire("session_shutdown");
    await fire("agent_end");
    await fire("agent_end", "second", [
      { role: "assistant", stopReason: "error" }, { role: "assistant", stopReason: "stop" },
    ]);
    for (const reason of ["aborted", "error"]) {
      await fire("agent_start");
      await fire("agent_end", "abc", [{ role: "assistant", stopReason: reason, content: "private" }]);
    }
    await fire("agent_start");
    await fire("agent_end", "abc", [], true);
    const log = readFileSync(calls, "utf8").trim().split("\n").map(line => JSON.parse(line));
    const expected = (phase, session_id = "abc") => [["turn", "--host", host], { phase, session_id, cwd }];
    assert.deepEqual(log, [
      expected("start"), expected("end"),
      expected("start"), expected("start", "second"), expected("cancel"), expected("end", "second"),
      expected("start"), expected("cancel"), expected("start"), expected("cancel"),
      expected("start"), expected("cancel"),
    ]);
    assert.deepEqual(messagesSeen, ["check this", "check this"]);
    process.env.CODE_GUARD_BIN = "./untrusted";
    await fire("agent_start");
    assert.match(messagesSeen.at(-1), /CODE_GUARD_BIN/);
    await fire("agent_end");
    assert.equal(messagesSeen.length, 3);
    process.env.CODE_GUARD_BIN = bin;
    await fire("agent_start");
    await fire("agent_end");
    assert.equal(messagesSeen.at(-1), "check this");
    process.stdout.write(host + " transport passed\n");
  }
} finally {
  if (original === undefined) delete process.env.CODE_GUARD_BIN;
  else process.env.CODE_GUARD_BIN = original;
  rmSync(cwd, { recursive: true, force: true });
}
