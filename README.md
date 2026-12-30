# Code Guard

[简体中文](README.zh-CN.md) · [MIT](LICENSE)

Code Guard checks Git changes and compares refactors across Python, TypeScript, Java, Rust, Swift and JavaScript. Use the CLI independently or install the Codex plugin. Analysis runs locally. There is no server, database or required project configuration.

## Install the standalone CLI

From the checkout root, run `python -m pip install .` in an activated Python 3.12 virtual environment with Git on PATH. This installs the six language analyzers and the `code-guard` command. You can also install the local wheel with pip. Neither Codex nor pstack is required. Keep the environment active and switch to the repository you want to check.

```sh
code-guard check
code-guard audit src
code-guard baseline src --output baseline.code-guard.snapshot.json
# After refactoring
code-guard compare baseline.code-guard.snapshot.json
```

Use a fresh snapshot filename. The optional `code-guard install-hook` command adds a pre-commit hook to the current repository on POSIX. Keep the installed environment in place while using this hook.

## Run from a checkout without installing the CLI

Requirements: Git and Python 3.12. Run these commands from the directory containing this README. Python, TypeScript and Java use the standard library. The other languages use the pinned Tree-sitter packages. Reuse a trusted environment or create a dedicated one.

```sh
export CODE_GUARD_PYTHON="$HOME/.local/share/code-guard/venv/bin/python"
python3.12 -m venv "$HOME/.local/share/code-guard/venv"
"$CODE_GUARD_PYTHON" -m pip install -r plugins/code-guard/requirements.txt
guard="$PWD/plugins/code-guard/scripts/code_guard.py"
"$CODE_GUARD_PYTHON" -IB "$guard" --version
```

For the CLI on Windows, use PowerShell in the checkout:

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

The checker applies thresholds to new code and flags worsening legacy metrics. Use --staged for the index, or --base with a verified Git reference for working-tree comparisons. The fast profile skips dependency analysis, standard checks nearby modules, and full expands the dependency graph across the repository. Choose with --mode. Check exits 0 for no blocking findings, 1 for errors and 2 for invalid arguments or configuration. Verify the checked file list.

## Compare a refactor

```sh
"$CODE_GUARD_PYTHON" -IB "$guard" baseline src --repo "$REPO" --format json
# After the edit, replace the path with the snapshot printed above.
"$CODE_GUARD_PYTHON" -IB "$guard" compare /path/to/snapshot.json --repo "$REPO" --format json
```

Snapshots default to private temporary files. Keep them local and remove them after review. Compare reports metric changes, ambiguous matches, new or missing functions, cycles and [possible over-splitting](plugins/code-guard/references/refactor.md). These are advisory. Test behavior and measure performance separately. Static heuristics can miss dynamic imports, macro expansion and language-specific syntax. Check parser diagnostics before drawing conclusions.

## Install in Codex

With Codex CLI available, run from this checkout:

```sh
codex plugin marketplace add "$PWD"
codex plugin add code-guard@code-guard-plugins
```

Keep the checkout accessible to the local marketplace. Make CODE_GUARD_PYTHON available to Codex when using a custom environment. Start a new session after installing. Avoid enabling another copy of the same plugin from a different marketplace.

| Skill | Purpose |
|---|---|
| `$code-guard:check` | Review changed code or explain a rule |
| `$code-guard:audit` | Rank hotspots in a file or directory |
| `$code-guard:refactor` | Compare a change with a complete baseline |
| `$code-guard:doctor` | Diagnose configuration, parsers and hook paths |
| `$code-guard:onboard` | Plan or configure adoption in a repository |

Optional Codex hooks require trust and a repository setting. Checks are off by default. The separate Git hook requires explicit installation and uses a stable interpreter and engine location. Both hook launchers require Bash on POSIX. See [hook details](plugins/code-guard/references/hooks.md), [rule reference](plugins/code-guard/references/rules-reference.md) and [policy examples](plugins/code-guard/references/policy.md). No pstack installation is required.

## Test

```sh
"$CODE_GUARD_PYTHON" -m pip install . pytest
PATH="$(dirname "$CODE_GUARD_PYTHON"):$PATH" "$CODE_GUARD_PYTHON" -IB verify_cli.py
"$CODE_GUARD_PYTHON" -m pytest -q -p no:cacheprovider plugins/code-guard/tests
PATH="$(dirname "$CODE_GUARD_PYTHON"):$PATH" bash verify.sh
```

The final command requires Codex CLI and Bash. It installs the plugin into a temporary CODEX_HOME and tests that copy. GitHub Actions runs the Python suite without Codex credentials. POSIX-only cases are skipped on Windows. See [release checks](RELEASING.md).
