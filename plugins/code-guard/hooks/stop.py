"""Opt-in per-repository turn checks. Never persist prompts or source."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from guard_core import __version__ as VERSION
from guard_core.config import load_config
from guard_core.doctor import git, local_setting
from guard_core.git_diff import collect_diff_scope
from guard_core.runner import _check_view, _filter_supported_files


def digest(value):
    return hashlib.sha256(str(value).encode()).hexdigest()


def _head(root):
    proc = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "HEAD"],
                          cwd=root, capture_output=True, text=True)
    if proc.returncode == 1:
        return subprocess.check_output(
            ["git", "hash-object", "-t", "tree", "--stdin"], input=b"", cwd=root
        ).decode().strip()
    proc.check_returncode()
    return proc.stdout.strip()


def _fingerprint(root, files, base, config):
    items = [(name, hashlib.sha256((root / name).read_bytes()).hexdigest())
             for name in sorted(files)]
    return digest((base, config, items))


def _snapshot(root, base, previous):
    scope = collect_diff_scope(root, base)
    config = load_config(root)
    files = _filter_supported_files(root, scope.changed_files, config)
    stamp = _fingerprint(root, files, base, config)
    if previous.get("stamp") == stamp:
        return previous, []
    report = _check_view(root, root, scope, config, "diff", "fast")
    counts = Counter()
    fresh = []
    for hit in report.violations:
        key = digest((hit.file, hit.rule, hit.severity, hit.symbol, hit.message))
        counts[key] += 1
        if counts[key] > previous.get("counts", {}).get(key, 0):
            fresh.append(hit)
    return dict(base=base, stamp=stamp, counts=counts), fresh


def _store(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
        json.dump(data, stream)
    os.replace(stream.name, path)


def _feedback(mode, fresh):
    if not fresh:
        return {}
    errors = sum(hit.severity == "error" for hit in fresh)
    rules = ", ".join(sorted({hit.rule for hit in fresh})[:5])
    note = f"Code Guard 本轮新增 {errors} 项错误，{len(fresh)-errors} 项提醒（{rules}）。"
    if mode == "block" and errors:
        return {"decision": "block", "reason": note + (
            "请用 code-guard:check 复核。仅在原任务授权范围内修复，"
            "不改他人工作或放宽规则，无法处理时说明原因。"
        )}
    return {"systemMessage": note}


def _turn(root, event, mode):
    directory = Path(os.environ["PLUGIN_DATA"]) / "turns"
    path = directory / (digest((VERSION, root, event["session_id"])) + ".json")
    previous = json.loads(path.read_text()) if path.is_file() else {}
    if event["hook_event_name"] == "UserPromptSubmit":
        path.unlink(missing_ok=True)
        snapshot, _ = _snapshot(root, _head(root), previous)
        _store(path, dict(snapshot, pending=True))
        return {}
    if not previous.get("pending"):
        return {}
    snapshot, fresh = _snapshot(root, previous["base"], previous)
    _store(path, dict(snapshot, pending=False))
    return _feedback(mode, fresh)


def handle(event):
    if event.get("stop_hook_active") or event.get("hook_event_name") not in {"UserPromptSubmit", "Stop"}:
        return {}
    try:
        root = Path(git(event["cwd"], "rev-parse", "--show-toplevel"))
    except subprocess.CalledProcessError:
        return {}
    mode = local_setting(root, "codeguard.stop")
    if mode not in {"warn", "block"}:
        return {}
    return _turn(root, event, mode)


if __name__ == "__main__":
    try:
        result = handle(json.load(sys.stdin))
    except (KeyError, ValueError, RuntimeError, OSError, subprocess.CalledProcessError):
        result = {"systemMessage": "Code Guard 未完成本轮检查，请运行 code-guard:doctor。"}
    if result:
        print(json.dumps(result, ensure_ascii=False))
