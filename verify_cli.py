"""Exercise the installed console command outside the source tree."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

PLUGIN = Path(__file__).resolve().parent / "plugins/code-guard"


def run(*args, status=0):
    result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
    if result.returncode != status:
        raise RuntimeError(f"{args}: {result.returncode}\n{result.stdout}\n{result.stderr}")
    return result.stdout


def check_hooks(source):
    run("code-guard", "install-hook")
    run("code-guard", "install-hook", status=2)
    run("code-guard", "update-hook")
    assert json.loads(run("code-guard", "doctor", "--format", "json"))["pre_commit"] == "managed"
    source.write_text("def bad(a,b,c,d,e,f,g): return a\n")
    run("git", "add", "src")
    run("git", "commit", "-qm", "bad", status=1)
    source.write_text("def good(): return 1\n")
    run("git", "add", "src")
    run("git", "commit", "-qm", "good")
    run("code-guard", "uninstall-hook")
    assert not Path(".git/hooks/pre-commit").exists()


def verify():
    version = json.loads((PLUGIN / ".codex-plugin/plugin.json").read_text())["version"]
    root = PLUGIN.parents[1]
    claude = root / "adapters/claude/.claude-plugin/plugin.json"
    market = root / ".claude-plugin/marketplace.json"
    hermes = root / "adapters/hermes/plugin.yaml"
    assert version == json.loads(claude.read_text())["version"]
    assert version == json.loads(market.read_text())["plugins"][0]["version"]
    assert f"version: {version}" in hermes.read_text().splitlines()
    bundled = [sys.executable, "-IB", PLUGIN / "scripts/code_guard.py"]
    assert run("code-guard", "--version") == run(*bundled, "--version") == f"Code Guard {version}\n"
    run("git", "init", "-q")
    run("git", "config", "user.name", "Tester")
    run("git", "config", "user.email", "tester@example.org")
    run("code-guard", "init")
    assert Path(".code-guard.yml").is_file()
    Path("src").mkdir()
    source = Path("src/sample.py")
    source.write_text("def ok(): return 1\n")
    Path("src/lib.rs").write_text("fn ok() -> i32 { 1 }\n")
    Path("src/app.swift").write_text("func ok() -> Int { return 1 }\n")
    Path("src/script.js").write_text("function ok() { return 1; }\n")
    Path("src/math.ts").write_text("function ok(): number { return 1; }\n")
    Path("src/App.java").write_text("class App { int ok() { return 1; } }\n")
    run("git", "add", "src")
    run("code-guard", "check", "--staged")
    audit = ["audit", "src", "--format", "json"]
    assert json.loads(run("code-guard", *audit)) == json.loads(run(*bundled, *audit))
    for index, (writer, reader) in enumerate([(["code-guard"], bundled), (bundled, ["code-guard"])]):
        snapshot = f"baseline-{index}.json"
        run(*writer, "baseline", "src", "--output", snapshot)
        result = json.loads(run(*reader, "compare", snapshot, "--format", "json"))
        assert result["complete"] and result["before"]["files"] == 6
        assert result["before"] == result["after"] and not result["changed"]
    if os.name == "posix":
        check_hooks(source)


if __name__ == "__main__":
    from contextlib import chdir

    for key in ("PYTHONPATH", "CODE_GUARD_PYTHON", "CODEX_HOME", "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        os.environ.pop(key, None)
    os.environ["GIT_CONFIG_GLOBAL"] = os.devnull
    with tempfile.TemporaryDirectory(prefix="guard cli ") as directory, chdir(directory):
        verify()
    print("Installed CLI and plugin interoperability passed.")
