"""Exercise the shipped commands with isolated repositories."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
CLI = PLUGIN / "scripts/code_guard.py"
OK = "def f(): return 1\n"
BAD = "def f(a,b,c,d,e,f,g): return 1\n"


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def command(root, *args, status=0):
    proc = subprocess.run([sys.executable, "-B", CLI, *args, "--repo", str(root)],
                          text=True, capture_output=True, cwd=root)
    assert proc.returncode == status, (proc.stdout, proc.stderr)
    return proc.stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for key in ("GIT_INDEX_FILE", "GIT_DIR", "GIT_WORK_TREE", "GIT_PREFIX"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "Tester")
    git(tmp_path, "config", "user.email", "tester@example.org")
    return tmp_path


def test_partial_stage_first_commit_and_config(repo):
    src = repo / "测试 file.py"
    src.write_text(BAD)
    git(repo, "add", src.name)
    src.write_text(OK)
    (repo / ".code-guard.yml").write_text("thresholds:\n  params_max: 10\n")
    assert "param-count" in command(repo, "check", "--staged", status=1)
    git(repo, "add", src.name)
    src.write_text(BAD)
    command(repo, "check", "--staged")
    git(repo, "add", ".")
    (repo / ".code-guard.yml").unlink()
    src.unlink()
    command(repo, "check", "--staged")
    assert not src.exists()


def test_index_graph_and_fast_mode(repo):
    (repo / "a.js").write_text('import "./b.js";')
    (repo / "b.js").write_text('import "./a.js";')
    git(repo, "add", ".")
    (repo / "b.js").unlink()
    assert "circular-import" in command(repo, "check", "--staged", status=1)
    command(repo, "check", "--staged", "--mode", "fast")


@pytest.mark.skipif(os.name == "nt", reason="Requires POSIX shell or filenames")
def test_actual_pre_commit(repo):
    command(repo, "install-hook")
    command(repo, "install-hook", status=2)
    (repo / "f.py").write_text(BAD)
    git(repo, "add", ".")
    (repo / "f.py").write_text(OK)
    p = subprocess.run(["git", "commit", "-qm", "bad"], cwd=repo, capture_output=True, text=True)
    assert p.returncode and "param-count" in p.stderr + p.stdout
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "good")
    assert json.loads(command(repo, "doctor", "--format", "json"))["pre_commit"] == "managed"


@pytest.mark.skipif(os.name == "nt", reason="Requires POSIX shell or filenames")
def test_stop(repo, monkeypatch, tmp_path_factory):
    monkeypatch.setenv("PLUGIN_ROOT", str(PLUGIN))
    monkeypatch.setenv("CODE_GUARD_PYTHON", sys.executable)
    monkeypatch.setenv("PLUGIN_DATA", str(tmp_path_factory.mktemp("hook-data")))
    source = repo / "f.py"
    source.write_text(OK)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")

    def event(name, active=False):
        payload = dict(hook_event_name=name, session_id="test", cwd=str(repo), stop_hook_active=active)
        proc = subprocess.run(["/bin/bash", PLUGIN / "hooks/run.sh"], cwd=repo,
                              input=json.dumps(payload), text=True, capture_output=True, check=True)
        return json.loads(proc.stdout or "{}")

    assert not event("Stop")
    git(repo, "config", "codeguard.stop", "block")
    event("UserPromptSubmit")
    source.write_text(BAD)
    assert event("Stop")["decision"] == "block"
    assert not event("Stop", True)
    event("UserPromptSubmit")
    source.write_text(BAD + "# unrelated\n")
    assert not event("Stop")
    git(repo, "config", "codeguard.stop", "warn")
    event("UserPromptSubmit")
    (repo / "another.py").write_text(BAD)
    assert "systemMessage" in event("Stop")


@pytest.mark.skipif(os.name == "nt", reason="Requires POSIX shell or filenames")
def test_existing_hook_path_and_missing_runtime(repo):
    git(repo, "config", "core.hooksPath", ".githooks")
    command(repo, "install-hook", status=2)
    assert not (repo / ".githooks").exists()
    p = subprocess.run(["bash", PLUGIN / "scripts/guard_core/templates/pre-commit.sh"], cwd=repo,
                       env={"PATH": os.environ["PATH"]}, capture_output=True)
    assert p.returncode == 2


def test_doctor_and_invalid_scope(repo):
    (repo / ".code-guard.yml").write_text("thresholds:\n  params_max: nope\n")
    result = json.loads(command(repo, "doctor", "--format", "json", status=2))
    assert not result["healthy"] and result["config"] == "invalid"
    command(repo, "check", "--staged", "--files", "a.py", status=2)
    command(repo, "check", "--base", "missing-branch", status=2)


def test_full_cross_directory(repo):
    for name in ("client", "shared"):
        (repo / name).mkdir()
    (repo / "client/a.js").write_text('import "../shared/b.js";')
    (repo / "shared/b.js").write_text("export const b = 1;")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")
    (repo / "shared/b.js").write_text('import "../client/a.js";')
    git(repo, "add", ".")
    command(repo, "check", "--staged", "--mode", "standard")
    assert "circular-import" in command(repo, "check", "--staged", "--mode", "full", status=1)


@pytest.mark.skipif(os.name == "nt", reason="Requires POSIX shell or filenames")
def test_untracked_and_control_characters(repo):
    (repo / "first.py").write_text(OK)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")
    path = repo / "name\twith tab.py"
    path.write_text(BAD)
    assert "param-count" in command(repo, "check", "--mode", "fast", status=1)
    git(repo, "add", ".")
    assert "param-count" in command(repo, "check", "--staged", status=1)


def test_stop_unborn_rust_warning_and_cache(repo, monkeypatch, tmp_path_factory):
    store = tmp_path_factory.mktemp("hook-state")
    monkeypatch.setenv("PLUGIN_DATA", str(store))
    git(repo, "config", "codeguard.stop", "block")

    def run(name):
        payload = dict(hook_event_name=name, session_id="rust", cwd=str(repo), prompt="private-input")
        child = subprocess.run([sys.executable, "-IB", PLUGIN / "hooks/stop.py"], cwd=repo,
                               input=json.dumps(payload), capture_output=True, text=True, check=True)
        return json.loads(child.stdout or "{}")

    assert not run("UserPromptSubmit")
    (repo / "lib.rs").write_text("fn example(x: Option<i32>) { x.unwrap(); }")
    assert "rust-unwrap" in run("Stop")["systemMessage"]
    assert not run("UserPromptSubmit")
    assert not run("Stop")
    saved, = (store / "turns").glob("*.json")
    assert all(s not in saved.read_text() for s in ("private-input", "example", "lib.rs"))


def test_unchanged_index_neighbor(repo):
    (repo / "a.js").write_text("export const x = 1;")
    (repo / "b.js").write_text('import "./a.js";')
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "initial")
    (repo / "a.js").write_text('import "./b.js";')
    git(repo, "add", "a.js")
    (repo / "b.js").write_text("export const y = 2;")
    assert "circular-import" in command(repo, "check", "--staged", status=1)


def test_policy_hooks(repo, monkeypatch, tmp_path_factory):
    monkeypatch.setenv("PLUGIN_DATA", str(tmp_path_factory.mktemp("policy-hooks")))
    git(repo, "config", "codeguard.stop", "block")
    config = repo / ".code-guard.yml"
    config.write_text("rules:\n  js-eval: error")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "baseline")

    def event(name):
        data = dict(hook_event_name=name, session_id="policy", cwd=str(repo))
        return subprocess.check_output([sys.executable, "-IB", PLUGIN / "hooks/stop.py"],
                                       cwd=repo, input=json.dumps(data), text=True)

    event("UserPromptSubmit")
    (repo / "app.js").write_text("eval(x);")
    assert json.loads(event("Stop"))["decision"] == "block"
    git(repo, "add", ".")
    config.write_text("rules:\n  js-eval: off")
    assert "js-eval" in command(repo, "check", "--staged", status=1)
    command(repo, "check")
    event("UserPromptSubmit")
    (repo / "app.js").write_text("eval(y);")
    assert not event("Stop")


@pytest.mark.parametrize("target", ["missing", "empty", "readme.txt", "ignored.py", ".."])
def test_invalid_audit_scope(repo, target):
    (repo / "empty").mkdir()
    (repo / "readme.txt").write_text("notes")
    (repo / "ignored.py").write_text(OK)
    (repo / ".code-guard.yml").write_text('exclude_globs: ["ignored.py"]\n')
    for mode in ("text", "json"):
        assert not command(repo, "audit", target, "--format", mode, status=2)


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX Git hooks")
def test_upgrade_legacy_hook(repo):
    import shlex

    path = repo / ".git/hooks/pre-commit"
    old = repo / "old guard's path"
    path.write_text(
        "#!/bin/sh\n# Code Guard managed pre-commit v0.3\n"
        f"export CODE_GUARD_SCRIPT={shlex.quote(str(old / 'scripts/code_guard.py'))}\n"
        f"export CODE_GUARD_PYTHON={shlex.quote(str(old / 'bin/python'))}\n"
        f"exec /bin/bash {shlex.quote(str(old / 'templates/pre-commit.sh'))}\n"
    )
    path.chmod(0o755)
    assert json.loads(command(repo, "doctor", "--format", "json", status=2))["pre_commit"] == "different-runtime"
    command(repo, "update-hook")
    assert str(old) not in path.read_text()
    assert json.loads(command(repo, "doctor", "--format", "json"))["pre_commit"] == "managed"
    path.chmod(0o644)
    command(repo, "update-hook")
    assert os.access(path, os.X_OK)
    command(repo, "uninstall-hook")
    assert not path.exists()
    command(repo, "update-hook", status=2)
    command(repo, "uninstall-hook", status=2)


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX Git hooks")
@pytest.mark.parametrize("kind", ["manual", "edited", "link", "custom-path", "changed-template"])
def test_never_replace_unmanaged_hooks(repo, kind):
    command(repo, "install-hook")
    hook = repo / ".git/hooks/pre-commit"
    if kind == "manual":
        hook.write_text("#!/bin/sh\necho custom\n")
    elif kind == "edited":
        hook.write_text(hook.read_text() + "echo custom\n")
    elif kind == "link":
        hook.rename(repo / "original")
        hook.symlink_to(repo / "original")
    elif kind == "custom-path":
        git(repo, "config", "core.hooksPath", ".hooks")
        (repo / ".hooks").mkdir()
        hook = hook.rename(repo / ".hooks/pre-commit")
    else:
        hook.write_text(hook.read_text().replace("templates/pre-commit.sh", "custom.sh"))
    original = hook.read_bytes()
    for action in ("install-hook", "update-hook", "uninstall-hook"):
        command(repo, action, status=2)
        assert hook.read_bytes() == original and hook.is_symlink() == (kind == "link")


def test_hook_json_preserves_chinese_on_legacy_windows_stdout(repo):
    # Missing cwd triggers a diagnostic. Simulate a pipe using the Windows ANSI code page.
    output = subprocess.check_output(
        [sys.executable, "-B", PLUGIN / "hooks/stop.py"],
        cwd=repo, input=b'{"hook_event_name":"Stop"}',
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
    )
    assert "未完成本轮检查" in json.loads(output.decode("ascii"))["systemMessage"]


@pytest.mark.skipif(os.name == "nt", reason="POSIX native launcher")
def test_hook_uses_event_directory_and_clears_disabled_turn(repo, monkeypatch):
    store = repo / "state"
    monkeypatch.setenv("PLUGIN_DATA", str(store))
    monkeypatch.setenv("CODE_GUARD_PYTHON", sys.executable)
    launcher = PLUGIN / "hooks/run.sh"
    outside = repo / "other repository"
    outside.mkdir()
    git(outside, "init", "-q")

    def event(name):
        payload = dict(hook_event_name=name, session_id="session", cwd=str(repo), prompt="private")
        return subprocess.check_output(["/bin/bash", launcher], cwd=outside, input=json.dumps(payload).encode())

    git(repo, "config", "codeguard.stop", "warn")
    assert not event("UserPromptSubmit")
    assert list(store.rglob("*.pending.json"))
    git(repo, "config", "codeguard.stop", "off")
    assert not event("Stop")
    assert not list(store.rglob("*.pending.json"))
    git(repo, "config", "codeguard.stop", "warn")
    (repo / "change.py").write_text(BAD)
    assert not event("Stop")
    broken = subprocess.check_output(["/bin/bash", launcher], cwd=outside, input=b"{")
    assert "systemMessage" in json.loads(broken)


@pytest.mark.skipif(os.name == "nt" or not Path("/usr/bin/jq").exists(), reason="Optional system jq")
def test_off_skips_python_even_with_completed_cache(repo, monkeypatch):
    store = repo / "state"
    (store / "turns").mkdir(parents=True)
    (store / "turns/cached.json").write_text("{}")
    monkeypatch.setenv("PLUGIN_DATA", str(store))
    monkeypatch.setenv("CODE_GUARD_PYTHON", "/usr/bin/false")
    for name in ("UserPromptSubmit", "Stop"):
        payload = dict(hook_event_name=name, session_id="test", cwd=str(repo))
        assert not subprocess.check_output(["/bin/bash", PLUGIN / "hooks/run.sh"], cwd=repo,
                                           input=json.dumps(payload).encode())
