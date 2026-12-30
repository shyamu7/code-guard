"""Integration coverage for the three Tree-sitter adapters."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from guard_core.config import GuardConfig
from guard_core.runner import analyze_source, detect_repo_languages, run_audit, run_check


def analyze(path, source):
    return analyze_source(path, source, GuardConfig())


def test_rust_impl_match_and_literals():
    result = analyze("src/lib.rs", '''
impl<T> Board<T> {
    unsafe fn run(&self, x: usize) {
        let s = r#"panic!(); x.expect("a")"#;
        // a.unwrap()
        if x > 0 && x < 4 { a.unwrap(); }
        match x { 0 => panic!("x"), _ => unsafe { f(); } }
    }
}
''')
    fn, = result.functions
    assert fn.params == 1 and "Board" in fn.qualname
    assert fn.cyclomatic >= 4 and fn.max_bool_ops == 1
    assert {v.rule for v in result.violations} == {"rust-unsafe", "rust-unwrap", "rust-panic"}
    assert all(v.severity == "warning" for v in result.violations)


def test_swift_guard_and_force():
    result = analyze("App.swift", """
struct Example {
    func run(_ x: Int, value y: Int?) -> Int {
        guard x != 0 && y != nil else { return 0 }
        let a = try! read() as! Int
        return y! + a
    }
}
""")
    fn, = result.functions
    assert fn.params == 2 and fn.max_bool_ops == 1
    assert {v.rule for v in result.violations} == {"swift-force-try", "swift-force-cast", "swift-force-unwrap"}


@pytest.mark.parametrize("ext", ["js", "jsx", "mjs", "cjs", "user.js"])
def test_js_arrow_and_catch(ext):
    result = analyze("script." + ext, """
const app = (a, b) => {
  const s = /eval\\(foo/;
  try { if (a && b) eval(a); } catch (err) {}
};
""")
    fn, = result.functions
    assert fn.name == "app" and fn.params == 2 and fn.max_nesting == 1
    assert [v.rule for v in result.violations] == ["js-eval", "empty-catch"]


def test_detection_exclusions_and_cycles(tmp_path):
    for name in ("a.js", "b.cjs", "a.py", "a.java", "a.ts", "lib.rs", "App.swift", "app.min.js"):
        (tmp_path / name).touch()
    (tmp_path / "a.js").write_text('import "./b.cjs";')
    (tmp_path / "b.cjs").write_text('require("./a");')
    assert len(detect_repo_languages(tmp_path)) == 6
    files, cycles, _ = run_audit(tmp_path, ".")
    assert len(files) == 7 and ("a.js", "b.cjs") in cycles


def test_rust_cycle(tmp_path):
    (tmp_path / "a.rs").write_text("use crate::b::Thing;")
    (tmp_path / "b.rs").write_text("use crate::a::{X, Y};")
    assert ("a.rs", "b.rs") in run_audit(tmp_path, ".")[1]


def test_malformed_input(tmp_path):
    (tmp_path / "bad.rs").write_text("fn f( {")
    assert not run_check(tmp_path, explicit_files=["bad.rs"]).passed


def test_swift_c_metatype_keeps_metrics(tmp_path):
    (tmp_path / "App.swift").write_text("""
func run(_ ptr: UnsafeRawPointer) {
    let f = unsafeBitCast(ptr, to: (@convention(c) () -> Int32).self)
}
""")
    report = run_check(tmp_path, explicit_files=["App.swift"])
    assert report.passed and [v.rule for v in report.warnings] == ["partial-parse"]


def test_swift_closure_and_jsx():
    closure, = analyze("App.swift", "let f = { x, y in x + y }").functions
    assert closure.params == 2 and closure.name == "f"
    widget = analyze("App.jsx", "const App = () => <div>{ok ? a : b}</div>;")
    assert not widget.parse_error and widget.functions[0].cyclomatic == 2


def test_js_promise_and_debug_rules():
    result = analyze("app.js", "p.catch(e => {}); debugger; console.log(1);")
    assert [v.rule for v in result.violations] == [
        "js-empty-promise-catch", "debug-residue", "js-console"
    ]
    assert not analyze("app.js", 'p.catch(e => report(e)); const x = "eval(1)";').violations


@pytest.mark.parametrize("name,template", [
    ("lib.rs", "fn run({}) {{}}"),
    ("App.swift", "func run({}) {{}}"),
    ("app.js", "function run({}) {{}}"),
])
def test_incremental_ratchet(tmp_path, name, template):
    import subprocess

    def write_function(count):
        suffix = {"lib.rs": ": i32", "App.swift": ": Int", "app.js": ""}[name]
        params = ", ".join(f"p{i}{suffix}" for i in range(count))
        (tmp_path / name).write_text(template.format(params) + "\n")

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init", "-q")
    write_function(8)
    git("add", name)
    base = git("write-tree")
    write_function(7)
    better = run_check(tmp_path, base_ref=base)
    assert better.checked_files == [name] and better.passed
    write_function(9)
    worse = run_check(tmp_path, base_ref=base)
    assert [v.rule for v in worse.errors] == ["param-count-ratchet"]
