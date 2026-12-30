# OpenCode 1.x

This [server plugin](https://opencode.ai/docs/plugins/) displays an advisory toast for new findings at session idle. It cannot block a turn. Use the Git pre-commit hook separately if you need a commit gate. This adapter targets the V1 API. OpenCode 2.x has not been verified.

## Install

Use a trusted, stable Code Guard checkout and a Python 3.12 virtual environment containing the CLI from this branch. The v0.5.0 release does not include the turn command. Run these commands from the checkout root.

```sh
python -m pip install .
export CODE_GUARD_BIN="$(command -v code-guard)"
"$CODE_GUARD_BIN" turn --help
node -p 'require("node:url").pathToFileURL("adapters/opencode/code-guard.mjs").href'
```

The last command prints the file URL. Node is only needed for that convenience command and the fixture tests. Append the URL to the existing `plugin` array in your trusted OpenCode configuration. Do not overwrite unrelated settings. The entry looks like this.

```json
{
  "plugin": ["file:///absolute/path/to/code-guard/adapters/opencode/code-guard.mjs"]
}
```

Launch OpenCode from the same shell, or supply the absolute `CODE_GUARD_BIN` in its server environment. Use a trusted executable outside the project being reviewed. Restart an existing server to load changes.

In the target Git repository, run `git config --local codeguard.stop warn` to opt in. This setting is shared across Code Guard integrations and linked worktrees. With the setting off, the adapter still passes event metadata to the CLI, but analysis is skipped. A shared setting of `block` still produces only a warning here.

## Behavior and verification

- The first `chat.message` starts the baseline. Further messages before idle share it. The first idle signal from `session.status` or `session.idle` ends it. Session error, deletion or plugin disposal cancel pending work.
- The adapter sends only phase, session ID and working directory on stdin. It passes no prompt or conversation text. Each CLI invocation has a 12-second timeout. Failures display a generic diagnostic. A headless server may have no interactive toast recipient.
- Run `node --test adapters/opencode/test.mjs` with Node 20+ on macOS or Linux. The fixture exercises the adapter with a temporary CLI and simulated events. For a live check, start a turn in a disposable Git repository and introduce a new seven-parameter Python function. Look for a `param-count` warning at idle.
- To remove this integration, remove only its file URL from the plugin array and restart OpenCode. Change the shared Git setting only if all integrations should stop checking.
