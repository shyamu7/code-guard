# Changelog

## [v0.9.1](https://github.com/shyamu7/code-guard/releases/tag/v0.9.1) · 2026-12-31

- Skip Python for eligible disabled Codex events and defer loading analysis modules. No extra installation is required. Recreate version-bound snapshots after upgrading.
- Reuse parsed declarations for fingerprints and unchanged same-path analyses within one Git comparison, including LF and CRLF checkouts. Add a local performance benchmark.
- Avoid mistaking Python callback parameters for same-named functions and repeated arguments for a complete pass-through.
- Use `compare --base <commit> [--target path]` for a read-only comparison with the working tree under the current policy.
- Enabled turn checks reuse fast-check metrics to flag new extractions. Identifiers are hashed in local state. Structural warnings alone never request continuation.
- Report uniquely matched moves and renames in `relocations` for Git and saved comparisons. Snapshots gain optional declaration fingerprints.
- Attribute fragmentation and complexity displacement to a shrinking function and the new helpers it reaches in the same file. Text and JSON comparisons show a call path, local caller counts and before/after metrics. The two advisories can now appear once per affected function. Exit codes are unchanged.

## [v0.8.1](https://github.com/shyamu7/code-guard/releases/tag/v0.8.1) · 2026-12-30

- In a new session, run `$code-guard:doctor` to check parser availability. With your approval, the skill can set up the pinned dependencies for JavaScript, Rust and Swift in a dedicated Python 3.12 environment. The CLI diagnostic stays read-only.
- Both READMEs now lead with a reproducible example of a refactor that lowers peak complexity while spreading three decisions across four functions.
- The plugin includes an icon, installation guidance and security reporting instructions. CI uses pinned GitHub Actions and verifies hashes for parser dependencies.

Automatic turn checks remain off by default. This patch does not change detection rules.

## [v0.8.0](https://github.com/shyamu7/code-guard/releases/tag/v0.8.0) · 2026-12-30

This release includes both local milestones below.

- Added local Hermes CLI integration with duplicate-start detection, late-end protection and cancellation on failed or interrupted turns.
- Enforced advisory-only responses for five hosts even when another host uses block mode. Added `doctor --host` effective modes and [seven-host regression coverage](EVIDENCE.md).

## 0.7.0 · Local milestone

- Added DeepSeek Harness Web backend checks, workspace-change cancellation and cleanup on session disposal.
- Added Pi and Oh My Pi extensions with per-session ordering, duplicate suppression and abort handling. Added offline checks for host registration.

## 0.6.0 · Local milestone

- Added the shared `turn` command, a Claude Code plugin and an OpenCode 1.x observer. Codex retains its bundled engine.
- Redesigned the [English homepage](README.md) and [Chinese guide](README.zh-CN.md) with measured refactoring examples.
- Added [six language cases](cases/README.md) and [manual agent evaluations](evals/README.md).

## [v0.5.0](https://github.com/shyamu7/code-guard/releases/tag/v0.5.0) · 2026-12-30

First public release.

- Shipped a standalone Python CLI and a Codex plugin with a shared engine for Python, TypeScript, Java, Rust, Swift and JavaScript.
- Added `baseline` and `compare` to track changes to complexity, function counts and dependency cycles. Comparisons flag possible mechanical splits and displaced complexity for review.
- Grouped text findings by rule and recommendation. JSON retains individual locations.
- Added lifecycle commands for managed Git hooks on POSIX. Preserved the `local-code-guard` marketplace identity for users of the earlier local plugin.
- Made audit failures explicit for missing or empty scopes and fixed hook JSON output on legacy Windows code pages.

[Release verification](https://github.com/shyamu7/code-guard/actions/runs/52741040143) · [Upgrade instructions](plugins/code-guard/references/hooks.md)
