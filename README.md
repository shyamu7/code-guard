<p align="center">
  <img src="plugins/code-guard/assets/icon.svg" width="104" alt="Code Guard">
</p>
<h1 align="center">Code Guard</h1>
<p align="center">
  <a href="https://github.com/shyamu7/code-guard/releases/latest"><img src="https://img.shields.io/github/v/release/shyamu7/code-guard?style=flat-square&amp;color=7356d9" alt="Release"></a>
  <a href="https://github.com/shyamu7/code-guard/actions/workflows/test.yml"><img src="https://img.shields.io/github/actions/workflow/status/shyamu7/code-guard/test.yml?branch=main&amp;style=flat-square&amp;label=CI" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-283353?style=flat-square" alt="MIT"></a>
  <img src="https://img.shields.io/badge/languages-6-087568?style=flat-square" alt="6 languages">
  <img src="https://img.shields.io/badge/agents-7-335bc0?style=flat-square" alt="7 coding agents">
</p>
<p align="center">
  <strong>Review Git diffs and spot over-splitting in AI refactors.</strong><br>
  Run locally in seven coding agents or from the command line.
</p>
<p align="center">
  <a href="#supported-agents">Agents</a> · <a href="#quick-start">Quick start</a> · <a href="#standalone-cli">CLI</a> · <a href="#examples">Examples</a> · <a href="README.zh-CN.md">简体中文</a>
</p>

## Complexity fell from 4 to 2. Is the code easier to change?

A refactor splits one shipping function into four. Peak complexity drops from 4 to 2, but changing the free shipping threshold now takes three calls to reach `step3`.

![Peak complexity falls from 4 to 2. Decisions stay at 3, functions grow from 1 to 4 and lines from 8 to 20.](assets/readme/refactor.svg)

