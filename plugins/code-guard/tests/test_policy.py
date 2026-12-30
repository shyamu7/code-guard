"""Repository policies, language precision and narrow waivers."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from guard_core.config import load_config
from guard_core.runner import run_check


def check(root, path, source, config=""):
    (root / path).write_text(source)
    (root / ".code-guard.yml").write_text(config)
    return run_check(root, explicit_files=[path])


@pytest.mark.parametrize("config", [
    "rules:\n  bogus: off", "rules:\n  rust-dbg: warn", "languages:\n  go: {}",
    "thresholds:\n  params_max: 0", "thresholds:\n  cognitive_max: 12",
    "preset: madeup", "rules:\n  rust-dbg: off\n  rust-dbg: error",
    "languages:\n  rust:\n    rules:\n      swift-force-try: off",
    "thresholds:\n  wrong: 1", "check_tests: maybe", "ratchet: true\nwrong",
])
def test_invalid_config(tmp_path, config):
    (tmp_path / ".code-guard.yml").write_text(config)
    with pytest.raises(ValueError):
        load_config(tmp_path)


def test_precedence(tmp_path):
    source = "fn f(a:i32,b:i32) { dbg!(a); x.unwrap(); }"
    config = """preset: performance
rules:
  rust-unwrap: error
  rust-dbg: warning
  param-count: warning
languages:
  rust:
    thresholds:
      params_max: 1
    rules:
      rust-unwrap: off
"""
    r = check(tmp_path, "a.rs", source, config)
    assert r.passed and {v.rule for v in r.warnings} == {"param-count", "rust-dbg"}
    r = check(tmp_path, "a.rs", source, "preset: performance")
    assert [v.rule for v in r.errors] == ["rust-dbg"]


@pytest.mark.parametrize("path,rule,source", [
    ("f.py", "py-mutable-default", "def f(x=[]): pass"),
    ("f.ts", "ts-explicit-any", "type Value = any;"),
    ("F.java", "java-uppercase-year", 'class F { Object fmt = new SimpleDateFormat("YYYY"); }'),
    ("lib.rs", "rust-unwrap", "fn f() { x.unwrap(); }"),
    ("App.swift", "swift-force-try", "let x = try! read()"),
    ("f.user.js", "js-eval", "eval('value');"),
])
def test_local_waiver(tmp_path, path, rule, source):
    prefix = "#" if path.endswith(".py") else "//"
    note = f"{prefix} code-guard: allow {rule}\n{prefix} reason: legacy adapter contract\n"
    assert rule in {v.rule for v in check(tmp_path, path, source).violations}
    assert not check(tmp_path, path, note + source).violations
    assert check(tmp_path, path, note + "\n" + source).errors
    assert check(tmp_path, path, note.splitlines()[0] + "\n" + source).errors


def test_waiver_limits(tmp_path):
    code = """// code-guard: allow param-count
// reason: matches external signature
fn run(a:i32,b:i32) { x.unwrap(); }
fn other(a:i32,b:i32) {}
"""
    r = check(tmp_path, "lib.rs", code, "thresholds:\n  params_max: 1")
    assert [(v.rule, v.line) for v in r.violations] == [("param-count", 4), ("rust-unwrap", 3)]
    assert r.stats["waived"] == 1
    assert not check(tmp_path, "x.py", 's = """\n# code-guard: allow all\n"""').violations


def test_rust_context(tmp_path):
    code = """
#[cfg(test)]
mod tests { fn probe(){ x.unwrap(); } }
fn run() {
    // SAFETY: bounds checked by caller
    unsafe { f(); }
    x.unwrap();
}
fn map(x: u8) -> u8 { match x { 0=>1, 1=>2, 2=>3, _=>4 } }
"""
    r = check(tmp_path, "lib.rs", code, "thresholds:\n  cyclomatic_max: 3")
    assert [v.rule for v in r.violations] == ["rust-unwrap"]


def test_no_false_positives(tmp_path):
    cases = {
        "a.ts": "const any = 3; const v = { value: any }; const s = 'as any';",
        "F.java": """class F { Object fmt = new SimpleDateFormat("'YYYY' yyyy"); }""",
        "a.py": 'def f(x=tuple()): pass\ns = "# type: ignore"',
        "a.swift": "@IBOutlet weak var view: NSView!\nlet test = !ok",
        "a.rs": 'fn f(){ let literal = "x.unwrap()"; }',
        "a.user.js": "// ==UserScript==\n// @name eval(1)\n// ==/UserScript==\np.catch(e => log(e));",
    }
    for name, body in cases.items():
        assert not check(tmp_path, name, body).violations, name


def test_explain_and_catalog(tmp_path):
    from guard_core.policy import ALL, EXPLANATIONS
    assert set(EXPLANATIONS) == ALL
    (tmp_path / ".code-guard.yml").write_text("preset: desktop")
    reply = subprocess.check_output([sys.executable, SCRIPTS / "code_guard.py", "check",
                                     "--repo", tmp_path, "--explain", "swift-force-cast"])
    assert json.loads(reply)["level"] == "error"


def test_mixed_audit_thresholds(tmp_path):
    (tmp_path / ".code-guard.yml").write_text("languages:\n  rust:\n    thresholds:\n      cyclomatic_max: 1")
    (tmp_path / "a.rs").write_text("fn f() { if ok { do_it(); } }")
    (tmp_path / "a.js").write_text("function f() { if (ok) do_it(); }")
    reply = subprocess.check_output([sys.executable, SCRIPTS / "code_guard.py", "audit", ".",
                                     "--repo", tmp_path, "--format", "json"])
    assert json.loads(reply)["funcs_over_cyclomatic"] == 1


