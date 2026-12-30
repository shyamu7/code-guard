<p align="center">
  <img src="assets/logo.svg" width="104" alt="Code Guard">
</p>
<h1 align="center">Code Guard</h1>
<p align="center">
  <a href="https://github.com/ywu73/code-guard/releases/latest"><img src="https://img.shields.io/github/v/release/ywu73/code-guard?style=flat-square&amp;color=7356d9" alt="Release"></a>
  <a href="https://github.com/ywu73/code-guard/actions/workflows/test.yml"><img src="https://img.shields.io/github/actions/workflow/status/ywu73/code-guard/test.yml?branch=main&amp;style=flat-square&amp;label=CI" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-283353?style=flat-square" alt="MIT"></a>
  <img src="https://img.shields.io/badge/languages-6-087568?style=flat-square" alt="6 languages">
</p>
<p align="center">
  <strong>“I cut complexity in half.”</strong><br>
  “Then why do I need four functions to change the shipping fee?”
</p>
<p align="center">
  Review Git changes locally and see where complexity went after a refactor.<br>
  Use Code Guard in Codex or run it as a standalone CLI.
</p>
<p align="center">
  <a href="#follow-the-shipping-fee">Example</a> ·
  <a href="#install-in-codex">Install in Codex</a> ·
  <a href="#standalone-cli">CLI</a> ·
  <a href="#faq">FAQ</a> ·
  <a href="README.zh-CN.md">简体中文</a>
</p>

---

## Follow the shipping fee

You ask an AI assistant to tidy up the shipping calculation. Pickup orders, members and orders worth 99 or more ship free. Everyone else pays 8.

It gives each condition a function of its own. Peak cyclomatic complexity drops from 4 to 2.

The next day, the free shipping threshold goes up to 129. You open `shipping()` and find a single line.

```python
return step1(order)
```

**Which step knows the price?**

![Peak complexity falls from 4 to 2. Decisions stay at 3, functions grow from 1 to 4 and lines from 8 to 20.](assets/readme/refactor.svg)

Each green dot marks one decision. You now have to follow three calls to find the threshold in `step3`.

Code Guard v0.5.0 reported five advisories. Each numbered helper triggered `mechanical-split`. The other two flagged function growth and displaced complexity. These findings invite review and never block a commit. Can you tell from a helper's name which business rule it owns?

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

## Two new lines in Rust

You add two lines to see which port a service picked up.

![Two additions in main.rs use unwrap to read PORT and dbg! to print it.](assets/readme/diff.svg)

```sh
code-guard check --files src/main.rs
```

![Default check summary with rust-dbg and rust-unwrap, two warnings and exit code 0.](assets/readme/terminal.svg)

A missing `PORT` will panic. Whether startup should fail depends on the service. Your team might have a firm rule about removing debug prints before a commit, though.

The [Rust example policy](plugins/code-guard/examples/rust.yml) makes `rust-dbg` an error while `rust-unwrap` remains a warning. The same check now exits with 1. The image summarizes actual output. Diagnostics use Chinese text and stable rule IDs. Use `--format json` for the full findings.

## Other coding agents

Code Guard v0.8.0 includes a Claude Code plugin and advisory adapters for OpenCode 1.x, Pi, Oh My Pi, DeepSeek Harness Web and Hermes CLI. Only Codex and Claude Code can request a continuation. Install the CLI **from this checkout** for these adapters. The v0.5.0 wheel does not include `turn`.

[Host setup](INSTALL.md) · [Verified capabilities](EVIDENCE.md) · [Six language examples](cases/README.md) · [Architecture](ARCHITECTURE.md)

## Install in Codex

Use Git, Python 3.12 and the Codex CLI. On macOS or Linux, choose a permanent location for the checkout and set up the parser environment. The plugin includes its own engine.

```sh
git clone https://github.com/ywu73/code-guard.git
cd code-guard
python3.12 -m venv "$HOME/.local/share/code-guard/venv"
"$HOME/.local/share/code-guard/venv/bin/python" -m pip install -r plugins/code-guard/requirements.txt
codex plugin marketplace add "$PWD"
codex plugin add code-guard@local-code-guard
```

Start a new session in your project. Keep the checkout accessible. Set `CODE_GUARD_PYTHON` in the Codex environment to use another interpreter. Upgrading from v0.4.0? Keep the original marketplace ID and run the last command again after updating the checkout. Avoid enabling duplicate copies.

