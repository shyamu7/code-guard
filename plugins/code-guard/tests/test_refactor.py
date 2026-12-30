"""Black-box tests of the shipped baseline and compare commands."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

CLI = Path(__file__).resolve().parents[1] / "scripts/code_guard.py"


def cli(root, *args, status=0):
    child = subprocess.run([sys.executable, "-IB", CLI, *args, "--repo", root, "--format", "json"],
                           text=True, capture_output=True, cwd=root)
    assert child.returncode == status, (child.stdout, child.stderr)
    return json.loads(child.stdout) if not status else child.stderr


def test_complete_baseline_and_comparison(tmp_path):
    path = tmp_path / "a.py"
    original = "".join(f"def f{i}(x): return x\n" for i in range(25))
    path.write_text(original + "def gone(): return 'PRIVATE_LITERAL'\n")
    snapshot = Path(cli(tmp_path, "baseline")["snapshot"])
    try:
        assert snapshot.parent != tmp_path
        saved = snapshot.read_text()
        assert "PRIVATE_LITERAL" not in saved and str(tmp_path) not in saved
        assert len(json.loads(saved)["functions"]) == 26
        same = cli(tmp_path, "compare", snapshot)
        assert not same["changed"] and not same["added"] and not same["removed"]
        path.write_text(original.replace("f20(x): return x", "f20(x): return x if x else 0")
                        + "def step1(x): return helper(x)\n")
        report = cli(tmp_path, "compare", snapshot)
        assert report["changed"][0]["name"] == "f20"
        assert report["changed"][0]["delta"]["cyclomatic"] == 1
        assert report["removed"][0]["name"] == "gone"
        assert {"mechanical-split", "trivial-wrapper"} <= {x["rule"] for x in report["warnings"]}
    finally:
        snapshot.unlink()


def test_reject_mismatches_and_bad_inputs(tmp_path):
    out = tmp_path / "snapshot.json"
    cli(tmp_path, "baseline", status=2)
    cli(tmp_path, "baseline", "..", status=2)
    (tmp_path / "a.py").write_text("def f(): pass")
    cli(tmp_path, "baseline", ".", "--output", out)
    cli(tmp_path, "baseline", "--output", out, status=2)
    (tmp_path / ".code-guard.yml").write_text("thresholds:\n  params_max: 3\n")
    cli(tmp_path, "compare", out, status=2)
    out.write_text("{}")
    cli(tmp_path, "compare", out, status=2)


def test_explicit_incomplete_and_moved(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("def happy(): pass")
    out = tmp_path / "saved.json"
    cli(tmp_path, "baseline", "--output", out)
    f.rename(tmp_path / "moved.py")
    result = cli(tmp_path, "compare", out)
    assert result["added"] and result["removed"] and not result["changed"]
    (tmp_path / "broken.py").write_text("def broken(")
    result = cli(tmp_path, "compare", out)
    assert not result["complete"] and "broken.py" in result["after"]["incomplete"]


@pytest.mark.parametrize("name,body", [
    ("a.rs", "fn step1(x:i32) -> i32 { helper(x) }"),
    ("a.swift", "func step1(_ x: Int) -> Int { return helper(x) }"),
    ("a.java", "class A { int step1(int x) { return helper(x); } }"),
    ("a.ts", "function step1(x: number) { return helper(x); }"),
    ("a.js", "function step1(x) { return helper(x); }"),
])
def test_mechanical_helpers(tmp_path, name, body):
    (tmp_path / "seed.py").write_text("x = 1")
    out = tmp_path / "snap.json"
    cli(tmp_path, "baseline", "--output", out)
    (tmp_path / name).write_text(body)
    report = cli(tmp_path, "compare", out)
    assert "mechanical-split" in {x["rule"] for x in report["warnings"]}


def test_split_advice_and_regression(tmp_path):
    path = tmp_path / "work.py"
    path.write_text("def work(a,b,c):\n    if a: return b\n    return c\n")
    out = tmp_path / "before.json"
    cli(tmp_path, "baseline", "--output", out)
    path.write_text("""def work(a,b,c): return step1(a,b,c)
def step1(a,b,c): return step2(a,b,c)
def step2(a,b,c): return service(a,b,c)
def decide(a,b,c): return a
""")
    report = cli(tmp_path, "compare", out)
    assert {"fragmentation-growth", "parameter-forwarding"} <= {w["rule"] for w in report["warnings"]}
    assert report["changed"][0]["delta"]["cyclomatic"] == -1


def test_displacement_and_thresholds(tmp_path):
    path = tmp_path / "work.py"
    (tmp_path / ".code-guard.yml").write_text("thresholds:\n  cyclomatic_max: 2\n")
    path.write_text("def work(x):\n    if x: return 1\n    if not x: return 2\n")
    out = tmp_path / "before.json"
    cli(tmp_path, "baseline", "--output", out)
    path.write_text("def work(x): return 1 if x else extra(x)\ndef extra(x): return 2 if not x else 0\n")
    report = cli(tmp_path, "compare", out)
    assert "complexity-displacement" in {w["rule"] for w in report["warnings"]}
    assert report["changed"][0]["cleared"] == ["cyclomatic"]
    path.write_text("def work(x):\n" + "".join(f"    if x == {i}: return x\n" for i in range(4)))
    report = cli(tmp_path, "compare", out)
    assert report["changed"][0]["delta"]["cyclomatic"] == 2


def test_closures_only_flag_changed_measurements(tmp_path):
    f = tmp_path / "list.js"
    f.write_text("items.map(x => x);")
    out = tmp_path / "snap.json"
    cli(tmp_path, "baseline", "--output", out)
    f.write_text("\nitems.map(x => x);")
    result = cli(tmp_path, "compare", out)
    assert not result["ambiguous"] and result["changed_files"]
    f.write_text("items.map(x => x ? x : 1);")
    result = cli(tmp_path, "compare", out)
    assert result["ambiguous"] and not result["changed"]


def test_cycle_and_file_inventory(tmp_path):
    (tmp_path / "a.js").write_text("export const x = 1;")
    out = tmp_path / "snap.json"
    cli(tmp_path, "baseline", "--output", out)
    (tmp_path / "a.js").write_text('import "./b";')
    (tmp_path / "b.js").write_text('import "./a";')
    result = cli(tmp_path, "compare", out)
    assert result["added_cycles"] == [["a.js", "b.js"]]
    assert result["added_files"] == ["b.js"]
