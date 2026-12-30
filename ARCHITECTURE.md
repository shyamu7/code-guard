# How Code Guard reviews a turn

A turn starts when a host records the beginning of a task. At the end, Code Guard compares the current Git changes against the work already present at that start. A task may contain many tool calls. The integrations do not observe each tool call.

```text
Codex hooks ──────────────── bundled guard_core.turn ─┐
Claude Code native JSON ─── code-guard turn --native ├─ turn state → fast check → new findings
Other adapters ──────────── code-guard turn ─────────┘
CLI and Git pre-commit ──── code-guard check ─────────── selected files or index
```

Both distributions package the same [Python engine](plugins/code-guard/scripts/guard_core). The CLI package contains the engine. Host registration files live in the checkout. A Codex installation can run without a separately installed CLI. The other integrations call a trusted absolute executable.

## Who owns each decision

- The **adapter** owns event names, boundaries, cancellation and display. The shared engine limits continuation requests to Codex and Claude Code. Pi and Oh My Pi queue callbacks per session. Hermes uses the turn ID to ignore late endings. The DSH adapter cancels unfinished checks on session disposal.
- The [turn controller](plugins/code-guard/scripts/guard_core/turn.py) reads the repository setting, resolves the worktree, stores the starting Git reference and compares counts of findings. It reads the local working tree at both ends. It cannot attribute edits to an individual agent.
- The [runner](plugins/code-guard/scripts/guard_core/runner.py) selects the diff and applies language-specific checks, configured severity and existing-code rules. Automatic checks use fast mode. Run a normal `check` for dependency analysis.
- A refactoring baseline belongs to the user's explicit `baseline` and `compare` commands. It has a different scope and lifetime from the internal turn cache.

## Storage and limitations

A digest of the engine version, host, resolved worktree and session selects the state file. Its JSON contains a Git reference, a content fingerprint, counted finding digests and a pending flag. A completed session can reuse this data when inputs are unchanged. DSH includes the turn number in its key and discards completed state. Interrupted processes may leave orphaned files.

A new start replaces the previous start for the same key. Hosts must serialize events within each key. Concurrent changes to the same files, equivalent findings that cancel each other out, and changes before an asynchronous baseline completes can affect attribution. These checks are not a substitute for reviewing the actual Git diff.

[Adapter contract](HOST-ADAPTER-CONTRACT.md) · [Installation](INSTALL.md) · [Evidence](EVIDENCE.md)
