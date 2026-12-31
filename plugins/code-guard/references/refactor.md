# Comparing refactors

## Choosing the baseline

Run `code-guard compare --base HEAD --target src` from the Git root to compare a commit with the working tree. Omit `--target` for the whole repository. A branch, tag or ancestor resolves to a specific commit reported as `base_commit`. This uses the named commit directly. No checkout, index update or snapshot file is needed.

Both sides use the current configuration. The comparison reads regular Git blobs and current tracked and non-ignored untracked files, including unstaged edits. A file missing on one side counts as added or removed. If neither side has supported files, the command exits 2. Git filters, symlinks and submodule contents are outside this comparison. A large scope can cost two full scans.

## Saved snapshots

Run baseline before editing. Use a stable parent directory for moves. The JSON contains every measured function including closures, file sizes, metrics, rule thresholds crossed, dependency cycles and incomplete file names. The top ten candidates are ordered by number of exceeded limits, then cognitive complexity, cyclomatic complexity and nesting. Ranking is a review aid. Names and relative paths may be private even without source text. Delete temporary snapshots when finished.

Saved-snapshot comparison requires the same resolved repository directory, target, Code Guard version and effective configuration. Use the same Python and parser versions. If the target disappears or is empty, comparison stops. Incomplete parsing is explicitly marked. A successful exit means the comparison ran. Inspect the JSON, especially complete, changed, added, removed, ambiguous, added_cycles and warnings. A unique file and qualified name are a heuristic match. For ambiguous symbols only changed metric distributions are flagged. Review overloads and closure reordering manually. Text output is abbreviated.

## Moves and renames

Both comparison modes first match paths and qualified names. For remaining functions, `relocations` reports `moved`, `renamed` or `moved-and-renamed`, with `before` and `after` locations. A change of enclosing scope counts as a qualified name change. Paired functions leave the `added` and `removed` lists and do not trigger new-helper advice. File inventories still show path changes.

Snapshots may contain a SHA-256 fingerprint of each declaration with its declared name omitted. Python uses the syntax tree. The other languages use parser ranges, so even formatting can prevent a match. These fingerprints can reveal repeated implementations. Keep snapshots private. Older snapshots of the same version without fingerprints still work.

Only a unique fingerprint in each complete scope qualifies. Duplicate bodies, ambiguous overloads and anonymous closures may stay unmatched. Use a common parent containing both paths. A match suggests similar source, not identical behavior after a change in imports or scope. Verify callers and tests. The fast turn check does not perform this cross-file comparison.

## Advisories

| Advisory | Trigger | Check manually |
|---|---|---|
| mechanical-split | A new helper has a numbered name such as step1 or part_2 | Does the name convey intent? |
| trivial-wrapper | A short single-path helper appears to forward all named parameters | Is it an intentional interface or adapter? |
| parameter-forwarding | Multiple new wrappers in a file pass the same three or more argument names | Is there a missing abstraction? |
| fragmentation-growth | A matched function shrinks in NCSS or complexity and it reaches at least three new same-file helpers | Can callers still follow the control flow? |
| complexity-displacement | The peak across a function and its reachable new helpers falls while their total decision count holds or grows | Did branches move elsewhere? |

Decisions sum max(cyclomatic − 1, 0) for each function. Forwarding uses a conservative text heuristic and may miss multi-line signatures, annotations and language-specific syntax. Findings never block a commit. Use check for violations and changed-line rules, including duplicates. Run behavior tests and benchmarks independently. No automatic commands are read from a snapshot.

## Reading the call evidence

For each shrinking function, the comparison follows direct calls through newly added functions in the same file. It counts each helper once, including in cycles. Existing functions stop the traversal. Files marked incomplete in either snapshot are skipped for these two advisories. A shared helper can contribute to multiple roots, so avoid adding totals across warnings.

The JSON fields `file`, `line` and `name` locate the root. `helpers` lists the reachable additions and `count` is its length. `chain` is one shortest path to a farthest helper. It illustrates navigation, not runtime stack depth. `single_caller` lists helpers with one observed distinct local caller, excluding recursion. Multiple calls by that caller count once. This alone does not imply a design problem.

Compare `peak_before` and `decisions_before` for the original function with `peak_after` and `decisions_after` for the new group. The report-wide summary still covers the entire target.

Python uses the AST, TypeScript and Java use tokens, and Rust, Swift and JavaScript use Tree-sitter. Name matching is heuristic. The analyzer skips ambiguous overloads and arbitrary object receivers. Aliases, shadowing, callbacks, dynamic dispatch, macros and calls outside the file can produce missing or misleading edges. Check the actual callers before acting.
