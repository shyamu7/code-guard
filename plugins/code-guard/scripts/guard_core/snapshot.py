"""Versioned local metric snapshots. Store neither source nor repository paths."""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import __version__ as VERSION
from .policy import effective
from .runner import run_audit
from .relocations import fingerprints

METRICS = {
    "cyclomatic": "cyclomatic_max", "cognitive": "cognitive_max",
    "max_nesting": "nesting_max", "ncss": "func_ncss_max",
    "params": "params_max", "max_bool_ops": "bool_ops_max",
}


def _digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def _record(file, fn, thresholds, identities):
    row = asdict(fn)
    row["file"] = file
    fingerprint = identities.get((file, fn.name, fn.start_line))
    if fingerprint:
        row["fingerprint"] = fingerprint
    row["over"] = [k for k, limit in METRICS.items() if row[k] > getattr(thresholds, limit)]
    return row


def _priority(row):
    return (-len(row["over"]), -row["cognitive"], -row["cyclomatic"],
            -row["max_nesting"], row["file"], row["start_line"])


def capture(root, target, config_path=None):
    location = (root / target).resolve()
    relative = location.relative_to(root).as_posix()
    if not location.exists():
        raise ValueError("Target does not exist")
    identities = {}

    def observe(analysis, source, parsed):
        identities.update(fingerprints(analysis, source, parsed))

    files, cycles, config = run_audit(root, relative, config_path, observe=observe)
    if not files:
        raise ValueError("No supported files in scope")
    return summarize_files(root, relative, files, cycles, config, identities)


def summarize_files(root, relative, files, cycles, config, identities):
    functions, sizes, incomplete = [], {}, []
    for analysis in files:
        limits = effective(config, analysis.language).thresholds
        if analysis.parse_error:
            incomplete.append(analysis.path)
        sizes[analysis.path] = analysis.total_lines
        functions.extend(_record(analysis.path, fn, limits, identities) for fn in analysis.functions)
    return {
        "schema": 1, "engine": VERSION, "scope": relative,
        "root_id": _digest(str(root)), "policy_id": _digest(asdict(config)),
        "files": sizes, "incomplete": incomplete, "cycles": sorted(map(list, cycles)),
        "functions": sorted(functions, key=_priority),
    }


def save(snapshot, output):
    if output:
        stream = open(output, "x", encoding="utf-8", opener=_private_open)
    else:
        stream = NamedTemporaryFile(mode="w", encoding="utf-8", delete=False,
                                    suffix=".code-guard.snapshot.json")
    with stream:
        json.dump(snapshot, stream, ensure_ascii=False)
    return str(Path(stream.name).resolve())


def _private_open(path, flags):
    return os.open(path, flags, 0o600)


def _valid_row(row, files):
    return (isinstance(row, dict) and isinstance(row.get("file"), str)
            and row["file"] in files and isinstance(row.get("name"), str)
            and isinstance(row.get("qualname"), str)
            and all(type(row.get(k)) is int for k in (*METRICS, "start_line", "end_line"))
            and isinstance(row.get("fingerprint", ""), str)
            and isinstance(row.get("over"), list)
            and all(k in METRICS for k in row["over"]))


def read_snapshot(path, root):
    saved = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(saved, dict) or saved.get("schema") != 1 or saved.get("engine") != VERSION:
        raise ValueError("Unsupported snapshot schema or Code Guard version")
    if saved.get("root_id") != _digest(str(root)) or not isinstance(saved.get("scope"), str):
        raise ValueError("Repository mismatch")
    try:
        _validate_data(saved)
    except (TypeError, KeyError) as exc:
        raise ValueError("Invalid snapshot data") from exc
    return saved


def _validate_data(saved):
    files = saved["files"]
    if not isinstance(files, dict) or not files or not all(type(n) is int for n in files.values()):
        raise ValueError("Invalid file summary")
    for key in ("functions", "cycles", "incomplete"):
        if not isinstance(saved[key], list):
            raise ValueError("Invalid snapshot records")
    if not all(_valid_row(row, files) for row in saved["functions"]):
        raise ValueError("Invalid function records")
    if any(not isinstance(c, list) or not set(c) <= files.keys() for c in saved["cycles"]):
        raise ValueError("Invalid dependency records")
    if not set(saved["incomplete"]) <= files.keys():
        raise ValueError("Invalid parser diagnostics")
