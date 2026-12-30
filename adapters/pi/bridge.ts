// Pi and Oh My Pi expose the same run boundaries. No model messages cross this bridge.
import { execFile } from "node:child_process";
import { isAbsolute } from "node:path";

type Phase = "start" | "end" | "cancel";
type Host = "pi" | "omp";
type Context = {
  cwd: string;
  signal?: { aborted: boolean };
  sessionManager: { getSessionId(): string };
  ui: { notify(message: string, level: "warning"): void };
};
type RunEvent = { messages?: { role?: string; stopReason?: string }[] };
type Handler = (event: RunEvent, ctx: Context) => Promise<void>;
type Extension = { on(name: "agent_start" | "agent_end" | "session_shutdown", fn: Handler): void };
type Request = { phase: Phase; session_id: string; cwd: string };

function run(host: Host, data: Request): Promise<string> {
  const bin = process.env.CODE_GUARD_BIN;
  if (!bin || !isAbsolute(bin)) throw new Error("Invalid CODE_GUARD_BIN");
  return new Promise((resolve, reject) => {
    const child = execFile(bin, ["turn", "--host", host], {
      cwd: data.cwd, timeout: 12000, maxBuffer: 65536, encoding: "utf8",
    }, (error, stdout) => error ? reject(error) : resolve(stdout));
    child.stdin?.on("error", reject);
    child.stdin?.end(JSON.stringify(data));
  });
}

function showResult(ctx: Context, reply: { decision?: string; reason?: string; systemMessage?: string }) {
  const note = reply.decision === "block" ? reply.reason : reply.systemMessage;
  if (typeof note === "string" && note) ctx.ui.notify(note, "warning");
}

function interrupted(event: RunEvent, ctx: Context) {
  if (ctx.signal?.aborted) return true;
  // Ignore earlier failed attempts when the final assistant message succeeded.
  const last = event.messages?.findLast(message => message.role === "assistant");
  return last?.stopReason === "aborted" || last?.stopReason === "error";
}

export function attach(api: Extension, host: Host) {
  const active = new Map<string, string>();
  const jobs = new Map<string, Promise<void>>();

  async function send(phase: Phase, id: string, cwd: string, ctx: Context) {
    if (phase === "start" && active.has(id)) return;
    const directory = phase === "start" ? cwd : active.get(id);
    if (!directory || !isAbsolute(directory)) return;
    active.delete(id);
    try {
      const reply = JSON.parse(await run(host, { phase, session_id: id, cwd: directory }));
      if (phase === "start") active.set(id, directory);
      showResult(ctx, reply);
    } catch {
      ctx.ui.notify("Code Guard check unavailable. Verify CODE_GUARD_BIN and run code-guard doctor.", "warning");
    }
  }

  // Serialize only a single session. An end can arrive before the baseline process exits.
  const handle = (requested: Phase): Handler => async (event, ctx) => {
    const id = ctx.sessionManager.getSessionId();
    if (!id?.trim()) return;
    const cwd = ctx.cwd;
    const phase = requested === "end" && interrupted(event, ctx) ? "cancel" : requested;
    const previous = jobs.get(id) ?? Promise.resolve();
    const next = previous.then(() => send(phase, id, cwd, ctx));
    jobs.set(id, next);
    try {
      await next;
    } finally {
      if (jobs.get(id) === next) jobs.delete(id);
    }
  };
  api.on("agent_start", handle("start"));
  api.on("agent_end", handle("end"));
  api.on("session_shutdown", handle("cancel"));
}
