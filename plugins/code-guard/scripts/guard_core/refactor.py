"""Compare like-for-like snapshots and flag refactoring risks for human review."""
from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import re

from .git_compare import git_snapshots
from .relocations import match_relocations
from .split_review import split_warnings
from .snapshot import METRICS, capture, read_snapshot, save

MECHANICAL = re.compile(r"(?:.*?[_-])?(?:step|part|phase|chunk|helper)_?\d+$", re.I)
CALL = re.compile(r"(?:return\s+)?[\w.:]+\s*\(([^()]*)\)\s*;?\s*}")


def summary(snap):
    rows = snap["functions"]
    return dict(files=len(snap["files"]), lines=sum(snap["files"].values()),
                functions=len(rows), incomplete=snap["incomplete"], cycles=len(snap["cycles"]),
                over_limit=sum(bool(row["over"]) for row in rows),
                decisions=sum(max(0, row["cyclomatic"] - 1) for row in rows),
                maxima={k: max((row[k] for row in rows), default=0) for k in METRICS})


def _groups(snapshot):
    groups = defaultdict(list)
    for row in snapshot["functions"]:
        groups[row["file"], row["qualname"]].append(row)
    return groups


def _difference(old, new):
    delta = {k: new[k] - old[k] for k in METRICS if new[k] != old[k]}
    return dict(file=new["file"], name=new["qualname"], line=new["start_line"],
                delta=delta, before={k: old[k] for k in delta}, after={k: new[k] for k in delta},
                crossed=sorted(set(new["over"]) - set(old["over"])),
                cleared=sorted(set(old["over"]) - set(new["over"])))


def _measurements(rows):
    # Source order and line shifts alone do not change metric distributions.
    return sorted(tuple(row[k] for k in METRICS) for row in rows)


def _changes(old, new):
    left, right = _groups(old), _groups(new)
    added, removed, changed, uncertain = [], [], [], []
    for key in sorted(left.keys() | right.keys()):
        a, b = left[key], right[key]
        if not a:
            added.extend(b)
        elif not b:
            removed.extend(a)
        elif _measurements(a) == _measurements(b):
            continue
        elif len(a) != 1 or len(b) != 1 or "<closure>" in key[1] or "#" in key[1]:
            uncertain.append(dict(file=key[0], name=key[1], before=len(a), after=len(b)))
        else:
            changed.append(_difference(a[0], b[0]))
    return added, removed, changed, uncertain


def _forwarded(row, lines):
    if row["cyclomatic"] != 1 or row["end_line"] - row["start_line"] > 5:
        return ()
    code = " ".join(lines[row["start_line"] - 1:row["end_line"]]).strip()
    header, _, body = code.partition("{")
    if row["file"].endswith(".py"):
        header, _, body = code.partition("):")
        body += "}"
    match = CALL.fullmatch(body.strip())
    if not match:
        return ()
    args = tuple(arg.strip() for arg in match[1].split(","))
    if len(args) != row["params"] or len(set(args)) != len(args):
        return ()
    names = set(re.findall(r"\w+", header))
    return args if all(arg.isidentifier() and arg in names for arg in args) else ()


def _helper_warnings(root, added):
    messages, forwarding, cache = [], defaultdict(list), {}
    for row in added:
        path = row["file"]
        location = dict(file=path, line=row["start_line"], name=row["qualname"])
        if MECHANICAL.fullmatch(row["name"]):
            messages.append(dict(rule="mechanical-split", **location))
        if path not in cache:
            cache[path] = (root / path).read_text(encoding="utf-8", errors="replace").splitlines()
        args = _forwarded(row, cache[path])
        if args:
            messages.append(dict(rule="trivial-wrapper", **location))
        if len(args) >= 3:
            forwarding[path, args].append(location)
    for locations in forwarding.values():
        if len(locations) >= 2:
            messages.append(dict(rule="parameter-forwarding", **locations[0], count=len(locations)))
    return messages


