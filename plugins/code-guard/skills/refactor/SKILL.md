---
name: refactor
description: "Plan or verify a behavior-preserving refactor using before/after Code Guard metrics. 用于重构前后对比、识别复杂度转移与过度拆分。"
---

# Refactor with evidence

Read [runtime](../runtime.md). Use [audit](../audit/SKILL.md) for an initial read-only hotspot review. A review or plan alone does not authorize editing code. Never split a function just to clear a threshold.

1. Agree on scope, public contracts, errors, ordering and side effects. Identify relevant existing tests. For an authorized change, run them before editing and record existing failures. Choose the smallest stable directory covering likely moves. For a comparison only, use the supplied baseline.
2. From the repository root run the following once. Keep the returned snapshot path as BASE. Do not commit snapshots. Use the same environment and configuration throughout.

```sh
"$GUARD_PYTHON" -IB "$PLUGIN/scripts/code_guard.py" baseline "$TARGET" --repo . --format json
```

3. Change one responsibility at a time within the authorized scope. Preserve behavior and run [check](../check/SKILL.md) plus relevant tests. When performance matters, use the project's existing benchmark. If available, use pstack's benchmark-checklist for measurement quality and its refactoring playbook for equivalence checks. Keep pstack optional.
4. Compare with the unmodified baseline. Repeat the same --config if supplied.

```sh
"$GUARD_PYTHON" -IB "$PLUGIN/scripts/code_guard.py" compare "$BASE" --repo . --format json
```

5. Report maximum and aggregate changes, threshold crossings, added cycles, unmatched symbols and parse gaps. Review [split warnings](../../references/refactor.md) against actual callers and domain responsibilities. Inspect moved or renamed functions manually. List tests and performance separately, including unverified cases. Never infer behavior or speed from smaller functions. No automatic rollback, commit or push.
