"""Check the bundled example policies and the text and JSON views of findings."""
import json
from pathlib import Path
import sys

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "scripts"))
from guard_core.models import GuardReport, Violation
from guard_core.reporter import format_check_report
from guard_core.runner import run_check


@pytest.mark.parametrize("example, path, source, rule", [
    ("rust", "lib.rs", "fn f() { dbg!(1); }", "rust-dbg"),
    ("swift", "App.swift", "func f(_ x: Any) -> Int { return x as! Int }", "swift-force-cast"),
    ("userscript", "main.user.js", "eval('value');", "js-eval"),
])
def test_bundled_policies(tmp_path, example, path, source, rule):
    (tmp_path / path).write_text(source, encoding="utf-8")
    config = PLUGIN / "examples" / f"{example}.yml"
    report = run_check(tmp_path, explicit_files=[path], config_path=config)
    assert [v.rule for v in report.errors] == [rule]


def test_priorities_and_grouping_preserve_findings():
    items = [
        Violation("param-count", "warning", "a.py", 1, "warning", "warn advice"),
        Violation("param-count", "error", "b.py", 3, "three", "shared advice", "f"),
        Violation("param-count", "error", "a.py", 2, "two", "shared advice"),
        Violation("param-count", "error", "a.py", 8, "eight", "other advice"),
        Violation("hardcoded-secret", "error", "z.py", 1, "one", "rotate"),
    ]
    report = GuardReport("diff", "HEAD", violations=items)
    text = format_check_report(report)
    assert text.index("rotate") < text.index("shared advice") < text.index("other advice") < text.index("warn advice")
    assert text.count("shared advice") == 1
    assert text.index("a.py:2  two") < text.index("b.py:3 [f]  three")
    assert "a.py:8  eight" in text and "a.py:1  warning" in text
    result = json.loads(format_check_report(report, fmt="json"))
    assert result["violations"] == [v.to_dict() for v in items]
    assert result["error_count"] == 4 and result["warning_count"] == 1
