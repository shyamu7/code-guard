import { execFile } from "node:child_process"
import { isAbsolute } from "node:path"

function invoke(binary, cwd, sessionID, phase) {
  return new Promise((resolve, reject) => {
    const options = { cwd, timeout: 12000, maxBuffer: 65536, windowsHide: true }
    const child = execFile(binary, ["turn", "--host", "opencode"], options, (error, stdout) => {
      if (error) reject(error)
      else resolve(stdout)
    })
    child.stdin.on("error", reject)
    child.stdin.end(JSON.stringify({ phase, session_id: sessionID, cwd }))
  })
}

function terminalEvent({ type, properties }) {
  if (type === "session.deleted") return [properties.info.id, "cancel"]
  if (type === "session.error") return [properties.sessionID, "cancel"]
  if (type === "session.idle" || (type === "session.status" && properties.status.type === "idle")) {
    return [properties.sessionID, "end"]
  }
  return []
}

// OpenCode 1.x server plugin. Idle notifications cannot veto completion.
export default async function codeGuard({ directory, client }) {
  const binary = process.env.CODE_GUARD_BIN
  if (!binary || !isAbsolute(binary) || !isAbsolute(directory)) {
    throw new Error("Code Guard needs an absolute CODE_GUARD_BIN and project directory")
  }
  const pending = new Set()
  const jobs = new Map()

  async function check(id, phase) {
    let message
    try {
      const result = JSON.parse(await invoke(binary, directory, id, phase))
      message = result.decision === "block" ? result.reason : result.systemMessage
      if (phase === "start") pending.add(id)
    } catch {
      pending.delete(id)
      message = "Check unavailable. Verify CODE_GUARD_BIN and run code-guard doctor."
    }
    if (message) {
      const body = { title: "Code Guard", message, variant: "warning", duration: 8000 }
      try {
        await client.tui.showToast({ body })
      } catch {
        process.stderr.write("Code Guard could not deliver an OpenCode warning.\n")
      }
    }
  }

  async function enqueue(id, phase) {
    if (!id || !phase) return
    const previous = jobs.get(id) ?? Promise.resolve()
    const next = previous.then(async () => {
      if (phase === "start" ? pending.has(id) : !pending.delete(id)) return
      await check(id, phase)
    })
    jobs.set(id, next)
    try {
      await next
    } finally {
      if (jobs.get(id) === next) jobs.delete(id)
    }
  }

  return {
    "chat.message": ({ sessionID }) => enqueue(sessionID, "start"),
    event: ({ event }) => enqueue(...terminalEvent(event)),
    dispose: async () => {
      await Promise.allSettled(jobs.values())
      await Promise.all([...pending].map(id => enqueue(id, "cancel")))
    },
  }
}
