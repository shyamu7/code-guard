"""Maintain only canonical Code Guard pre-commit wrappers."""
from __future__ import annotations

import os
from pathlib import Path
import shlex
import sys
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parent
MARK = "# Code Guard managed pre-commit v0.3"


def _wrapper(script=ROOT / "__main__.py", python=sys.executable):
    if script.name == "__main__.py" and script.parent.name == "guard_core":
        base = script.parent
    elif script.name == "code_guard.py" and script.parent.name == "scripts":
        base = script.parent.parent  # v0.4 checkout layout
    else:
        raise ValueError("Unknown Code Guard launcher")
    return "\n".join((
        "#!/bin/sh", MARK,
        "export CODE_GUARD_SCRIPT=" + shlex.quote(str(script)),
        "export CODE_GUARD_PYTHON=" + shlex.quote(python),
        "exec /bin/bash " + shlex.quote(str(base / "templates/pre-commit.sh")), "",
    ))


def _runtime(content):
    """Recognize previous installations without executing the hook or its interpreter."""
    lines = content.splitlines()
    if len(lines) != 5 or lines[:2] != ["#!/bin/sh", MARK]:
        return None
    try:
        script, = shlex.split(lines[2].removeprefix("export CODE_GUARD_SCRIPT="))
        python, = shlex.split(lines[3].removeprefix("export CODE_GUARD_PYTHON="))
        if not Path(script).is_absolute() or not Path(python).is_absolute():
            return None
        if content == _wrapper(Path(script), python):
            return Path(script), Path(python)
    except ValueError:
        return None
    return None


def hook_status(path):
    if path.is_symlink():
        return "external"
    if not path.exists():
        return "absent"
    if not path.is_file():
        return "external"
    runtime = _runtime(path.read_bytes().decode("utf-8", errors="surrogateescape"))
    if runtime is None:
        return "external"
    if not os.access(path, os.X_OK):
        return "not-executable"
    script, python = runtime
    current = Path(sys.executable)
    if (script == ROOT / "__main__.py" and python.parent == current.parent
            and python.exists() and python.samefile(current)):
        return "managed"
    return "different-runtime"


def _check_managed(path):
    before = path.lstat()
    if hook_status(path) not in {"managed", "different-runtime", "not-executable"}:
        raise ValueError("未找到可管理的 Code Guard 钩子，保留现有内容")
    return before


def _unchanged(path, before):
    current = path.lstat()
    if not os.path.samestat(before, current) or before.st_ctime_ns != current.st_ctime_ns:
        raise ValueError("钩子已发生变化，请重新核对")


def manage(path, action):
    if os.name != "posix":
        raise ValueError("Git hooks require POSIX and Bash")
    before = None if action == "install-hook" else _check_managed(path)
    if action == "uninstall-hook":
        _unchanged(path, before)
        path.unlink()
        print(f"已卸载 {path}")
        return
    path.parent.mkdir(exist_ok=True)
    output = NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(output.name)
    try:
        with output:
            output.write(_wrapper().encode("utf-8"))
            os.fchmod(output.fileno(), 0o755)
        if action == "install-hook":
            os.link(temp, path)  # Refuse an existing hook, including a dangling link.
        elif action == "update-hook":
            _unchanged(path, before)
            temp.replace(path)
        else:
            raise ValueError("Unknown hook action")
    finally:
        temp.unlink(missing_ok=True)
    print(f"已{'安装' if action == 'install-hook' else '更新'} {path}，同仓库其他工作树也会使用此钩子。")
