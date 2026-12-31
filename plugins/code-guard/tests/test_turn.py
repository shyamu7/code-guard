"""Contract tests exercise the CLI with synthetic events, never a live agent."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

CLI = Path(__file__).resolve().parents[1] / "scripts/code_guard.py"
BAD = "def f(a,b,c,d,e,f,g): return a\n"


@pytest.fixture
def project(tmp_path, monkeypatch):
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "PLUGIN_DATA", "CLAUDE_PLUGIN_DATA"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("CODE_GUARD_DATA", str(tmp_path / "state"))
    root = tmp_path / "working tree"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    return root


def set_mode(root, mode):
    subprocess.run(["git", "config", "--local", "codeguard.stop", mode], cwd=root, check=True)


def event(root, phase, host="opencode", session="session-one", native=False, status=0, **kwargs):
    data = dict(cwd=str(root), session_id=session, **kwargs)
    args = [sys.executable, "-IB", CLI, "turn", "--host", host]
    if native:
        args.append("--native")
        data["hook_event_name"] = phase
    else:
        data["phase"] = phase
    result = subprocess.run(args, input=json.dumps(data).encode(), cwd=root, capture_output=True)
    assert result.returncode == status, result.stderr
    return json.loads(result.stdout or b"{}")


def test_disabled_cancel_and_bad_input(project):
    state = project.parent / "state"
    assert not event(project, "start")
    assert not state.exists()
    set_mode(project, "block")
    event(project, "invalid", status=2)
    event(project, "start", session="", status=2)
    event(project, "start", native=True, status=2)
    assert not event(project, "start")
    (project / "a.py").write_text(BAD)
    assert not event(project, "cancel")
    assert not event(project, "end")
    assert not list(state.rglob("*.json"))


def test_host_and_session_boundaries(project):
    set_mode(project, "warn")
    assert not event(project, "start", prompt="private-message")
    (project / "a.py").write_text(BAD)
    assert not event(project, "end", host="pi")
    assert not event(project, "end", session="other")
    assert "param-count" in event(project, "end")["systemMessage"]
    assert not event(project, "end")
    state, = (project.parent / "state/turns").glob("*.json")
    assert all(value not in state.read_text() for value in ("private-message", "session-one", "a.py", BAD))


def test_claude_native_turn_and_loop_guard(project):
    set_mode(project, "block")
    args = dict(host="claude-code", native=True)
    assert not event(project, "UserPromptSubmit", **args)
    (project / "a.py").write_text(BAD)
    assert event(project, "Stop", **args)["decision"] == "block"
    assert not event(project, "Stop", stop_hook_active=True, **args)
    assert not event(project, "Stop", **args)
    assert not event(project, "UserPromptSubmit", **args)
    assert not event(project, "Stop", **args)


def test_invalid_config_does_not_reuse_baseline(project):
    set_mode(project, "block")
    event(project, "start")
    config = project / ".code-guard.yml"
    config.write_text("thresholds:\n  params_max: nope")
    event(project, "start", status=2)
    config.unlink()
    (project / "a.py").write_text(BAD)
    assert not event(project, "end")


def test_damaged_state_recovers_and_doctor_is_honest(project):
    set_mode(project, "warn")
    event(project, "start")
    state, = (project.parent / "state/turns").glob("*.json")
    state.write_text("{")
    event(project, "end", status=2)
    assert not state.exists()
    assert not event(project, "start")
    report = subprocess.check_output([sys.executable, "-IB", CLI, "doctor", "--host", "opencode",
                                      "--format", "json"], cwd=project)
    assert json.loads(report)["delivery"] == "not-verified"


@pytest.mark.parametrize("host", ["codex", "claude-code", "opencode", "pi", "omp", "dsh", "hermes"])
def test_compatibility_matrix(project, host):
    """CLI contract and diagnostic must agree even when hosts share block mode."""
    continuation = host in {"codex", "claude-code"}
    set_mode(project, "block")
    report = json.loads(subprocess.check_output([
        sys.executable, "-IB", CLI, "doctor", "--format", "json", "--host", host,
    ], cwd=project))
    assert report["host"] == host and report["delivery"] == "not-verified"
    assert report["effective_mode"] == ("block" if continuation else "warn")
    source = project / "source.py"
    source.write_text(BAD)
    assert not event(project, "start", host)
    assert not event(project, "end", host)  # Existing finding is outside this turn.
    assert not event(project, "start", host)
    (project / "later.py").write_text("def later(a,b,c,d,e,f,g): return b\n")
    result = event(project, "end", host)
    if continuation:
        assert result["decision"] == "block" and "param-count" in result["reason"]
    else:
        assert set(result) == {"systemMessage"} and "param-count" in result["systemMessage"]
    assert not event(project, "end", host)
    assert not event(project, "start", host)
    assert not event(project, "cancel", host)
    assert not list((project.parent / "state/turns").glob("*.json"))


def test_bad_setting_invalidates_the_pending_turn(project):
    set_mode(project, "warn")
    event(project, "start")
    set_mode(project, "invalid")
    event(project, "end", status=2)
    set_mode(project, "warn")
    (project / "src.py").write_text(BAD)
    assert not event(project, "end")


ORIGINAL = """def private_price(x):
    if x > 10: return 1
    if x > 5: return 2
    return 3
