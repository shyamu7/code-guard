# Choose your host

Use the [v0.8.0 source tree](https://github.com/ywu73/code-guard/tree/v0.8.0) for host adapters. Install the CLI from the **same source revision**. The v0.5.0 CLI lacks the turn command. Keep the checkout and virtual environment outside the repository being reviewed. Use Python 3.12 and Git. Use Node 24 for the adapter tests.

| Host | Setup | What happens on new errors in block mode |
|---|---|---|
| [Codex](README.md#install-in-codex) | Bundled engine, five skills and optional hooks | Requests one continuation |
| [Claude Code](adapters/claude/README.md) | Plugin, one review skill and optional hooks | Requests one continuation |
| [OpenCode 1.x](adapters/opencode/README.md) | Server plugin | Advisory toast at idle |
| [Pi](adapters/pi/README.md) | Extension | Advisory notification |
| [Oh My Pi](adapters/omp/README.md) | Extension sharing Pi transport | Advisory notification |
| [DeepSeek Harness Web](adapters/dsh/README.md) | Web profile patch | Backend warning only |
| [Hermes CLI](adapters/hermes/README.md) | Local CLI plugin | Log warning only |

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
