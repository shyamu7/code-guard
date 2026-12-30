"""Read-only runtime diagnostics and explicit local pre-commit installation."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

from .analyzer_tree import FUNCTIONS, MissingGrammar, parser_for
from .config import _resolve_config_file, load_config
from .runner import detect_repo_languages

ROOT = Path(__file__).resolve().parents[2]
MARK = "# Code Guard managed pre-commit v0.3"


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, text=True, stderr=subprocess.PIPE).rstrip("\n")


def local_setting(root, key):
    proc = subprocess.run(["git", "config", "--local", "--get", key],
                          cwd=root, text=True, capture_output=True)
    if proc.returncode == 1:
        return "off"
    proc.check_returncode()
    return proc.stdout.strip()


def hook_path(root):
    return Path(git(root, "rev-parse", "--path-format=absolute", "--git-path", "hooks/pre-commit"))


def _wrapper():
    template = ROOT / "templates/pre-commit.sh"
    script = ROOT / "scripts/code_guard.py"
    return "\n".join((
        "#!/bin/sh", MARK,
        "export CODE_GUARD_SCRIPT=" + shlex.quote(str(script)),
        "export CODE_GUARD_PYTHON=" + shlex.quote(sys.executable),
        "exec /bin/bash " + shlex.quote(str(template)), "",
    ))


def install(root):
    if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise ValueError("请指定仓库根目录")
    if git(root, "rev-parse", "--git-dir") != ".git" or not (root / ".git").is_dir():
        raise ValueError("请从主工作树安装，Git 钩子将应用于关联工作树")
    path = hook_path(root)
    if path != root / ".git/hooks/pre-commit" or path.parent.is_symlink():
        raise ValueError("已有自定义 hooksPath，请手动集成，不覆盖")
    path.parent.mkdir(exist_ok=True)
    with path.open("x", encoding="utf-8") as output:
        output.write(_wrapper())
    path.chmod(0o755)
    print(f"已安装 {path}，同仓库其他工作树也会使用此钩子。")


def _hook_status(path):
    if path.is_symlink():
        return "external"
    if not path.exists():
        return "absent"
    if not os.access(path, os.X_OK):
        return "not-executable"
    content = path.read_text(errors="replace")
    if MARK not in content:
        return "external"
    if content == _wrapper():
        return "managed"
    runtime = Path(sys.executable)
    for alias in ("python", "python3", f"python{sys.version_info.major}.{sys.version_info.minor}"):
        sibling = runtime.with_name(alias)
        if sibling.exists() and sibling.samefile(runtime) and content == _wrapper().replace(str(runtime), str(sibling)):
            return "managed"
    return "different-runtime"


def _validate_config(root):
    try:
        config = load_config(root)
        path = _resolve_config_file(root, None)
        return (path.name if path else "defaults"), config.preset, ""
    except (OSError, ValueError) as exc:
        return "invalid", None, str(exc)


def diagnose(root, fmt):
    languages = detect_repo_languages(root)
    missing = []
    for language in sorted(FUNCTIONS):
        try:
            parser_for(language)
        except MissingGrammar:
            missing.append(language)
    config, preset, config_error = _validate_config(root)
    hook = _hook_status(hook_path(root))
    mode = local_setting(root, "codeguard.stop")
    healthy = not (set(missing) & set(languages)) and config != "invalid"
    healthy &= hook not in {"different-runtime", "not-executable"} and mode in {"off", "warn", "block"}
    report = dict(healthy=healthy, python=sys.executable, git=git(root, "--version"),
                  languages=languages, missing_parsers=missing, config=config,
                  preset=preset, config_error=config_error,
                  pre_commit=hook, stop_setting=mode, codex_delivery="not-verified")
    if fmt == "json":
        print(json.dumps(report, ensure_ascii=False))
    else:
        for key, value in report.items():
            print(f"{key}: {value}")
    return 0 if healthy else 2
