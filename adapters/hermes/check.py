"""Run with Python 3.12 from this checkout. No Hermes installation required."""
import json
import os
from pathlib import Path
import runpy
import subprocess
from unittest.mock import patch


class Context:
    def __init__(self):
        self.hooks = {}

    def register_hook(self, name, fn):
        self.hooks[name] = fn

    def session_cwd(self):
        return str(Path.cwd())


def check():
    ctx = Context()
    register = runpy.run_path(str(Path(__file__).with_name("__init__.py")))["register"]
    register(ctx)
    start = ctx.hooks["pre_llm_call"]
    end = ctx.hooks["on_session_end"]
    binary = str(Path.cwd() / "guard fixture")
    with patch.dict(os.environ, CODE_GUARD_BIN=binary), patch.object(subprocess, "run") as call:
        call.return_value.stdout = "{}"
        start("x", platform="gateway")
        end("x", completed=True)
        start("x", platform="cli", user_message="private")
        end("x", completed=True)
        end("x", completed=True)
        start("x", platform="cli")
        end("x", interrupted=True)
        start("x", platform="cli", turn_id="abandoned")
        start("x", platform="cli", turn_id="new")
        start("x", platform="cli", turn_id="new")
        end("x", completed=True, turn_id="abandoned")
        end("x", completed=True, failed=True, turn_id="new")
        assert call.call_count == 8
        for entry, phase in zip(call.call_args_list, ["start", "end", "start", "cancel"] + ["start", "cancel"] * 2):
            assert entry.args[0] == [binary, "turn", "--host", "hermes"]
            assert json.loads(entry.kwargs["input"]) == dict(phase=phase, cwd=ctx.session_cwd(), session_id="x")


if __name__ == "__main__":
    check()
