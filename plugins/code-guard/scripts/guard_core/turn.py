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

from . import __version__ as VERSION
from .doctor import git, local_setting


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
    from .config import load_config
    from .git_diff import collect_diff_scope
    from .runner import check_with_context, _filter_supported_files
    from .turn_review import review_turn

    scope = collect_diff_scope(root, base)
    config = load_config(root)
    files = _filter_supported_files(root, scope.changed_files, config)
    stamp = _fingerprint(root, files, base, config)
    if previous.get("stamp") == stamp:
        return previous, []
    report, ctx = check_with_context(root, root, scope, config, "diff", "fast")
    metrics, fresh = review_turn(ctx, previous)
    counts = Counter()
    for hit in report.violations:
        key = digest((hit.file, hit.rule, hit.severity, hit.symbol, hit.message))
        counts[key] += 1
        if counts[key] > previous.get("counts", {}).get(key, 0):
            fresh.append(hit)
    return dict(base=base, stamp=stamp, counts=counts, metrics=metrics), fresh


def _store(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    stream = NamedTemporaryFile("w", dir=path.parent, delete=False)
    try:
        with stream:
            json.dump(data, stream)
        os.replace(stream.name, path)
    finally:
        Path(stream.name).unlink(missing_ok=True)


def _feedback(host, mode, fresh):
    if not fresh:
        return {}
    errors = sum(hit.severity == "error" for hit in fresh)
    rules = ", ".join(sorted({hit.rule for hit in fresh})[:5])
    note = f"Code Guard 本轮新增 {errors} 项错误，{len(fresh)-errors} 项提醒（{rules}）。"
    if any(hit.rule in {"fragmentation-growth", "complexity-displacement"} for hit in fresh):
        note += "请复核本轮拆分的调用链。可用 code-guard compare --base HEAD 查看累计变化，避免仅为降低指标反复拆分或合并。"
    if host in CONTINUATION_HOSTS and mode == "block" and errors:
        return {"decision": "block", "reason": note + (
            "请用 code-guard check 复核。仅在原任务授权范围内修复，"
            "不改他人工作或放宽规则，无法处理时说明原因。"
        )}
    return {"systemMessage": note}


CONTINUATION_HOSTS = ("codex", "claude-code")
HOSTS = (*CONTINUATION_HOSTS, "opencode", "pi", "omp", "dsh", "hermes")


def state_directory(host):
    variable = {"codex": "PLUGIN_DATA", "claude-code": "CLAUDE_PLUGIN_DATA"}.get(host)
    base = (os.getenv(variable) if variable else None) or os.getenv("CODE_GUARD_DATA")
    directory = Path(base) if base else Path.home() / ".local/share/code-guard"
    if not directory.is_absolute():
        raise ValueError("Code Guard data directory must be absolute")
    return directory / "turns"


def host_info(host):
    if not host:
        return {}
    feedback = "request-continuation" if host in CONTINUATION_HOSTS else "advisory"
    return dict(host=host, turn_directory=str(state_directory(host)),
                delivery="not-verified", feedback=feedback)


def _valid_state(data):
    from .turn_review import valid_metrics

    if not isinstance(data, dict) or not isinstance(data.get("counts"), dict):
        return False
    base = data.get("base")
    return (isinstance(base, str) and len(base) in (40, 64)
            and valid_metrics(data.get("metrics"))
            and all(c in "0123456789abcdef" for c in base)
            and all(type(n) is int and n >= 0 for n in data["counts"].values()))


def _pending(path):
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_bytes())
        if _valid_state(data):
            return data
    except ValueError as exc:
        path.unlink(missing_ok=True)
        raise ValueError("Invalid turn state") from exc
    path.unlink(missing_ok=True)
    raise ValueError("Invalid turn state")


def _turn(root, path, phase, mode, host):
    pending = path.with_suffix(".pending.json")
    previous = _pending(pending)
    if phase == "start":
        previous = previous or _pending(path)
        pending.unlink(missing_ok=True)
        path.unlink(missing_ok=True)
        snapshot, _ = _snapshot(root, _head(root), dict(previous, pending=False))
        _store(pending, dict(snapshot, pending=True))
        return {}
    if not previous.get("pending"):
        return {}
    pending.unlink(missing_ok=True)
    snapshot, fresh = _snapshot(root, previous["base"], previous)
    if host != "dsh":  # DSH keys each turn separately, so its cache cannot be reused.
        _store(path, dict(snapshot, pending=False))
    return _feedback(host, mode, fresh)


def handle(host, event):
    if host not in HOSTS or not isinstance(event, dict):
        raise ValueError("Invalid host or turn event")
    phase, session, cwd = (event.get(k) for k in ("phase", "session_id", "cwd"))
    if phase not in ("start", "end", "cancel") or not isinstance(session, str) or not session.strip():
        raise ValueError("Expected start, end or cancel and a non-empty session_id")
    if not isinstance(cwd, str) or not Path(cwd).is_absolute():
        raise ValueError("Expected absolute cwd")
    try:
        root = Path(git(cwd, "rev-parse", "--show-toplevel"))
    except subprocess.CalledProcessError:
        return {}
    path = state_directory(host) / (digest((VERSION, host, root, session)) + ".json")
    mode = local_setting(root, "codeguard.stop")
    if phase == "cancel" or mode not in {"warn", "block"}:
        path.with_suffix(".pending.json").unlink(missing_ok=True)
        path.unlink(missing_ok=True)
        if phase != "cancel" and mode != "off":
            raise ValueError("codeguard.stop must be off, warn or block")
        return {}
    return _turn(root, path, phase, mode, host)


def _native(host, event):
    if not isinstance(event, dict):
        raise ValueError("Expected a hook object")
    phase = {"UserPromptSubmit": "start", "Stop": "end"}.get(event.get("hook_event_name"))
    if event.get("stop_hook_active"):
        phase = "cancel"
    if not phase:
        return {}
    return handle(host, dict(phase=phase, session_id=event["session_id"], cwd=event["cwd"]))


def run_hook(host):
    try:
        result = _native(host, json.load(sys.stdin.buffer))
    except (KeyError, TypeError, ValueError, RuntimeError, OSError, subprocess.CalledProcessError):
        result = {"systemMessage": "Code Guard 未完成本轮检查，请运行 code-guard doctor。"}
    if result:
        print(json.dumps(result))
