// Run in a disposable Git repository with an installed CLI. No live agents or credentials.
import assert from "node:assert/strict"
import { execFileSync } from "node:child_process"
import { readdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import { join, isAbsolute } from "node:path"
import openCode from "./opencode/code-guard.mjs"
import pi from "./pi/index.ts"
import omp from "./omp/index.ts"
import { apply } from "./dsh/index.mjs"

const base = mkdtempSync(join(tmpdir(), "code guard "))
const cwd = join(base, "work")
const messages = []
const sessionID = "demo"
const session = { id: sessionID }
const report = message => messages.push(message)

async function check(name, start, end) {
  const file = join(cwd, "example.py")
  writeFileSync(file, "def f(): return 1\n")
  await start()
  writeFileSync(file, "def bad(a,b,c,d,e,f,g): return 7\n")
  await end()
  await end()
  assert.equal(messages.length, 1, name)
  assert.match(messages.pop(), /param-count/)
  process.stdout.write(name + " reported exactly one new finding\n")
}

async function checkEditors() {
  const client = { tui: { showToast: ({ body }) => report(body.message) } }
  const hooks = await openCode({ directory: cwd, client })
  await check("OpenCode", () => hooks["chat.message"]({ sessionID }),
    () => hooks.event({ event: { type: "session.idle", properties: { sessionID } } }))
  for (const [name, attach] of [["Pi", pi], ["Oh My Pi", omp]]) {
    const handlers = new Map()
    attach({ on: (key, fn) => handlers.set(key, fn) })
    const ctx = { cwd, sessionManager: { getSessionId: () => sessionID }, ui: { notify: report } }
    await check(name, () => handlers.get("agent_start")({}, ctx), () => handlers.get("agent_end")({}, ctx))
  }
}

async function checkDsh() {
  const listeners = new Map()
  let current = cwd
  const original = console.warn
  try {
    console.warn = (_, message) => report(message)
    apply({ on: (key, fn) => listeners.set(key, fn),
      workingDirectory: { host: () => undefined, get: () => current } })
    const send = (type, turn, kind) => listeners.get("session/event")(session, { type, data: { turn, reason: { kind } } })
    await check("DSH", () => send("turn/start", 1), () => send("turn/end", 1, "completed"))
    await send("turn/start", 2)
    writeFileSync(join(cwd, "new.py"), "def bad(a,b,c,d,e,f,g): return 0\n")
    await send("turn/end", 2, "interrupted")
    await send("turn/start", 3)
    writeFileSync(join(cwd, "later.py"), "def bad(a,b,c,d,e,f,g): return 0\n")
    current = base
    await send("turn/end", 3, "completed")
    current = cwd
    await send("turn/start", 4)
    await listeners.get("session/disposed")(session)
    await send("turn/end", 4, "completed")
    assert.deepEqual(messages, [])
    assert.deepEqual(readdirSync(join(process.env.CODE_GUARD_DATA, "turns")), [])
  } finally {
    console.warn = original
  }
}

try {
  assert.ok(isAbsolute(process.env.CODE_GUARD_BIN || ""), "Set CODE_GUARD_BIN")
  for (const key of ["GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"]) delete process.env[key]
  process.env.CODE_GUARD_DATA = join(base, "state")
  execFileSync("git", ["init", "-q", cwd])
  execFileSync("git", ["config", "--local", "codeguard.stop", "block"], { cwd })
  await checkDsh()
  await checkEditors()
} finally {
  rmSync(base, { recursive: true, force: true })
}
