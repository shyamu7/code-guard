"""Use the fast check's analyses to compare structure across one turn."""
from collections import Counter
from hashlib import sha256

from .models import Violation
from .split_review import split_warnings


def _key(value):
    return sha256(value.encode()).hexdigest()


def _metrics(analysis):
    if analysis is None or analysis.parse_error:
        return None
    counts = Counter(fn.qualname for fn in analysis.functions)
    return {_key(fn.qualname): [fn.ncss, fn.cyclomatic] if counts[fn.qualname] == 1 else None
            for fn in analysis.functions}


def _changes(analysis, before):
    rows, added, changed = [], [], []
    for fn in analysis.functions:
        row = dict(file=analysis.path, qualname=fn.qualname, name=fn.name,
                   start_line=fn.start_line, cyclomatic=fn.cyclomatic)
        rows.append(row)
        key = _key(fn.qualname)
        if key not in before:
            added.append(row)
        elif before[key] is not None:
            size, peak = before[key]
            delta = dict(ncss=fn.ncss - size, cyclomatic=fn.cyclomatic - peak)
            changed.append(dict(file=analysis.path, name=fn.qualname, line=fn.start_line, delta=delta))
    return rows, added, changed


def _advisories(root, analysis, before):
    rows, added, changed = _changes(analysis, before)
    if not added:
        return
    for item in split_warnings(root, {"functions": rows}, added, changed, set()):
        yield Violation(item["rule"], "warning", item["file"], item["line"],
                        "Review the extracted helpers", "Check the call chain", item["name"])


def review_turn(ctx, previous):
    metrics, fresh = {}, []
    if ctx is None:
        return metrics, fresh
    for path, analysis in ctx.current_analyses.items():
        key = _key(path)
        metrics[key] = _metrics(analysis)
        if not previous.get("pending") or analysis.parse_error:
            continue
        # Only files already dirty at start need cached metrics. Others use the pinned commit.
        cached = previous.get("metrics", {})
        before = cached[key] if key in cached else _metrics(ctx.base_analyses[path])
        if before:
            fresh.extend(_advisories(ctx.repo_root, analysis, before))
    return metrics, fresh


def _valid_pair(pair):
    return pair is None or (isinstance(pair, list) and len(pair) == 2
                            and all(type(n) is int and n >= 0 for n in pair))


def valid_metrics(metrics):
    return isinstance(metrics, dict) and all(
        group is None or (isinstance(group, dict) and all(_valid_pair(v) for v in group.values()))
        for group in metrics.values()
    )
