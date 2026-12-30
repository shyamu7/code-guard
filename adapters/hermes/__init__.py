"""Opt-in local Hermes CLI observer. Never inject messages into a model turn."""
import json
import logging
import os
import subprocess

LOG = logging.getLogger("code_guard.hermes")


def _send(phase, session_id, cwd):
    binary = os.environ.get("CODE_GUARD_BIN", "")
    if not os.path.isabs(binary):
        LOG.warning("Set CODE_GUARD_BIN to a trusted absolute path")
        return False
    try:
        result = subprocess.run(
            [binary, "turn", "--host", "hermes"], cwd=cwd, timeout=12, check=True,
            capture_output=True, encoding="utf-8",
            input=json.dumps(dict(phase=phase, session_id=session_id, cwd=str(cwd))),
        )
        reply = json.loads(result.stdout)
        if not isinstance(reply, dict):
            raise ValueError("Malformed result")
    except (OSError, ValueError, subprocess.SubprocessError):
        LOG.warning("Code Guard unavailable. Run code-guard doctor.")
        return False
    message = reply.get("systemMessage") or reply.get("reason")
    if message:
        LOG.warning("%s", message)
    return True


def register(ctx):
    # The engine stores one pending baseline per session. Retain the original
    # cwd and identity so late end events cannot consume the next turn.
    active = {}

    def start(session_id, platform="", turn_id=None, **kwargs):
        if platform != "cli" or not session_id:
            return
        old = active.get(session_id)
        if old and turn_id and old[0] == turn_id:
            return
        if old:
            active.pop(session_id)
            _send("cancel", session_id, old[1])
        cwd = ctx.session_cwd()
        if cwd and os.path.isabs(cwd) and _send("start", session_id, cwd):
            active[session_id] = (turn_id, str(cwd))

    def finish(session_id, completed=False, interrupted=False, failed=False, turn_id=None, **kwargs):
        pending = active.get(session_id)
        if pending and pending[0] == turn_id:
            active.pop(session_id)
            phase = "end" if completed and not interrupted and not failed else "cancel"
            _send(phase, session_id, pending[1])

    ctx.register_hook("pre_llm_call", start)
    ctx.register_hook("on_session_end", finish)