"""
EXTRACTED = """def private_price(x): return 1 if x > 10 else discount(x)
def discount(x): return 2 if x > 5 else 3
"""


@pytest.mark.parametrize("tracked", [True, False])
def test_turn_structure_is_advisory_and_private(project, tracked):
    set_mode(project, "block")
    path = project / "private_name.py"
    path.write_text(ORIGINAL)
    if tracked:
        subprocess.run(["git", "add", "."], cwd=project, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                        "commit", "-qm", "seed"], cwd=project, check=True)
    args = dict(host="codex", native=True)
    assert not event(project, "UserPromptSubmit", **args)
    path.write_text(EXTRACTED)
    result = event(project, "Stop", **args)
    assert set(result) == {"systemMessage"}
    assert "complexity-displacement" in result["systemMessage"]
    state, = (project.parent / "state/turns").glob("*.json")
    assert not any(value in state.read_text() for value in ("private_name", "private_price", "discount"))
    assert not event(project, "Stop", **args)
    assert not event(project, "UserPromptSubmit", **args)
    path.write_text("\n" + EXTRACTED)
    assert not event(project, "Stop", **args)


def test_turn_uses_dirty_start_and_preserves_block(project):
    set_mode(project, "block")
    path = project / "calc.py"
    path.write_text(ORIGINAL)
    event(project, "start", "codex")
    path.write_text(EXTRACTED + BAD)
    result = event(project, "end", "codex")
    assert result["decision"] == "block"
    assert "complexity-displacement" in result["reason"] and "param-count" in result["reason"]


def test_invalid_metrics_do_not_survive(project):
    set_mode(project, "warn")
    event(project, "start")
    state, = (project.parent / "state/turns").glob("*.json")
    data = json.loads(state.read_text())
    data["metrics"] = {"invalid": {"entry": [1]}}
    state.write_text(json.dumps(data))
    event(project, "end", status=2)
    assert not state.exists()


def test_dirty_tracked_file_compares_with_turn_start(project):
    set_mode(project, "warn")
    path = project / "work.py"
    path.write_text("def private_price(x): return x\n")
    subprocess.run(["git", "add", "."], cwd=project, check=True)
    subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                    "commit", "-qm", "seed"], cwd=project, check=True)
    path.write_text(ORIGINAL)
    event(project, "start")
    path.write_text(EXTRACTED)
    assert "complexity-displacement" in event(project, "end")["systemMessage"]
    path.write_text(ORIGINAL)
    event(project, "start")
    path.write_text(EXTRACTED)
    event(project, "cancel")
    assert not event(project, "end")


def test_fragmentation_alone_in_block_mode(project):
    set_mode(project, "block")
    path = project / "work.py"
    path.write_text(ORIGINAL)
    event(project, "start", "codex")
    path.write_text("""def private_price(x): return prepare(x)
def prepare(x): return normalize(x)
def normalize(x): return calculate(x)
def calculate(x): return x
""")
    result = event(project, "end", "codex")
    assert set(result) == {"systemMessage"}
    assert "fragmentation-growth" in result["systemMessage"]
