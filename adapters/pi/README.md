# Pi and Oh My Pi

Use a trusted checkout and an installed Code Guard CLI with the `turn` command. Keep both adapter directories together. Run these commands from the Code Guard checkout, then launch one host in the repository to check.

```sh
export CODE_GUARD_BIN="$(command -v code-guard)"
"$CODE_GUARD_BIN" turn --help
adapters="$PWD/adapters"
cd /path/to/target
git config --local codeguard.stop warn
pi -e "$adapters/pi/index.ts"
# Or use Oh My Pi instead
omp --cwd "$PWD" -e "$adapters/omp/index.ts"
```

The setting applies to other worktrees and hosts sharing the repository config. Skip the config command if already configured. To stop using the adapter, omit `-e` on the next launch. To disable all turn checks for this repository use `git config --local codeguard.stop off`.

Both hosts use `agent_start` and `agent_end` around one **agent run**. Retries and follow-ups can each trigger another run. Repeated starts keep the original baseline, and an end without a start does nothing. Events run in order per session, using the working directory recorded at start. An aborted signal, an assistant's final `aborted` or `error` stop reason, or a shutdown cancels the pending check. A later successful run starts fresh. The adapter sends only the phase, session ID and working directory. It displays findings through `ctx.ui.notify` in interactive sessions. Even in block mode it only warns. No follow-up prompt is sent. A headless client may not surface notifications.

## Verification

Run `node adapters/pi/check.mjs` on POSIX with Node 24. The synthetic fixture exercises both registrations, the CLI wire format, duplicates, concurrent sessions, aborts, shutdown, warnings and recovery from invalid executable paths.

To verify registration with installed hosts, run `node adapters/pi/check-rpc.mjs` on POSIX, or append `pi` or `omp` to check a single host. The probe needs trusted host executables on PATH. It creates a temporary home, loads a probe that delegates registration to the real extension API, checks all three event handlers and requests RPC `get_state`. Oh My Pi needs a model configured at startup, so the probe supplies an offline placeholder pointing at loopback. No API credentials or model requests are required. Registration and RPC health alone cannot verify interactive notifications.

For an interactive check, ask the agent to introduce a seven-argument Python function in a disposable Git repository and look for a `param-count` warning when the run finishes.

[Pi extensions](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/extensions.md) · [Oh My Pi](https://github.com/can1357/oh-my-pi)
