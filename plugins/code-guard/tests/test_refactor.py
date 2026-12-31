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
def step2(a,b,c): return decide(a,b,c)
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


@pytest.mark.parametrize("other", ["work.py", "other.py"])
def test_unrelated_additions_do_not_explain_a_reduction(tmp_path, other):
    path = tmp_path / "work.py"
    path.write_text("def work(x):\n    if x: return 1\n    return 0\n")
    out = tmp_path / "before.json"
    cli(tmp_path, "baseline", "--output", out)
    path.write_text('def work(x): return "parse(x)"  # parse(x)\n')
    with (tmp_path / other).open("a") as stream:
        for name in ("parse", "load", "save"):
            stream.write(f"def {name}(x): return 1 if x else 0\n")
    report = cli(tmp_path, "compare", out)
    assert not report["warnings"]


@pytest.mark.parametrize("suffix,template", [
    ("rs", "fn NAME(x: bool) { BODY }"),
    ("swift", "func NAME(_ x: Bool) { BODY }"),
    ("java", "void NAME(boolean x) { BODY }"),
    ("ts", "function NAME(x: boolean) { BODY }"),
    ("js", "function NAME(x) { BODY }"),
])
def test_connected_helpers_in_brace_languages(tmp_path, suffix, template):
    def write(rows):
        source = "\n".join(template.replace("NAME", name).replace("BODY", body)
                           for name, body in rows)
        if suffix == "java":
            source = "class A {\n" + source + "\n}"
        (tmp_path / f"A.{suffix}").write_text(source)

    out = tmp_path / "before.json"
    write([("work", "if (x) { return; }")])
    cli(tmp_path, "baseline", "--output", out)
    write([("work", "parse(x);"), ("parse", "load(x);"), ("load", "save(x);"),
           ("save", "parse(x);"), ("other", "load(x); load(x);")])
    report = cli(tmp_path, "compare", out)
    assert report["complete"]
    warning, = [w for w in report["warnings"] if w["rule"] == "fragmentation-growth"]
    assert [n.split(".")[-1] for n in warning["chain"]] == ["work", "parse", "load", "save"]
    assert warning["single_caller"] == [warning["chain"][-1]]


def test_independent_extractions_in_one_file(tmp_path):
    path = tmp_path / "pool.py"
    path.write_text("""class Pool:
    def setup(self, x):
        if x: return 1
        return 0
def experiment(x):
    if x: return 1
    return 0
""")
    out = tmp_path / "before.json"
    cli(tmp_path, "baseline", "--output", out)
    path.write_text("""class Pool:
    def setup(self, x): return resolve(x)
def resolve(x): return scope(x)
def scope(x): return x
def experiment(x): return contrast(x)
def contrast(x): return x
""")
    result = cli(tmp_path, "compare", out)
    assert not any(w["rule"] == "fragmentation-growth" for w in result["warnings"])


def test_local_displacement_even_with_unrelated_peak(tmp_path):
    path = tmp_path / "work.py"
    noise = "def unchanged(x): return 1 if x else 2 if x else 3 if x else 4\n"
    path.write_text(noise + "def work(x): return 1 if x else 2 if x else 3\n")
    out = tmp_path / "before.json"
    cli(tmp_path, "baseline", "--output", out)
    path.write_text(noise + """def work(x): return 1 if x else decide(x)
def decide(x): return 2 if x else 3
""")
    warning, = cli(tmp_path, "compare", out)["warnings"]
    assert warning["rule"] == "complexity-displacement"
    assert warning["chain"] == ["work", "decide"]
    assert (warning["peak_before"], warning["peak_after"]) == (3, 2)
    assert warning["decisions_before"] == warning["decisions_after"] == 2


@pytest.mark.parametrize("suffix,original,updated", [
    ("rs", """impl Search {
    fn run(&self) { if true { return; } }
}""", """impl Search {
    fn run(&self) { self.expand(); }
    fn expand(&self) { self.moves(); self.accept(); }
    fn moves(&self) {}
    fn accept(&self) {}
    fn preview(&self) { self.moves(); }
}"""),
    ("swift", """class Search {
    func run() { if true { return } }
}""", """class Search {
    func run() { expand() }
    func expand() { moves(); accept(); accept() }
    func moves() {}
    func accept() {}
    func preview() { moves() }
}"""),
])
def test_shared_method_and_repeated_calls(tmp_path, suffix, original, updated):
    path = tmp_path / f"search.{suffix}"
    path.write_text(original)
    out = tmp_path / "before.json"
    cli(tmp_path, "baseline", "--output", out)
    path.write_text(updated)
    report = cli(tmp_path, "compare", out)
    warning, = [w for w in report["warnings"] if w["rule"] == "fragmentation-growth"]
    assert warning["count"] == 3
    assert set(warning["single_caller"]) == {"Search.accept", "Search.expand"}


