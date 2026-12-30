"""Drive Python and POSIX host callbacks with a real CLI and no model requests."""
from contextlib import chdir
import json
import logging
import os
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase

HERE = Path(__file__).resolve().parent
HOOK = Path(os.environ.get("CLAUDE_PLUGIN_ROOT", HERE / "claude")) / "hooks/run.sh"
BAD = "def bad(a,b,c,d,e,f,g): return 1\n"


def native(name, active=False):
    event = dict(session_id="case", cwd=str(Path.cwd()), prompt="private-test",
                 hook_event_name=name, stop_hook_active=active)
    data = subprocess.check_output(["/bin/bash", HOOK], input=json.dumps(event).encode())
    return json.loads(data or b"{}")


def check_claude():
    assert not native("UserPromptSubmit")
    Path("claude.py").write_text(BAD)
    reply = native("Stop")
    assert reply["decision"] == "block" and "param-count" in reply["reason"]
    assert not native("Stop", True)
    print("Claude Code hook returned a continuation request and stopped on reentry")


def check_hermes():
    hooks = {}

    class Context:
        register_hook = staticmethod(hooks.__setitem__)
        session_cwd = staticmethod(os.getcwd)

    register = runpy.run_path(str(HERE / "hermes/__init__.py"))["register"]
    register(Context())
    hooks["pre_llm_call"]("demo", platform="cli")
    Path("hermes.py").write_text(BAD)
    with TestCase().assertLogs("code_guard.hermes", logging.WARNING) as logs:
        hooks["on_session_end"]("demo", completed=True)
    assert len(logs.output) == 1 and "param-count" in logs.output[0]
    print("Hermes CLI callback reported a new finding")


if __name__ == "__main__":
    for key in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "CLAUDE_PLUGIN_DATA"):
        os.environ.pop(key, None)
    with TemporaryDirectory(prefix="guard host ") as directory, chdir(directory):
        os.environ["CODE_GUARD_DATA"] = str(Path(directory) / "state")
        subprocess.run(["git", "init", "-q"], check=True)
        subprocess.run(["git", "config", "--local", "codeguard.stop", "block"], check=True)
        if os.name == "posix":
            check_claude()
        check_hermes()