def compare(root, saved, current):
    if saved.get("policy_id") != current["policy_id"]:
        raise ValueError("Configuration changed. Capture a comparable baseline first.")
    before, after = summary(saved), summary(current)
    added, removed, changed, ambiguous = _changes(saved, current)
    relocations, added, removed = match_relocations(saved, current, added, removed)
    warnings = _helper_warnings(root, added)
    incomplete = set(saved["incomplete"]) | set(current["incomplete"])
    warnings.extend(split_warnings(root, current, added, changed, incomplete))
    diff = _inventory(saved, current)
    return dict(complete=not (before["incomplete"] or after["incomplete"]),
                scope=current["scope"], before=before, after=after, added=added, removed=removed,
                relocations=relocations, changed=changed, ambiguous=ambiguous, warnings=warnings, **diff)


def _inventory(saved, current):
    old, new = saved["files"], current["files"]
    left = set(map(tuple, saved["cycles"]))
    right = set(map(tuple, current["cycles"]))
    sizes = [dict(file=path, before=old[path], after=new[path])
             for path in sorted(old.keys() & new.keys()) if old[path] != new[path]]
    return dict(changed_files=sizes, added_files=sorted(new.keys() - old.keys()), removed_files=sorted(old.keys() - new.keys()),
                added_cycles=sorted(right - left), removed_cycles=sorted(left - right))


def _describe(item):
    if isinstance(item, list):
        return " <-> ".join(item)
    if isinstance(item, str):
        return item
    if "kind" in item:
        a, b = item["before"], item["after"]
        return (f"{item['kind']}  {a['file']}:{a['line']} {a['name']} -> "
                f"{b['file']}:{b['line']} {b['name']}")
    file = item.get("file", "")
    line = item.get("line", item.get("start_line", ""))
    name = item.get("qualname", item.get("name", ""))
    label = f"{file}:{line} {name}" if line else f"{file} {name}"
    if "delta" in item:
        details = ", ".join(f"{k} {v:+d}" for k, v in item["delta"].items())
    elif "rule" in item:
        details = item["rule"]
        if "chain" in item:
            details += (f"  {' -> '.join(item['chain'])} "
                        f"({item['count']} helpers, {len(item['single_caller'])} with one local caller, "
                        f"peak {item['peak_before']} -> {item['peak_after']}, "
                        f"decisions {item['decisions_before']} -> {item['decisions_after']})")
    elif "cyclomatic" in item:
        details = f"CC {item['cyclomatic']}, cognitive {item['cognitive']}, nesting {item['max_nesting']}"
    else:
        details = f"{item['before']} -> {item['after']}"
    return f"{label.strip()}  {details}".strip()


def _render(report):
    if "snapshot" in report:
        info = report["summary"]
        lines = [f"Baseline: {report['snapshot']}",
                 f"{info['files']} files, {info['functions']} functions, {info['over_limit']} over limits",
                 f"Incomplete: {info['incomplete']}", "Review first:"]
        return "\n".join(lines + [_describe(row) for row in report["hotspots"]])
    lines = [f"Scope: {report['scope']} | parse complete: {report['complete']}"]
    if "base_commit" in report:
        lines.append(f"Base: {report['base_commit']}")
    for key in ("files", "functions", "lines", "over_limit", "decisions", "cycles", "incomplete"):
        lines.append(f"{key}: {report['before'][key]} -> {report['after'][key]}")
    for key, value in report["before"]["maxima"].items():
        label = key.removeprefix("max_").replace("_", " ")
        lines.append(f"max {label}: {value} -> {report['after']['maxima'][key]}")
    for key in ("added_files", "removed_files", "changed_files", "relocations", "added", "removed", "changed",
                "ambiguous", "added_cycles", "removed_cycles", "warnings"):
        lines.append(f"{key}: {len(report[key])}")
        lines.extend("  " + _describe(item) for item in report[key][:10])
    return "\n".join(lines)


def run(args):
    root = Path(args.repo).resolve()
    config_path = Path(args.config).resolve() if args.config else None
    if args.command == "baseline":
        snapshot = capture(root, args.target, config_path)
        result = dict(snapshot=save(snapshot, args.output), summary=summary(snapshot),
                      hotspots=snapshot["functions"][:10])
    elif args.base is not None:
        commit, before, after = git_snapshots(root, args.base, args.target, config_path)
        result = dict(compare(root, before, after), base_commit=commit)
    else:
        if args.target is not None:
            raise ValueError("--target requires --base")
        saved = read_snapshot(args.snapshot, root)
        result = compare(root, saved, capture(root, saved["scope"], config_path))
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.format == "json" else _render(result))
    return 0
