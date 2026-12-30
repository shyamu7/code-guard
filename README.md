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

Use a fresh snapshot filename. The optional `code-guard install-hook` command adds a pre-commit hook to the current repository on POSIX. Run `code-guard update-hook` to switch a managed hook to the active environment or `code-guard uninstall-hook` before removing that environment. Custom hooks are left untouched.

## Example review

In a Git repository with a single file, `src/score.py`, run `code-guard check --files src/score.py`. The original seven arguments exceed the default limit of six. The check exits with status 1. Diagnostics currently use Chinese text with stable rule identifiers.

```text
  [param-count] 1 项
    建议: 将相关联的多个参数封装为 dataclass / Config / Options 对象，降低调用方传错位风险。
    src/score.py:1 [score]  函数 `score()` 的函数入参个数为 7，超过红线上限 6
```

Capture a baseline with the command above. If the inputs always form one collection, update the function and its callers together.

```diff
-def score(a, b, c, d, e, f, g):
-    return sum((a, b, c, d, e, f, g))
+def score(values):
+    return sum(values)
```

Run `code-guard compare baseline.code-guard.snapshot.json`. Selected output from this example follows.

```text
over_limit: 1 -> 0
max params: 7 -> 1
changed: 1
  src/score.py:1 score  params -6
```

The function now meets the parameter limit. Test the revised call sites separately. The comparison measures structure and cannot prove equivalent behavior.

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

Set up the parser environment as described above. The plugin bundles the engine and does not need a separate CLI install. Version 0.5.0 keeps the 0.4.0 marketplace identifier `local-code-guard`. For upgrades, see [migration and hook maintenance](plugins/code-guard/references/hooks.md) before changing the active installation. For a fresh install, run from this checkout with Codex CLI available.

```sh
codex plugin marketplace add "$PWD"
codex plugin add code-guard@local-code-guard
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

The final command requires Codex CLI and Bash. It installs the plugin into a temporary CODEX_HOME and tests that copy. GitHub Actions builds a wheel from the source distribution, tests both installations and runs the Python suite without Codex credentials. POSIX-only cases are skipped on Windows. See [release checks](RELEASING.md).
