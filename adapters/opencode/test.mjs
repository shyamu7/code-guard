import { strict as assert } from "node:assert"
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises"
import { tmpdir } from "node:os"
import { join } from "node:path"
import test from "node:test"
import codeGuard from "./code-guard.mjs"

test("OpenCode 1.x session boundary, ordering, isolation and failure handling",
  { skip: process.platform === "win32" }, async t => {
    const directory = await mkdtemp(join(tmpdir(), "code guard "))
    const binary = join(directory, "fixture command")
    t.after(() => rm(directory, { recursive: true, force: true }))
    const original = process.env.CODE_GUARD_BIN
    t.after(() => {
      if (original === undefined) delete process.env.CODE_GUARD_BIN
      else process.env.CODE_GUARD_BIN = original
    })
    const messages = []
    const client = { tui: { showToast: async ({ body }) => messages.push(body.message) } }
    process.env.CODE_GUARD_BIN = "relative"
    await assert.rejects(codeGuard({ client, directory }), /absolute/)
    process.env.CODE_GUARD_BIN = binary
    await writeFile(binary, `#!/bin/sh
[ "$*" = "turn --host opencode" ] || exit 2
cat >> events
printf '\\n' >> events
tail -1 events | grep -q '"phase":"end"' && echo '{"decision":"block","reason":"review"}' || echo '{}'
`, { mode: 0o755 })
    const hooks = await codeGuard({ client, directory })
    const begin = sessionID => hooks["chat.message"]({ sessionID }, { parts: [{ text: "private" }] })
    const emit = (type, sessionID) => hooks.event({
      event: { type, properties: { sessionID, status: { type: "idle" } } },
    })
    await emit("session.idle", "unknown")
    await Promise.all([begin("one"), begin("one"), emit("session.status", "one")])
    await emit("session.idle", "one")
    await begin("two")
    await begin("three")
    await emit("session.error", "two")
    await emit("session.idle", "two")
    await hooks.dispose()
    const events = (await readFile(join(directory, "events"), "utf8")).trim().split("\n").map(JSON.parse)
    assert.deepEqual(events, [
      ["one", "start"], ["one", "end"], ["two", "start"],
      ["three", "start"], ["two", "cancel"], ["three", "cancel"],
    ].map(([session_id, phase]) => ({ session_id, phase, cwd: directory })))
    assert.deepEqual(messages, ["review"])
    await writeFile(binary, "#!/bin/sh\nexit 2\n")
    await begin("failed")
    assert.match(messages.at(-1), /unavailable/)
  })
