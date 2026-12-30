# Code Guard Rules Reference

## 1. Structural & Complexity Metrics (Python / TypeScript / Java / Rust / Swift / JavaScript)

| Rule ID | Metric | Default Limit | Severity | Ratchet on Legacy |
| :--- | :--- | :--- | :--- | :--- |
| `cyclomatic-complexity` | Independent execution paths in a function | `<= 15` | Error | Yes (`-ratchet`) |
| `cognitive-complexity` | Human reading burden (nesting + jumps + logic switches) | `> 15` warn / `> 25` error | Warning / Error | Yes (`-ratchet`) |
| `max-nesting` | Deepest control-flow nesting inside a function | `<= 4` | Error | Yes (`-ratchet`) |
| `function-ncss` | Effective non-blank, non-comment lines in a function | `<= 80` | Error | Yes (`-ratchet`) |
| `param-count` | Parameters (excludes Python `self`/`cls`) | `<= 6` | Error | Yes (`-ratchet`) |
| `bool-expression-complexity` | `&&`/`||`/`and`/`or` count inside a single `if`/`while` | `<= 4` | Error | Yes (`-ratchet`) |
| `file-length` | Total lines per file / page component | `> 800` warn / `> 1500` error | Warning / Error | Yes (`-ratchet`) |

### Ratchet Semantics
- **New function / new file**: Must satisfy the default limit.
- **Modified legacy function / file that was ALREADY over the error limit at `--base`**:
  - Metric unchanged or decreased -> **PASS** (encourages incremental cleanup without blocking urgent fixes).
  - Metric increased -> **FAIL** (`*-ratchet`), requiring new logic to be extracted into clean helpers or a separate module.

## 2. Cross-Language Safety & Architecture Rules

| Rule ID | What It Catches | Severity | Exemption Rule |
| :--- | :--- | :--- | :--- |
| `empty-catch` | Empty `except: pass` / `catch {}` silently swallowing errors | Error | Add an explanatory comment inside the block (Java also accepts exception var named `ignore`/`expected`/`impossible`). |
| `unjustified-escape-hatch` | Bare `# noqa`, `# type: ignore`, `@ts-ignore`, `@ts-nocheck`, `@ts-expect-error`, `eslint-disable`, `@SuppressWarnings("all")`, bare `CHECKSTYLE:OFF` | Error | Specify concrete rule ID + short reason comment. |
| `hardcoded-secret` | AWS keys, `sk-...` API keys, private key headers, hardcoded password/token/secret literals on added lines | Error | Obvious placeholders (`example`, `dummy`, `test`, `placeholder`) are ignored. |
| `debug-residue` | `breakpoint()`, `pdb.set_trace()`, `debugger`, `console.log()`, `System.out`/`System.err`/`printStackTrace()` | Error | Paths matching `allow_debug_globs` (default `**/cli/**`, `**/scripts/**`) and tests are skipped. |
| `duplicate-block` | Copy-pasted normalized code blocks touched by new lines | Warning (`>= 20L`) / Error (`>= 30L`) | Extract shared helper or data-driven config table. |
| `circular-import` | Newly introduced strongly-connected import cycle between internal modules | Error | Ratchet: existing cycles at `--base` are frozen; only new cycles fail. |
| `layer-boundary:<name>` | Import violating configured `deny_imports` rule in `.code-guard.yml` | Error | Depend on abstractions or move shared types to a lower/shared layer. |
| `diff-too-large` | Total non-test added/modified lines `> 500` in one change | Warning | Split into smaller, focused commits when practical. |

## 3. Language-Specific Checks

### Python
- `py-bare-except`: Disallows bare `except:` (use `except Exception:` or narrower).
- `py-mutable-default`: Flags mutable defaults including comprehensions and mutable members of tuples.
- `py-star-import`: Disallows `from module import *`.

### TypeScript
- `ts-explicit-any`: Disallows `: any`, `as any`, `<any>`, `Array<any>`.
- `ts-no-var`: Disallows `var` declarations (use `const` / `let`).
- `ts-empty-promise-catch`: Disallows `.catch(() => {})` silently swallowing rejections.

### Java
- `java-illegal-import`: Disallows blacklisted risky/legacy packages (default includes `com.alibaba.fastjson`, `sun.misc.BASE64*`, `com.mysql.jdbc.StringUtils`, `org.codehaus.jackson`, `org.apache.commons.lang.`). Extend via `java_illegal_imports` in `.code-guard.yml`.
- `java-unbounded-executor`: Disallows `Executors.new*` (use bounded `ThreadPoolExecutor`).
- `java-uppercase-year`: Disallows uppercase `YYYY` (week-year bug) in `SimpleDateFormat` / `DateTimeFormatter.ofPattern`.

### Rust / Swift / JavaScript (Tree-sitter)
- All three report function metrics including closures. Branches add nesting and cognitive cost. Boolean operators add paths. Rust match arms and non-default switch cases count as paths. Pure unguarded lookup matches count as one decision. See [policy](policy.md) for context-specific exceptions. These are local estimates, not compiler diagnostics.
- Rust: warnings for `rust-unwrap`, `rust-expect`, `rust-panic`, `rust-unsafe` (blocks and functions), `rust-dbg`. Review safety and failure assumptions in context. Macro bodies are not expanded. Explicit crate/self/super use paths are resolved heuristically within conventional source trees.
- Swift: warnings for `swift-force-try`, `swift-force-cast`, `swift-force-unwrap`. A known C function metatype grammar gap yields `partial-parse` and keeps other metrics. Module imports are recorded without inferring file-level cycles or ownership.
- JavaScript: `empty-catch`, `js-empty-promise-catch` and debugger statements block. Direct eval and console.log/debug are warnings. Static ESM and literal require/import paths support local dependency checks. No scope or data-flow inference.
- Audit JSON includes `parse_errors`. Review incomplete files with native tools. Repeated names are disambiguated by source order. Changes in overload or closure order can affect baseline matching.

## 4. Good vs. Bad Refactoring Patterns

- **Good**: Flatten nested `if` chains into guard clauses (`if not valid: return ...`), lift complex boolean conditions into named predicates (`is_ready_for_publish`), replace long `if/elif` chains with a dispatch table or dataclass config, split an oversized file along clear domain seams.
- **Bad**: Cutting one linear 100-line workflow into `_part1()`, `_part2()`, `_part3()` with 9 pass-through parameters, or stuffing `# noqa` / `@ts-ignore` to silence errors.