The default diff check passes. Comparing against a pre-refactor baseline gives **five advisories**. The same three decisions now span four functions. [Reproduce the comparison](#follow-the-shipping-fee)

## Supported agents

| Installation guide | Integration | New errors in `block` mode |
|---|---|---|
| [Codex](README.md#install-in-codex) | Bundled engine, five skills and optional hooks | Requests one continuation |
| [Claude Code](adapters/claude/README.md) | Plugin, one review skill and optional hooks | Requests one continuation |
| [OpenCode 1.x](adapters/opencode/README.md) | Server plugin | Advisory toast at idle |
| [Pi](adapters/pi/README.md) | Extension | Advisory notification |
| [Oh My Pi](adapters/omp/README.md) | Extension sharing Pi transport | Advisory notification |
| [DeepSeek Harness Web](adapters/dsh/README.md) | Web profile patch | Backend warning only |
| [Hermes CLI](adapters/hermes/README.md) | Local CLI plugin | Log warning only |

For agents other than Codex, [install the CLI from the same checkout](INSTALL.md#shared-setup-for-non-codex-adapters) as the adapter. [Tested capabilities](EVIDENCE.md)

## Quick start

### Install in Codex

With Git, Python 3.12 and a plugin-capable Codex CLI, install directly from GitHub. Codex manages the checkout.

```sh
codex plugin marketplace add shyamu7/code-guard
codex plugin add code-guard@local-code-guard
```

Open a new Codex session in your project and run `$code-guard:doctor`. Python, TypeScript and Java use the standard library. For Rust, Swift and JavaScript, the skill can install the pinned parsers in a dedicated environment with your approval. The CLI command `code-guard doctor` only diagnoses issues. [Manual setup for a local checkout](INSTALL.md#manual-codex-installation)

With the **0.9.1 development build**, run `code-guard compare --base HEAD --target src` to review a working directory without a saved snapshot. Use a branch or ancestor such as `main` or `HEAD~3` to include committed changes. The release wheel below is still 0.8.1.

When turn checks are enabled, the development build reviews new extractions against the start of the turn. Structural findings are advisory even in block mode. A Git comparison shows cumulative changes and can include work from earlier turns.

**Before editing**, ask `$code-guard:refactor Capture a baseline for src and wait.` After editing, ask the same session to compare against that baseline.

### Standalone CLI

With Git on PATH, activate a Python 3.12 virtual environment. Run the following in the repository you want to check.

```sh
python -m pip install https://github.com/shyamu7/code-guard/releases/download/v0.8.1/code_guard_cli-0.8.1-py3-none-any.whl
code-guard check
```

[Windows and source setup](INSTALL.md#run-from-source) · [Upgrades and hook maintenance](plugins/code-guard/references/hooks.md)

## How checks work

![Review a Git diff, run check, inspect the findings and check again.](assets/readme/workflow.svg)

New code is checked against thresholds. For existing functions already over a limit, look for metrics that got worse. Use `audit` to review the entire target.

Automatic turn checks default to **off**. In Codex, review and trust the plugin hooks first. Run `git config --local codeguard.stop warn` in your project for reminders. Use `block` for the behavior above or `off` to disable checks. This setting applies across agents and linked worktrees.

On systems with `/usr/bin/jq`, the Codex launcher can skip Python for disabled checks when no turn is pending. Other systems use the Python fallback. [Run the local performance benchmark](evals/README.md#performance-regression-check).

For a separate Git pre-commit check, run `code-guard install-hook` in the primary worktree. It checks staged changes and affects worktrees sharing that hook directory. The launcher requires POSIX and Bash.

<details>
<summary>Scope, profiles and exit codes</summary>

- Use `--staged` to check the index or `--base <ref>` to compare the working tree with a Git reference. Keep `--staged` separate from `--base`, `--files` and `--config`.
- Choose a profile with `--mode`. The fast profile skips dependency analysis, standard checks nearby modules and full expands the dependency graph across the repository.
- `check` exits 0 for no blocking findings, 1 for errors and 2 for invalid arguments, environment or configuration. Verify the checked file list.

</details>

## Language support

| Language | Files | Examples and limits |
|---|---|---|
| Python | .py | AST checks for mutable defaults and bare except clauses |
| TypeScript | .ts, .tsx | Heuristics for explicit any and empty promise handlers, without type resolution |
| Java | .java | Heuristics for unbounded executors and date patterns, without compilation |
| Rust | .rs | Checks unwrap, unsafe and dbg! calls without expanding macros |
| Swift | .swift | Checks forced casts and unwraps. Module imports do not establish file-level cycles |
| JavaScript | .js, .user.js, .jsx, .mjs, .cjs | Checks eval and empty handlers. Implicit globals may be missed |

Start with the [Rust](plugins/code-guard/examples/rust.yml), [Swift](plugins/code-guard/examples/swift.yml) or [userscript](plugins/code-guard/examples/userscript.yml) example. Review the settings before copying one to `.code-guard.yml` in your repository root. Use `code-guard doctor` to check the configuration. An audit exits with status 2 if its target is missing or no supported files remain after exclusions.

## Codex skills and CLI

| Skill | Ask Codex |
|---|---|
| `$code-guard:check` | Review my diff. Show only new findings with line numbers. |
| `$code-guard:audit` | Which three functions in src would you refactor first and why? |
| `$code-guard:refactor` | Capture a baseline for src now. Wait for my edits before comparing. |
| `$code-guard:onboard` | Suggest exclusions and layer rules for this project before editing. |
| `$code-guard:doctor` | Check parser availability, project settings and Git hooks. |

Use `check` for your diff, `audit` for a directory and `doctor` for setup issues. Replace `src` with your source directory.

```sh
code-guard doctor
code-guard check
code-guard audit src --top 5
```

## Examples

### Rust

Two lines of Rust read and print the service port. If `PORT` is missing, `unwrap()` panics. The temporary `dbg!` also prints the value to stderr.

![Default check summary with rust-dbg and rust-unwrap, two warnings and exit code 0.](assets/readme/terminal.svg)

Both findings are warnings by default. The [Rust policy](plugins/code-guard/examples/rust.yml) makes leftover debug output an error.

![Two additions in main.rs use unwrap to read PORT and dbg! to print it.](assets/readme/diff.svg)

```sh
code-guard check --files src/main.rs
```

With the example policy, the exit code changes from 0 to 1. Use `--format json` for full details. Text diagnostics are in Chinese and include stable rule IDs.

### Follow the shipping fee

Code Guard reported five advisories. Each numbered helper triggered `mechanical-split`. The other two flagged function growth and displaced complexity. These findings invite review and never block a commit. Can you tell from a helper's name which business rule it owns?

The comparison now shows the path `shipping -> step1 -> step2 -> step3`. The two structural advisories compare each shrinking function with the new helpers it reaches in the same file. Unrelated additions do not count. [How Code Guard estimates calls and handles ambiguity](plugins/code-guard/references/refactor.md)

<details>
<summary>Reproduce the comparison</summary>

In an empty Git repository, save the original as `src/shipping.py`.

```python
def shipping(order):
    if order.pickup:
        return 0
    if order.member:
        return 0
    if order.total >= 99:
        return 0
    return 8
```

Capture a baseline using a fresh filename.

```sh
code-guard baseline src --output before.code-guard.snapshot.json
```

Replace the file with this version and compare.

```python
def shipping(order):
    return step1(order)


def step1(order):
    if order.pickup:
        return 0
    return step2(order)


def step2(order):
    if order.member:
        return 0
    return step3(order)


def step3(order):
    if order.total >= 99:
        return 0
    return 8
```

```sh
code-guard compare before.code-guard.snapshot.json
```

Line counts include blank lines. Test pickup, membership and threshold behavior independently.

</details>

[Examples for all six languages](cases/README.md)

## FAQ

**Will this edit my code?**

`check`, `audit` and `compare` report findings. `baseline` writes a snapshot, `init` creates configuration and hook management changes Git hooks.

**Does my code leave the machine?**

The CLI analyzes files locally. Snapshots include relative paths, symbol names and metrics. Keep them private. Your coding agent handles session data according to its own settings.

**What if I renamed a function?**

In the 0.9.1 development build, check `relocations` for likely moves and renames. Each entry shows both locations. Repeated implementations and changes to the body can still appear as removals and additions. Keep the same checkout, scope, configuration, engine and parser versions. Review `complete`, `ambiguous` and audit `parse_errors`. See [comparison details](plugins/code-guard/references/refactor.md).

**Can a passing check miss a bug?**

Yes. Macro expansion, dynamic imports and some Swift syntax can affect the results. Verify behavior with tests and measure performance separately.

## Documentation

[Rules](plugins/code-guard/references/rules-reference.md) · [Configuration](plugins/code-guard/references/policy.md) · [Refactoring](plugins/code-guard/references/refactor.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)