def test_javascript_callback_is_not_a_direct_call(tmp_path):
    path = tmp_path / "reader.js"
    path.write_text("function read(x) { if (x) return 1; return 0; }")
    out = tmp_path / "before.json"
    cli(tmp_path, "baseline", "--output", out)
    path.write_text("""function read(x) { return () => parse(x); }
function parse(x) { return clean(x); }
function clean(x) { return format(x); }
function format(x) { return x; }
""")
    result = cli(tmp_path, "compare", out)
    assert not any(w["rule"] == "fragmentation-growth" for w in result["warnings"])


def test_ambiguous_helper_is_not_resolved(tmp_path):
    path = tmp_path / "work.py"
    path.write_text("def work(x): return 1 if x else 0\n")
    out = tmp_path / "before.json"
    cli(tmp_path, "baseline", "--output", out)
    path.write_text("""def work(x): return parse(x)
def parse(x): return load(x)
def parse(x): return save(x)
def load(x): return save(x)
def save(x): return x
""")
    assert not any(w["rule"] == "fragmentation-growth"
                   for w in cli(tmp_path, "compare", out)["warnings"])


def git(root, *args):
    return subprocess.check_output(["git", "-c", "user.name=Test", "-c",
                                    "user.email=test@example.org", *args], cwd=root).strip()


