"""Exercise an upstream Hermes checkout and a real Code Guard executable offline."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


def exercise(repo):
    from agent.runtime_cwd import set_session_cwd
    from hermes_cli.plugins import discover_plugins, get_plugin_manager, invoke_hook

    discover_plugins()
    plugin, = [p for p in get_plugin_manager().list_plugins() if p["name"] == "code-guard"]
    assert plugin["source"] == "user" and plugin["enabled"] and not plugin["error"], plugin
    assert plugin["hooks"] == 2 and plugin["version"] == "0.8.1", plugin
    set_session_cwd(str(repo))

    def event(hook, turn, **extra):
        replies = invoke_hook(hook, session_id="fixture", platform="cli", turn_id=turn, **extra)
        assert not replies, "An observer must not change the conversation"

    start, end = "pre_llm_call", "on_session_end"
    data = Path(os.environ["CODE_GUARD_DATA"]) / "turns"
    checks = unittest.TestCase()
    event(start, "original", user_message="private sentinel")
    snapshot, = data.glob("*.json")
    assert "private sentinel" not in snapshot.read_text()
    assert json.loads(snapshot.read_text())["pending"]
    (repo / "example.py").write_text("def f(a,b,c,d,e,f,g): return a\n")
    event(start, "original")
    with checks.assertLogs("code_guard.hermes", level="WARNING") as logs:
        event(end, "original", completed=True)
    assert "param-count" in logs.output[0]
    assert not json.loads(snapshot.read_text())["pending"]

    with checks.assertNoLogs("code_guard.hermes", level="WARNING"):
        event(start, "interrupted")
        event(end, "original", completed=True)
        assert json.loads(snapshot.read_text())["pending"]
        event(end, "interrupted", interrupted=True, completed=True)
        assert not snapshot.exists()
        event(start, "failed")
        event(end, "failed", failed=True)
        assert not snapshot.exists()
    print("Hermes discovery, two hooks, param-count, late end, interruption and failure passed")


def verify(source, binary):
    with TemporaryDirectory(prefix="hermes-guard-") as folder:
        home = Path(folder).resolve()
        profile = home / "hermes"
        plugin = profile / "plugins/code-guard"
        plugin.mkdir(parents=True)
        for name in ("plugin.yaml", "__init__.py"):
            shutil.copyfile(Path(__file__).with_name(name), plugin / name)
        (profile / "config.yaml").write_text("plugins:\n  enabled: [code-guard]\n")
        env = dict(
            PATH=os.defpath, HOME=str(home), HERMES_HOME=str(profile),
            CODE_GUARD_BIN=str(binary), CODE_GUARD_DATA=str(home / "state"),
            GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
        )
        repo = home / "target"
        subprocess.run(["git", "init", "-q", repo], check=True, env=env)
        subprocess.run(["git", "-C", repo, "config", "codeguard.stop", "warn"], check=True, env=env)
        # A separate interpreter imports Hermes only after selecting a disposable profile.
        bootstrap = (
            "import runpy,sys; from pathlib import Path; "
            "sys.path.insert(0, sys.argv[1]); "
            "runpy.run_path(sys.argv[2])['exercise'](Path(sys.argv[3]))"
        )
        subprocess.run([sys.executable, "-IB", "-c", bootstrap, source, Path(__file__).resolve(), repo],
                       check=True, cwd=home, env=env, timeout=60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hermes_source", type=Path)
    parser.add_argument("executable", type=Path)
    args = parser.parse_args()
    verify(args.hermes_source.resolve(), args.executable.absolute())
