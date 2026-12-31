---
name: refactor
description: "Plan or verify a behavior-preserving refactor using before/after Code Guard metrics. 用于重构前后对比、识别复杂度转移与过度拆分。"
---

# Refactor with evidence

Read [runtime](../runtime.md). Use [audit](../audit/SKILL.md) for an initial read-only hotspot review. A review or plan alone does not authorize editing code. Never split a function just to clear a threshold.

For a read-only comparison against a specified Git revision, run `"$GUARD_PYTHON" -IB "$PLUGIN/scripts/code_guard.py" compare --base "$REF" --target "$TARGET" --repo . --format json` and proceed to step 5. Report the resolved commit. Git comparisons include earlier working changes. Use snapshots to isolate an edit in a dirty tree.

1. Agree on scope, public contracts, errors, ordering and side effects. Identify relevant existing tests. For an authorized change, run them before editing and record existing failures. Choose the smallest stable directory covering likely moves. For a comparison only, use the supplied baseline.
2. From the repository root run the following once. Keep the returned snapshot path as BASE. Do not commit snapshots. Use the same environment and configuration throughout.

```sh
"$GUARD_PYTHON" -IB "$PLUGIN/scripts/code_guard.py" baseline "$TARGET" --repo . --format json
```

3. Change one responsibility at a time within the authorized scope. Preserve behavior and run [check](../check/SKILL.md) plus relevant tests. When performance matters, use the project's existing benchmark. Check that the same inputs produce equivalent results before and after the change. Keep benchmark inputs and conditions consistent.
4. Compare with the unmodified baseline. Repeat the same --config if supplied.

```sh
"$GUARD_PYTHON" -IB "$PLUGIN/scripts/code_guard.py" compare "$BASE" --repo . --format json
```

5. Report maximum and aggregate changes, threshold crossings, added cycles, unmatched symbols and parse gaps. Review [split warnings](../../references/refactor.md) against actual callers and domain responsibilities. Inspect both locations in `relocations` and verify callers. Treat matches as tentative, especially after a scope change. List tests and performance separately, including unverified cases. Never infer behavior or speed from smaller functions. No automatic rollback, commit or push.
