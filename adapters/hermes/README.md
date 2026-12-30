# Hermes CLI observer

Code Guard checks local CLI turns and logs warnings. It never injects a prompt, starts another turn or blocks the reply, even when another host has set `codeguard.stop` to `block`. It ignores non-CLI starts. Use a trusted installation of Code Guard that supports `turn --host hermes`, plus a Hermes version with `ctx.session_cwd()`.

## Install

From the Code Guard checkout, use the profile you intend to run. Keep the same exported executable path when launching Hermes. The commands below create a new plugin directory and stop if it already exists.

```sh
export CODE_GUARD_BIN="$(command -v code-guard)"
"$CODE_GUARD_BIN" turn --host hermes --help
plugins="${HERMES_HOME:-$HOME/.hermes}/plugins"
mkdir -p "$plugins" &&
  mkdir "$plugins/code-guard" &&
  cp adapters/hermes/plugin.yaml adapters/hermes/__init__.py "$plugins/code-guard/" &&
  hermes plugins enable code-guard
hermes plugins list
```

Start a fresh Hermes CLI session in a disposable Git repository after setting `git config --local codeguard.stop warn` there. The setting is shared with other hosts and worktrees. Introduce a new seven-argument Python function in a turn. Look for a `param-count` warning in the Hermes logs. Logging visibility depends on Hermes settings.

Run `hermes plugins disable code-guard` to stop only this adapter. Restart the session. To turn off all Code Guard turn checks in the repository, use `git config --local codeguard.stop off`.

## Lifecycle

- `pre_llm_call` starts a baseline with the session ID and recorded workspace. Only the phase, workspace and session ID go to the CLI. Prompt text and conversation history stay out of the request.
- A matching `on_session_end` compares the result when the turn completes. Interrupted, failed and unfinished turns cancel the pending baseline. A newer start supersedes the previous pending turn.
- An end event with a different turn ID is ignored. If an older host omits IDs at both boundaries, late events in the same session cannot be distinguished. The adapter keeps pending IDs in memory; restart with a fresh turn after a crash.
- Invalid executable paths, timeouts and malformed CLI replies generate a diagnostic. A failed check is never evidence that the code passed.

## Reproduce without a model

Run `python -IB adapters/hermes/check.py` for the transport fixture. For actual plugin discovery and hook dispatch, provide an upstream Hermes source tree and its Python environment. The example below uses the [tested revision](https://github.com/NousResearch/hermes-agent/tree/ce83d7d1db9ca569cdf5137d5a94a560175f9f4e) with Python 3.14 on macOS. Run from the Code Guard root. This creates a temporary source checkout and a separate environment with the imports needed for the loader.

```sh
scratch="$(mktemp -d)"
git clone --filter=blob:none https://github.com/NousResearch/hermes-agent.git "$scratch/hermes"
git -C "$scratch/hermes" checkout --detach ce83d7d1db9ca569cdf5137d5a94a560175f9f4e
uv venv --python 3.14 "$scratch/env"
uv pip install --python "$scratch/env/bin/python" pyyaml rich prompt_toolkit python-dotenv requests \
  packaging pydantic httpx platformdirs ruamel.yaml click termcolor cryptography croniter \
  jinja2 setuptools tenacity python-dateutil
"$scratch/env/bin/python" -IB adapters/hermes/verify_host.py "$scratch/hermes" "$CODE_GUARD_BIN"
```

The test creates an isolated profile and repository. It checks discovery as an enabled user plugin, two registered hooks, detection of a real code change, duplicate starts, late completion, interruption and failure. It dispatches synthetic events through the [upstream plugin manager](https://github.com/NousResearch/hermes-agent/blob/ce83d7d1db9ca569cdf5137d5a94a560175f9f4e/hermes_cli/plugins.py) to the real CLI. The upstream CLI enable, list and disable commands were also checked in a separate temporary profile. No model or gateway request was tested.