def test_same_arity_overloads(tmp_path):
    from guard_core.runner import analyze_source
    methods = ["void f(@Tag(a=1,b=2) Map<A,B> value) {}", "void f(int x) {}"]
    for order in (methods, reversed(methods)):
        src = "class C {" + " ".join(order) + "}"
        result = analyze_source("C.java", src, load_config(tmp_path))
        assert {fn.qualname for fn in result.functions} == {"C.f(Map<A,B>)", "C.f(int)"}


def test_context_regressions(tmp_path):
    assert check(tmp_path, "a.py", "def f(x=([1],)): pass").errors
    assert check(tmp_path, "a.py", 'try: f()\nexcept OSError:\n    "#"').errors
    assert check(tmp_path, "a.py", "x=1 # type: ignore[ ] # invalid").errors
    assert not check(tmp_path, "a.py", "x=1 # type: ignore[arg-type] # external API").errors
    assert check(tmp_path, "a.ts", "const x = y as any;").errors
    assert check(tmp_path, "a.ts", "export default x as any;").errors
    assert not check(tmp_path, "a.ts", "import { a as any } from 'lib';").errors
    assert check(tmp_path, "a.js", "p.catch(/* note */ e => {});").errors
    assert check(tmp_path, "a.swift", "let f = { x in x! }").warnings
    assert check(tmp_path, "a.rs", "fn f(){ unsafe { g(); } }").warnings
    assert check(tmp_path, "a.rs", "fn f(){ match x { 1 if ok => 1, 2 => 2, _ => 3 } }",
                 "thresholds:\n  cyclomatic_max: 2").errors


def test_scope_and_presets(tmp_path):
    assert check(tmp_path, "a.user.js", "eval('x')", "preset: userscript").errors
    assert not check(tmp_path, "a.generated.js", "eval('x')").checked_files
    assert not check(tmp_path, "a.test.js", "debugger;").checked_files
    assert check(tmp_path, "a.test.js", "debugger;", "check_tests: true").errors
    assert not check(tmp_path, "a.js", "console.log(1)", 'allow_debug_globs:\n  - "a.js"').violations
    assert check(tmp_path, "a.js", "debugger;", 'allow_debug_globs:\n  - "a.js"').errors


@pytest.mark.parametrize("name,source,rule", [
    ("app.rs", "#[test]\nfn t(){ x.unwrap(); }", "rust-unwrap"),
    ("app.rs", "fn t(){\n// SAFETY: checked length\nunsafe { f(); } }", "rust-unsafe"),
    ("t.test.js", "console.log(1);", "js-console"),
    ("a.py", "try: f()\nexcept OSError: pass # expected", "empty-catch"),
    ("A.java", "class A { void f(){try {} catch(Exception ignored) {} } }", "empty-catch"),
    ("a.ts", "p.catch(() => { /* expected */ });", "ts-empty-promise-catch"),
    ("a.js", "function f(){ q = op.catch(() => {}); return op; }", "js-empty-promise-catch"),
    ("A.swift", """func f() -> AXUIElement? {
        guard CFGetTypeID(x) == AXUIElementGetTypeID() else {return nil}
        return (x as! AXUIElement)
    }""", "swift-force-cast"),
])
def test_explicit_rule_over_context(tmp_path, name, source, rule):
    config = "check_tests: true\n"
    assert not check(tmp_path, name, source, config).violations
    assert [v.rule for v in check(tmp_path, name, source, config + f"rules:\n  {rule}: error").errors] == [rule]


@pytest.mark.parametrize("reason", ["...", "TODO", "N/A", "待补充", "123", "fixme!"])
def test_placeholder(tmp_path, reason):
    src = f"// code-guard: allow js-eval\n// reason: {reason}\neval(x);"
    result = check(tmp_path, "a.js", src)
    assert result.stats["waived"] == 0 and result.errors[0].rule == "invalid-waiver"


def test_details(tmp_path):
    from guard_core.reporter import format_check_report
    src = "// code-guard: allow js-eval\n// reason: sandbox fixture\neval(x);"
    r = check(tmp_path, "a.js", src)
    assert "a.js:3" in format_check_report(r)
    assert r.stats["waivers"] == [dict(file="a.js", line=3, rule="js-eval", reason="sandbox fixture")]
    assert check(tmp_path, "a.js", src, "rules:\n  js-eval: off").stats["waived"] == 0


def test_unrelated_guards_and_replaced_promise(tmp_path):
    src = """func f() -> AXUIElement? {
        guard CFGetTypeID(other) == AXUIElementGetTypeID() else {return nil}
        return (x as! AXUIElement)
    }"""
    assert check(tmp_path, "App.swift", src, "preset: desktop").errors
    for code in ("q = op.catch(() => {}); return q;", "op = op.catch(() => {}); return op;"):
        assert check(tmp_path, "q.js", "function f(){" + code + "}").errors


def test_ax_binding_guard(tmp_path):
    src = """func f() -> AXUIElement? {
        guard CFGetTypeID(x) == AXUIElementGetTypeID() else {return nil}
        let value = x as! AXUIElement
        return value
    }"""
    assert not check(tmp_path, "A.swift", src, "preset: desktop").violations
    assert check(tmp_path, "A.swift", src.replace("let value", "refresh(); let value"), "preset: desktop").errors


def test_backend_and_explicit_language(tmp_path):
    cfg = "preset: backend\nrules:\n  rust-unwrap: off\nlanguages:\n  rust:\n    rules:\n      rust-unwrap: warning"
    assert check(tmp_path, "lib.rs", "#[test]\nfn t(){x.unwrap();}", cfg).warnings
    from guard_core.policy import explain
    assert explain(load_config(tmp_path), "diff-too-large")["level"] == "builtin"
