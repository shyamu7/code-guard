"""Attribute growth to a shrinking function and the added helpers it reaches."""
from collections import Counter, defaultdict, deque


def _paths(root, edges, added):
    # Breadth first gives a stable shortest example even with cycles and diamonds.
    parents = {root: None}
    queue = deque([root])
    while queue:
        last = queue.popleft()
        for target in sorted(edges.get(last, set()) & added):
            if target not in parents:
                parents[target] = last
                queue.append(target)
    chain = []
    while last is not None:
        chain.append(last)
        last = parents[last]
    return list(parents)[1:], chain[::-1]


def _review(change, metrics, graph, added, callers):
    name = change["name"]
    helpers, chain = _paths(name, graph, added)
    if not helpers:
        return
    peak = metrics[name]["cyclomatic"]
    previous = peak - change["delta"].get("cyclomatic", 0)
    scores = [peak, *(metrics[h]["cyclomatic"] for h in helpers)]
    decisions = sum(score - 1 for score in scores)
    evidence = dict(file=change["file"], name=name, line=change["line"],
                    count=len(helpers), chain=chain, helpers=helpers,
                    single_caller=[h for h in helpers if callers[h] == 1],
                    peak_before=previous, peak_after=max(scores),
                    decisions_before=previous - 1, decisions_after=decisions)
    if len(helpers) >= 3:
        yield dict(rule="fragmentation-growth", **evidence)
    if max(scores) < previous and decisions >= previous - 1:
        yield dict(rule="complexity-displacement", **evidence)


def _by_file(rows):
    files = defaultdict(list)
    for row in rows:
        files[row["file"]].append(row)
    return files


def split_warnings(root, current, added, changed, incomplete):
    reductions = _by_file(c for c in changed if c["delta"].get("ncss", 0) < 0
                          or c["delta"].get("cyclomatic", 0) < 0)
    additions = _by_file(added)
    files = _by_file(current["functions"])
    for path in sorted((reductions.keys() & additions.keys()) - incomplete):
        from .direct_calls import direct_calls
        graph = direct_calls(root / path, files[path])
        callers = Counter(h for targets in graph.values() for h in targets)
        metrics = {row["qualname"]: row for row in files[path]}
        names = {row["qualname"] for row in additions[path]}
        for change in reductions[path]:
            yield from _review(change, metrics, graph, names, callers)