## Standalone CLI

Install the [wheel](https://github.com/ywu73/code-guard/releases/tag/v0.8.0) in an active Python 3.12 virtual environment with Git on PATH. You can also run `python -m pip install .` from a checkout.

```sh
python -m pip install https://github.com/ywu73/code-guard/releases/download/v0.8.0/code_guard_cli-0.8.0-py3-none-any.whl
code-guard --version
```

In the target repository, replace `src` with the directory you want to inspect.

```sh
code-guard doctor
code-guard check
code-guard audit src --top 5
```

## Try it in Codex

| Skill | Ask Codex |
|---|---|
| `$code-guard:check` | Review my diff. Show only new findings with line numbers. |
| `$code-guard:audit` | Which three functions in src would you refactor first and why? |
| `$code-guard:refactor` | Capture a baseline for src now. Wait for my edits before comparing. |
| `$code-guard:onboard` | Suggest exclusions and layer rules for this project before editing. |
| `$code-guard:doctor` | Check parser availability, project settings and Git hooks. |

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

## Optional hooks

- **Codex** — review and trust the plugin hooks, then run `git config --local codeguard.stop warn` in your project. Use `off` to disable or `block` to request one more turn when new errors appear.
- **Git** — run `code-guard install-hook` in the primary worktree for staged checks. Linked worktrees sharing the same hooks directory are affected. Use `code-guard update-hook` to switch runtimes and `code-guard uninstall-hook` before removing the environment. Custom hooks are left untouched.

Both launchers require POSIX and Bash. On Windows, use the CLI. See [hook maintenance](plugins/code-guard/references/hooks.md).

## How checks work

![Review a Git diff, run check, inspect the findings and check again.](assets/readme/workflow.svg)

New code is checked against thresholds. For existing functions already over a limit, look for metrics that got worse. Use `audit` to review the entire target.

<details>
<summary>Scope, profiles and exit codes</summary>

- Use `--staged` to check the index or `--base <ref>` to compare the working tree with a Git reference. Keep `--staged` separate from `--base`, `--files` and `--config`.
- Choose a profile with `--mode`. The fast profile skips dependency analysis, standard checks nearby modules and full expands the dependency graph across the repository.
- `check` exits 0 for no blocking findings, 1 for errors and 2 for invalid arguments, environment or configuration. Verify the checked file list.

</details>

<details>
<summary>Run from a checkout without installing the CLI, including Windows</summary>

Use Git and Python 3.12. Run these commands from the directory containing this README. Python, TypeScript and Java use the standard library. The other languages use the pinned Tree-sitter packages. Reuse a trusted environment or create a dedicated one.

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

</details>

## Verification

[CI](https://github.com/ywu73/code-guard/actions/workflows/test.yml) tests the CLI and packages on Ubuntu, macOS and Windows. Windows skips POSIX-only tests. Codex installation is verified separately.

<details>
<summary>Run the checks locally</summary>

In an active Python 3.12 virtual environment, run these commands from the checkout. The last command needs Codex CLI and Bash. It tests an isolated plugin installation under a temporary CODEX_HOME.

```sh
python -m pip install . pytest
python -IB verify_cli.py
python -m pytest -q -p no:cacheprovider plugins/code-guard/tests
bash verify.sh
```

[Release checklist](RELEASING.md)

</details>

## FAQ

**Will this edit my code?**

`check`, `audit` and `compare` report findings. `baseline` writes a snapshot, `init` creates configuration and hook management changes Git hooks.

**Does my code leave the machine?**

The CLI analyzes files locally. Snapshots include relative paths, symbol names and metrics. Keep them private. Codex session data follows your Codex settings.

**What if I renamed a function?**

Matching uses file paths and qualified names. A move or rename may appear as a removal and an addition. Keep the same checkout, scope, configuration, engine and parser versions. Review `complete`, `ambiguous` and audit `parse_errors`. See [comparison details](plugins/code-guard/references/refactor.md).

**Can a passing check miss a bug?**

Yes. Macro expansion, dynamic imports and some Swift syntax can affect the results. Verify behavior with tests and measure performance separately.

[Rule reference](plugins/code-guard/references/rules-reference.md) · [Configuration](plugins/code-guard/references/policy.md)

## License

[MIT](LICENSE)