@pytest.fixture
def history(tmp_path, monkeypatch):
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "empty-config"))
    git(tmp_path, "init", "-q", "-b", "main")
    source = tmp_path / "my src"
    source.mkdir()
    (source / "old.py").write_text("def work(x): return 1 if x else 2 if x else 0\n")
    (tmp_path / ".gitignore").write_text("ignored.py\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "original")
    return tmp_path


def test_git_comparison_respects_scope_and_index(history):
    path = history / "my src/old.py"
    path.write_text("def work(x): return 0\n")
    git(history, "add", ".")
    path.write_text("def work(x): return 1 if x else more(x)\ndef more(x): return 2 if x else 0\n")
    (path.parent / "added.py").write_text("x = 1")
    (path.parent / "ignored.py").write_text("x = 2")
    (history / "outside.py").write_text("x = 3")
    index = git(history, "write-tree")
    report = cli(history, "compare", "--base", "main", "--target", "my src")
    assert report["base_commit"] == git(history, "rev-parse", "HEAD").decode()
    assert report["added_files"] == ["my src/added.py"]
    assert report["warnings"][0]["rule"] == "complexity-displacement"
    assert git(history, "write-tree") == index


def test_git_comparison_of_deleted_scope_and_ancestor(history):
    git(history, "rm", "-q", "my src/old.py")
    git(history, "commit", "-qm", "remove")
    result = cli(history, "compare", "--base", "HEAD~1", "--target", "my src")
    assert result["removed_files"] == ["my src/old.py"]
    assert result["after"]["files"] == 0
    (history / "new.py").write_text("x = 1")
    assert cli(history, "compare", "--base", "HEAD")["added_files"] == ["new.py"]


@pytest.mark.parametrize("args", [
    ["--base", "no-such-ref"], ["--base", "HEAD", "--target", "../"],
    ["--base", "HEAD", "--target", "missing"], ["snapshot", "--base", "HEAD"],
    ["snapshot", "--target", "src"], [],
])
def test_invalid_git_comparison(history, args):
    cli(history, "compare", *args, status=2)


@pytest.mark.parametrize("suffix,template", [
    ("py", "def price(x): return x * 17"),
    ("ts", "function price(x: number) { return x * 17; }"),
    ("java", "class Order { int price(int x) { return x * 17; } }"),
    ("rs", "fn price(x: i32) -> i32 { x * 17 }"),
    ("swift", "func price(_ x: Int) -> Int { return x * 17 }"),
    ("js", "function price(x) { return x * 17; }"),
    ("js", "const price = x => x * 17;"),
])
def test_move_and_rename(tmp_path, suffix, template):
    old = tmp_path / f"old.{suffix}"
    old.write_text(template)
    snapshot = tmp_path / "before.json"
    cli(tmp_path, "baseline", "--output", snapshot)
    new = old.rename(tmp_path / f"new.{suffix}")
    new.write_text("\n" + template.replace("price", "step1"))
    report = cli(tmp_path, "compare", snapshot)
    match, = report["relocations"]
    assert match["kind"] == "moved-and-renamed"
    assert match["before"]["file"] == old.name and match["before"]["line"] == 1
    assert match["after"]["file"] == new.name and match["after"]["line"] == 2
    assert match["after"]["name"].endswith("step1")
    assert not report["added"] and not report["removed"] and not report["warnings"]


def test_git_move_then_rename(history):
    path = history / "my src/old.py"
    moved = path.rename(history / "new.py")
    report = cli(history, "compare", "--base", "HEAD")
    assert report["relocations"][0]["kind"] == "moved"
    assert report["removed_files"] == ["my src/old.py"] and report["added_files"] == ["new.py"]
    moved.rename(path)
    path.write_text(path.read_text().replace("work", "evaluate"))
    result = cli(history, "compare", "--base", "HEAD")
    assert result["relocations"][0]["kind"] == "renamed"
    text = subprocess.check_output([sys.executable, "-IB", CLI, "compare", "--base", "HEAD"],
                                   cwd=history, text=True)
    assert "renamed  my src/old.py:1 work -> my src/old.py:1 evaluate" in text


@pytest.mark.parametrize("case", ["duplicate", "copy", "literal", "incomplete", "legacy", "overload"])
def test_uncertain_moves_keep_inventory(tmp_path, case):
    source = "def price(x): return x + 'PRIVATE_LITERAL'\n"
    old = tmp_path / "old.py"
    old.write_text(source + ("def price(x): return x * 2\n" if case == "overload" else ""))
    if case == "duplicate":
        (tmp_path / "existing.py").write_text(source.replace("price", "other"))
    snapshot = tmp_path / "baseline.json"
    cli(tmp_path, "baseline", "--output", snapshot)
    assert "PRIVATE_LITERAL" not in snapshot.read_text()
    if case == "legacy":
        data = json.loads(snapshot.read_text())
        data["functions"][0].pop("fingerprint")
        snapshot.write_text(json.dumps(data))
    if case != "copy":
        old.unlink()
    if case == "incomplete":
        (tmp_path / "bad.py").write_text("def broken(")
    if case == "literal":
        source = source.replace("PRIVATE_LITERAL", "DIFFERENT")
    (tmp_path / "new.py").write_text(source.replace("price", "cost"))
    report = cli(tmp_path, "compare", snapshot)
    assert not report["relocations"] and report["added"]
    assert bool(report["removed"]) == (case != "copy")


@pytest.mark.parametrize("parameter,expected", [("parse", False), ("callback", True)])
def test_callback_shadowing(tmp_path, parameter, expected):
    path = tmp_path / "callback.py"
    header = f"def run(x, {parameter}): return 1 if x else "
    path.write_text(header + "2 if x is None else 3\n")
    snapshot = tmp_path / "before.json"
    cli(tmp_path, "baseline", "--output", snapshot)
    path.write_text(header + "parse(x)\ndef parse(x): return 2 if x is None else 3\n")
    rules = {w["rule"] for w in cli(tmp_path, "compare", snapshot)["warnings"]}
    assert ("complexity-displacement" in rules) == expected


@pytest.mark.parametrize("args,expected", [("a,a,a", False), ("a,b,c", True)])
def test_forwarding_requires_distinct_arguments(tmp_path, args, expected):
    path = tmp_path / "forward.py"
    path.write_text("x = 1\n")
    snapshot = tmp_path / "before.json"
    cli(tmp_path, "baseline", "--output", snapshot)
    path.write_text(f"def first(a,b,c): return dispatch({args})\ndef second(a,b,c): return report({args})\n")
    rules = {w["rule"] for w in cli(tmp_path, "compare", snapshot)["warnings"]}
    assert rules == ({"parameter-forwarding", "trivial-wrapper"} if expected else set())


def test_comparison_parses_each_distinct_file_version_once(history, monkeypatch):
    import ast
    from collections import Counter

    monkeypatch.syspath_prepend(str(CLI.parent))
    from guard_core.git_compare import git_snapshots

    path = history / "my src/old.py"
    extra = history / "untouched.py"
    extra.write_bytes(b"def untouched(x): return x + 7\n")
    git(history, "add", "untouched.py")
    git(history, "commit", "-qm", "second module")
    extra.write_bytes(b"def untouched(x): return x + 7\r\n")
    path.write_text("def work(x): return x + 2\n")
    calls = Counter()
    parse = ast.parse

    def record(source, *args, **kwargs):
        calls[source] += 1
        return parse(source, *args, **kwargs)

    monkeypatch.setattr(ast, "parse", record)
    _, before, after = git_snapshots(history, "HEAD", ".", None)
    assert calls[extra.read_text()] == 1
    assert calls[path.read_text()] == 1
    assert calls[git(history, "show", "HEAD:my src/old.py").decode() + "\n"] == 1
    assert all(row["fingerprint"] for row in before["functions"] + after["functions"])
