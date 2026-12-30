# Choose your host

For Codex, follow the [GitHub marketplace setup](README.md#install-in-codex). For other hosts, use the [v0.8.1 source tree](https://github.com/shyamu7/code-guard/tree/v0.8.1) for host adapters. Install the CLI from the **same source revision**. Keep the checkout and virtual environment outside the repository being reviewed. Use Python 3.12 and Git. Use Node 24 for the adapter tests.

| Host | Setup | What happens on new errors in block mode |
|---|---|---|
| [Codex](README.md#install-in-codex) | Bundled engine, five skills and optional hooks | Requests one continuation |
| [Claude Code](adapters/claude/README.md) | Plugin, one review skill and optional hooks | Requests one continuation |
| [OpenCode 1.x](adapters/opencode/README.md) | Server plugin | Advisory toast at idle |
| [Pi](adapters/pi/README.md) | Extension | Advisory notification |
| [Oh My Pi](adapters/omp/README.md) | Extension sharing Pi transport | Advisory notification |
| [DeepSeek Harness Web](adapters/dsh/README.md) | Web profile patch | Backend warning only |
| [Hermes CLI](adapters/hermes/README.md) | Local CLI plugin | Log warning only |

## Manual Codex installation

Use this alternative for a local source checkout. Both installation methods use the same marketplace ID. If it is already registered, check `codex plugin marketplace list` and keep the existing source.

On macOS or Linux, run these commands from a permanent checkout with Git, Python 3.12 and a plugin-capable Codex CLI. Skip the first line if the dedicated Python 3.12 environment already exists.

```sh
python3.12 -m venv "$HOME/.local/share/code-guard/venv"
"$HOME/.local/share/code-guard/venv/bin/python" -m pip install -r plugins/code-guard/requirements.txt
codex plugin marketplace add "$PWD"
codex plugin add code-guard@local-code-guard
```

Start a new session and run `$code-guard:doctor`. If you set `CODE_GUARD_PYTHON`, it takes precedence over the dedicated environment. Keep using the same checkout for updates.

## Shared setup for non-Codex adapters

In a trusted checkout on macOS or Linux, use an active dedicated virtual environment.

```sh
python -m pip install .
export CODE_GUARD_BIN="$(command -v code-guard)"
"$CODE_GUARD_BIN" --version
"$CODE_GUARD_BIN" turn --help
```

Keep the absolute executable in the launch environment. Do not resolve an executable from the target project. Follow **one** host guide above. To check a repository manually before enabling automation, enter its root and run `"$CODE_GUARD_BIN" check`. You can use this standalone CLI from any terminal.

## Turn checks

Automatic analysis defaults to off. Run the following in a disposable Git repository to try warnings. Substitute the host ID shown by `turn --help`.

```sh
git config --local codeguard.stop warn
"$CODE_GUARD_BIN" doctor --host opencode
```

Review the host logs and exercise a real turn before relying on delivery. Doctor reports the shared setting, the effective mode for the selected host and the expected state location in its own environment. With a shared setting of `block`, advisory hosts report `effective_mode=warn`. A host can supply a different data directory. The diagnostic cannot certify event delivery.

The setting is shared across integrations and linked worktrees. Use `git config --local codeguard.stop off` to stop checks for all of them or unload just one adapter. No integration automatically enables Git pre-commit. See [Git hooks and upgrades](plugins/code-guard/references/hooks.md), [installation for agents](INSTALL_FOR_AGENTS.md) and [tested scope](EVIDENCE.md).

## Run from source

Use Git and Python 3.12. Run these commands from the root of the Code Guard checkout. Python, TypeScript and Java use the standard library. The other languages use the pinned Tree-sitter packages. Reuse a trusted environment or create a dedicated one.

```sh
export CODE_GUARD_PYTHON="$HOME/.local/share/code-guard/venv/bin/python"
python3.12 -m venv "$HOME/.local/share/code-guard/venv"
"$CODE_GUARD_PYTHON" -m pip install -r plugins/code-guard/requirements.txt
guard="$PWD/plugins/code-guard/scripts/code_guard.py"
"$CODE_GUARD_PYTHON" -IB "$guard" --version
```

On Windows, run the following in PowerShell from the checkout.

```powershell
$env:CODE_GUARD_PYTHON = "$HOME\.local\share\code-guard\venv\Scripts\python.exe"
py -3.12 -m venv "$HOME\.local\share\code-guard\venv"
& $env:CODE_GUARD_PYTHON -m pip install -r plugins/code-guard/requirements.txt
$guard = (Resolve-Path plugins/code-guard/scripts/code_guard.py).Path
& $env:CODE_GUARD_PYTHON -IB $guard --version
```

Use the target repository's root for REPO and adjust src to the directory under review.

```sh
REPO=/path/to/repo
"$CODE_GUARD_PYTHON" -IB "$guard" doctor --repo "$REPO"
"$CODE_GUARD_PYTHON" -IB "$guard" check --repo "$REPO" --base HEAD
"$CODE_GUARD_PYTHON" -IB "$guard" audit src --repo "$REPO" --top 10
```
