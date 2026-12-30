# Comparing refactors

Run baseline before editing. Use a stable parent directory for moves. The JSON contains every measured function including closures, file sizes, metrics, rule thresholds crossed, dependency cycles and incomplete file names. The top ten candidates are ordered by number of exceeded limits, then cognitive complexity, cyclomatic complexity and nesting. Ranking is a review aid. Names and relative paths may be private even without source text. Delete temporary snapshots when finished.

Compare requires the same resolved repository directory, target, Code Guard version and effective configuration. Use the same Python and parser versions. If the target disappears or is empty, comparison stops. Incomplete parsing is explicitly marked. A successful exit means the comparison ran. Inspect the JSON, especially complete, changed, added, removed, ambiguous, added_cycles and warnings. Added and removed symbols have no inferred correspondence. A unique file and qualified name are a heuristic match. For ambiguous symbols only changed metric distributions are flagged. Review overloads and closure reordering manually. Text output is abbreviated.

| Advisory | Trigger | Check manually |
|---|---|---|
| mechanical-split | A new helper has a numbered name such as step1 or part_2 | Does the name convey intent? |
| trivial-wrapper | A short single-path helper appears to forward all named parameters | Is it an intentional interface or adapter? |
| parameter-forwarding | Multiple new wrappers in a file pass the same three or more argument names | Is there a missing abstraction? |
| fragmentation-growth | A matched function shrinks in NCSS or complexity and net function count grows by at least three | Can callers still follow the control flow? |
| complexity-displacement | Peak cyclomatic complexity falls while total decision count holds or grows | Did branches move elsewhere? |

Decisions sum max(cyclomatic − 1, 0) for each function. Forwarding uses a conservative text heuristic and may miss multi-line signatures, annotations and language-specific syntax. Findings never block a commit. Use check for violations and changed-line rules, including duplicates. Run behavior tests and benchmarks independently. No automatic commands are read from a snapshot.
