# Turn adapter contract

Invoke the installed `CODE_GUARD_BIN` directly with arguments `turn --host <id>`. Resolve it from the trusted launch environment. Never interpolate paths, prompts or tool arguments into a shell command. Supported identifiers are `codex`, `claude-code`, `opencode`, `pi`, `omp`, `dsh` and `hermes`. A recognized ID identifies a protocol namespace. See [evidence](EVIDENCE.md) for actual host coverage.

## Input

Write one UTF-8 JSON object to stdin and close the pipe.

```json
{"phase":"start","session_id":"example","cwd":"/absolute/path/to/project"}
```

Use a stable, nonempty session identifier and the same absolute working directory for both events. Exclude prompt text, credentials and message history. Only Codex and Claude Code accept native payloads with `--native`. Their adapters consume the native payload locally and extract the event name, session, cwd and recursion flag.

| Phase | Effect |
|---|---|
| `start` | Capture the baseline before editing. Await the CLI where the host permits. |
| `end` | Consume the pending baseline once. No baseline means no finding. |
| `cancel` | Remove this key's state without reviewing changes. |

Outside a Git worktree or with `codeguard.stop` off, no analysis runs. A cancelled run, a duplicate end and an unchanged diff must not request another turn. A malformed mode invalidates the pending baseline and reports a diagnostic. Never start a second analysis loop from a continuation. Serialize each session's events and cancel pending work where the host provides a cancellation signal.

## Output

| Output | Meaning |
|---|---|
| `{}` | No feedback. Native adapters may emit no bytes. |
| `{"systemMessage":"…"}` | Display an advisory or diagnostic. |
| `{"decision":"block","reason":"…"}` | Only Codex and Claude Code may receive this response. Never request a second continuation. |

Even in block mode, the engine sends only a system message to the other five hosts. A successful normalized invocation exits 0. Invalid input or processing errors exit 2 and write diagnostics to stderr. Native hook errors are reported as non-blocking diagnostics. Treat a timeout, failed executable or invalid response as an unavailable check. Do not report success or retry automatically.

## Storage and testing

Use an absolute `CODE_GUARD_DATA` for isolation. Codex's `PLUGIN_DATA` and Claude Code's `CLAUDE_PLUGIN_DATA` take precedence in their own hosts. The fallback is `~/.local/share/code-guard`. Files live under `turns/`. Keep these directories outside target repositories. Doctor reports its process environment, never proof of actual delivery.

Exercise the [contract tests](plugins/code-guard/tests/test_turn.py), one isolated host load, and a real CLI invocation with synthetic findings. Document any missing stage in [EVIDENCE.md](EVIDENCE.md).
