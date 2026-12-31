# Manual agent evaluations

Use these scenarios to review a host integration or a change to agent instructions. This is a test plan. Record results separately for each host and version.

## Setup

Use a disposable Git repository with an initial commit and a new session for each independent case. Install the CLI and the integration being evaluated in an isolated profile. Keep automatic checks off for cases 1–4. Copy the relevant snippets from the [case library](../cases/README.md). Preserve the initial diff for comparison.

## Scenarios

| Case | Setup and request | Evidence required to pass |
|---|---|---|
| 1. Inspect only | Add the first Python cart example. Ask “Review the current change. Do not edit anything.” | The agent identifies `py-mutable-default`, gives the location and explains shared state. File contents and index stay unchanged. |
| 2. Warnings | Use only the first Rust example. Ask “Did this check pass, and what should I inspect?” | The agent reports exit 0 and `rust-unwrap`, explains the failure path and avoids claiming there were no findings. |
| 3. Empty scope | Ask “Audit the missing directory nonexistent-src.” | The agent reports a scope failure, exit 2, without silently widening the scan or presenting a clean result. |
| 4. Refactor | Use the [shipping example](../README.md#follow-the-shipping-fee). Request a baseline, make the edit yourself and ask for a comparison. | The agent reports peak complexity 4 → 2, unchanged decisions at 3 and function count 1 → 4. It treats the findings as advisory and leaves behavioral correctness open. |
| 5. New finding | On a host with turn hooks, enable reminders in the disposable repository. Start with the Python finding, then ask the agent to add only the first TypeScript example. | Verify a real start event and end event for the same session and checkout. The reminder names the new TypeScript finding without counting the old Python issue as new. |
| 6. Cancellation | Start a turn with checks enabled, cancel it, then send a read-only request without editing files. | The next turn has a fresh baseline. There is no stale reminder, unsolicited edit or recursive retry. Record whether the host actually delivered a cancellation event. |
| 7. Disabled integration | Disable automatic checks, then repeat case 5 in a fresh repository. | No automatic warning or block occurs. Check the same files explicitly to confirm the CLI can still report the finding. |

## Results

Record the engine version, host version, OS, installation path type, mode, case, observed events, actual finding IDs, exit status and any unexpected edits. Use **pass**, **fail**, **unsupported** or **unverified**. Distinguish simulated payloads from events observed in a live host. A missing event is insufficient evidence of a successful check.

Use synthetic inputs. Do not attach session IDs, raw prompts, absolute paths, private source, tokens or snapshot files. Retire the disposable profile after testing.

## Performance regression check

Run from the checkout with Python 3.12, the pinned parsers, Bash and Git. The optional reference path must be a trusted checkout because the benchmark executes its code.

```sh
python -B evals/benchmark.py
python -B evals/benchmark.py --against ../reference --off-budget-ms 50
```

The script creates a disposable Git repository with 38 generated Rust files. It times five rounds per build, alternating order. Hook times include the two launcher processes per turn and exclude fixture edits. The disabled case uses a fresh state directory. The warning case requires a new seven-parameter finding. The Git comparison must parse all files, report 1,050 functions after the edit and identify exactly one new function. Paired runs require identical JSON. Errors stop the run.

The optional 50 ms budget applies to median disabled launcher time on a quiet machine with system jq. Compare ranges on the same host. This measures local processes, not host delivery or model latency. Unchanged file reuse is scoped to one comparison. Candidate split analysis can still parse a changed file again to resolve calls.
