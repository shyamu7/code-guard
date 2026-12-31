"""Read-only diagnostics and repository checks for Git hook management."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys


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


def manage_hook(root, action):
    from .precommit import manage

    if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise ValueError("请指定仓库根目录")
    if git(root, "rev-parse", "--git-dir") != ".git" or not (root / ".git").is_dir():
        raise ValueError("请从主工作树管理钩子，Git 钩子将应用于关联工作树")
    path = hook_path(root)
    if (path != root / ".git/hooks/pre-commit" or path.parent.is_symlink()
            or (root / ".git").is_symlink()):
        raise ValueError("已有自定义 hooksPath，请手动集成，不覆盖")
    manage(path, action)


def _validate_config(root):
    from .config import _resolve_config_file, load_config

    try:
        config = load_config(root)
        path = _resolve_config_file(root, None)
        return (path.name if path else "defaults"), config.preset, ""
    except (OSError, ValueError) as exc:
        return "invalid", None, str(exc)


def diagnose(root, fmt, host_info=None):
    from .analyzer_tree import FUNCTIONS, MissingGrammar, parser_for
    from .runner import detect_repo_languages
    from .precommit import hook_status

    languages = detect_repo_languages(root)
    missing = []
    for language in sorted(FUNCTIONS):
        try:
            parser_for(language)
        except MissingGrammar:
            missing.append(language)
    config, preset, config_error = _validate_config(root)
    hook = hook_status(hook_path(root))
    mode = local_setting(root, "codeguard.stop")
    healthy = not (set(missing) & set(languages)) and config != "invalid"
    healthy &= hook not in {"different-runtime", "not-executable"} and mode in {"off", "warn", "block"}
    report = dict(healthy=healthy, python=sys.executable, git=git(root, "--version"),
                  languages=languages, missing_parsers=missing, config=config,
                  preset=preset, config_error=config_error,
                  pre_commit=hook, stop_setting=mode, codex_delivery="not-verified")
    if host_info:
        report.update(host_info)
        report["effective_mode"] = ("warn" if mode == "block" and host_info["feedback"] == "advisory"
                                    else mode)
    if fmt == "json":
        print(json.dumps(report, ensure_ascii=False))
    else:
        for key, value in report.items():
            print(f"{key}: {value}")
    return 0 if healthy else 2
