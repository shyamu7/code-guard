import { existsSync, readdirSync, writeFileSync } from "node:fs"
import { join } from "node:path"
import { setTimeout as pause } from "node:timers/promises"

export const name = "guard-probe"
export const inject = ["workingDirectory", "sessions", "sessionData"]

async function waitForState(expected) {
  const dir = join(process.env.CODE_GUARD_DATA, "turns")
  for (let retry = 0; retry < 100; retry++) {
    const pending = existsSync(dir) && readdirSync(dir).some(file => file.endsWith(".json"))
    if (pending === expected) return
    await pause(50)
  }
  throw new Error("Unexpected turn state")
}

async function exercise(ctx) {
  const data = await ctx.sessionData.create("code-guard-fixture")
  const session = ctx.sessions.prepare(data, { mode: "create" })
  await data.flush()
  const release = ctx.sessions.enter(session)
  try {
    ctx.sessions.announce(session)
    if (ctx.workingDirectory.get(session) !== process.cwd()) throw new Error("Unexpected workspace")
    session.append("turn/start", { turn: 1 })
    await waitForState(true)
    writeFileSync("example.py", "def f(a,b,c,d,e,f,g): return 7\n", { flag: "wx" })
    session.append("turn/end", { turn: 1, reason: { kind: "completed" } })
    await waitForState(false)
    session.append("turn/start", { turn: 2 })
    await waitForState(true)
  } finally {
    release()
    await data.close()
  }
  await waitForState(false)
}

export function apply(ctx) {
  if (process.env.CODE_GUARD_TEST_DIR !== process.cwd()) throw new Error("Use the isolated test launcher")
  setTimeout(() => exercise(ctx).then(
    () => console.warn("GUARD_PROBE_OK"),
    () => console.warn("GUARD_PROBE_FAILED"),
  ), 600)
}
