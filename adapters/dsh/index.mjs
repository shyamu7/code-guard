import { execFile } from "node:child_process"
import { isAbsolute } from "node:path"

export const name = "code-guard"
export const inject = ["workingDirectory"]

async function check(binary, cwd, session_id, phase) {
  const output = await new Promise((resolve, reject) => {
    const child = execFile(binary, ["turn", "--host", "dsh"], {
      cwd, timeout: 12000, maxBuffer: 65536, windowsHide: true,
    }, (error, stdout) => error ? reject(error) : resolve(stdout))
    child.stdin.on("error", reject)
    child.stdin.end(JSON.stringify({ cwd, session_id, phase }))
  })
  const reply = JSON.parse(output)
  const message = reply.systemMessage || reply.reason
  if (message) console.warn("[Code Guard]", message)
}

export function apply(ctx) {
  const binary = process.env.CODE_GUARD_BIN
  if (!binary || !isAbsolute(binary)) {
    console.warn("[Code Guard] Set CODE_GUARD_BIN to a trusted absolute path.")
    return
  }
  const turns = new Map()
  const failed = () => console.warn("[Code Guard] Check unavailable. Run code-guard doctor.")

  function finish(key, phase) {
    const pending = turns.get(key)
    turns.delete(key)
    if (!pending) return
    return pending.started.then(ok => ok && check(binary, pending.cwd, key, phase)).catch(failed)
  }

  ctx.on("session/disposed", session => {
    const cancellations = []
    for (const [key, turn] of turns) {
      if (turn.sessionId === session.id) cancellations.push(finish(key, "cancel"))
    }
    return Promise.all(cancellations)
  })

  ctx.on("session/event", (session, event) => {
    if (event.type !== "turn/start" && event.type !== "turn/end") return
    const key = JSON.stringify([session.id, event.data.turn])
    const local = !ctx.workingDirectory.host(session)
    const cwd = local && ctx.workingDirectory.get(session)
    if (event.type === "turn/start") {
      if (turns.has(key) || !cwd || !isAbsolute(cwd)) return
      // Publication is synchronous. Order I/O without blocking the host event loop.
      const started = check(binary, cwd, key, "start").then(() => true, () => {
        failed()
        return false
      })
      turns.set(key, { sessionId: session.id, cwd, started })
      return started
    }
    const same = cwd && cwd === turns.get(key)?.cwd
    return finish(key, same && event.data.reason?.kind === "completed" ? "end" : "cancel")
  })
}
