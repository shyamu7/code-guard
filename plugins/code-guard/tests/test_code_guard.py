"""Automated self-tests for code-guard across Python, TypeScript, Java, and Ratchet."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from guard_core.analyzer_brace import analyze_brace_language
from guard_core.analyzer_python import analyze_python
from guard_core.common_checks import (
    check_escape_hatches,
    check_incremental_duplicates,
    check_secrets,
)
from guard_core.config import GuardConfig, LayerRule, Thresholds
from guard_core.runner import run_audit, run_check


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=str(repo),
        check=True,
        capture_output=True,
        text=True,
    )


def _init_temp_git_repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    return tmp_path


def test_python_metrics_and_language_pack() -> None:
    src = """
from os import *

def bad(a, b, c, d, e, f, g=[]):
    if a and b and c and d and e and f:
        for i in range(10):
            if i > 1:
                if i > 2:
                    if i > 3:
                        try:
                            breakpoint()
                        except:
                            pass
"""
    fa = analyze_python("app/sample.py", src, GuardConfig())
    assert len(fa.functions) == 1
    fn = fa.functions[0]
    assert fn.params == 7
    assert fn.max_nesting >= 5
    assert fn.max_bool_ops == 5
    rules = {v.rule for v in fa.violations}
    assert "py-star-import" in rules
    assert "py-mutable-default" in rules
    assert "py-bare-except" in rules
    assert "empty-catch" in rules
    assert "debug-residue" in rules


def test_python_commented_except_is_allowed() -> None:
    src = """
def safe_close(obj):
    try:
        obj.close()
    except OSError:
        # 已经关闭的连接允许忽略
        pass
"""
    fa = analyze_python("app/safe.py", src, GuardConfig())
    assert not any(v.rule == "empty-catch" for v in fa.violations)


def test_typescript_metrics_and_language_pack() -> None:
    src = """
export function processOrder(a: any, b: string, c: number, d: number, e: number, f: number, g: number) {
  var total = 0;
  if (a && b && c && d && e && f) {
    for (let i = 0; i < 3; i++) {
      if (i > 0) {
        if (i > 1) {
          if (i > 2) {
            console.log(total);
          }
        }
      }
    }
  }
  try {
    Promise.resolve().catch(() => {});
  } catch (err) {
  }
  return total;
}
"""
    fa = analyze_brace_language("frontend/src/order.ts", src, "typescript", GuardConfig())
    assert len(fa.functions) == 1
    fn = fa.functions[0]
    assert fn.params == 7
    assert fn.max_nesting >= 5
    assert fn.max_bool_ops == 5
    rules = {v.rule for v in fa.violations}
    assert "ts-explicit-any" in rules
    assert "ts-no-var" in rules
    assert "ts-empty-promise-catch" in rules
    assert "empty-catch" in rules
    assert "debug-residue" in rules


def test_java_metrics_and_language_pack() -> None:
    src = """
package com.demo.order;

import com.alibaba.fastjson.JSON;
import java.text.SimpleDateFormat;
import java.util.concurrent.Executors;

public class OrderService {
    public void run(int a, int b, int c, int d, int e, int f, int g) {
        Executors.newFixedThreadPool(4);
        new SimpleDateFormat("YYYY-MM-dd");
        System.out.println("hi");
        try {
            if (a > 0 && b > 0 && c > 0 && d > 0 && e > 0 && f > 0) {
                for (int i = 0; i < 3; i++) {
                    if (i > 0) {
                        if (i > 1) {
                            if (i > 2) {
                                JSON.toJSONString(a);
                            }
                        }
                    }
                }
            }
        } catch (Exception e1) {
        }
        try {
            a++;
        } catch (Exception ignore) {
        }
    }
}
"""
    fa = analyze_brace_language("src/main/java/com/demo/order/OrderService.java", src, "java", GuardConfig())
    assert len(fa.functions) == 1
    fn = fa.functions[0]
    assert fn.params == 7
    assert fn.max_nesting >= 5
    assert fn.max_bool_ops == 5
    rules = [v.rule for v in fa.violations]
    assert "java-illegal-import" in rules
    assert "java-unbounded-executor" in rules
    assert "java-uppercase-year" in rules
    assert "debug-residue" in rules
    # Only the first empty catch (e1) should fail; `ignore` is allowed
    assert rules.count("empty-catch") == 1


def test_escape_hatches_and_secrets() -> None:
    py_src = "\n".join(
        [
            "x = 1  # noqa",
            "y = 2  # noqa: C901  # 状态机分发",
            'api_key = "sk-1234567890abcdef1234567890"',
            'sample_key = "example_dummy_secret_value_12345"',
        ]
    )
    esc = check_escape_hatches("a.py", "python", py_src)
    assert len(esc) == 1 and esc[0].line == 1
    sec = check_secrets("a.py", py_src)
    assert len(sec) == 1 and sec[0].line == 3


def test_incremental_duplicates() -> None:
    block = "\n".join(f"    value_{i} = compute_step(data, {i})" for i in range(22))
    src = f"def alpha(data):\n{block}\n    return value_0\n\ndef beta(data):\n{block}\n    return value_0\n"
    added = set(range(25, 50))
    hits = check_incremental_duplicates({"dup.py": src}, {"dup.py": added}, GuardConfig())
    assert len(hits) == 1
    assert hits[0].rule == "duplicate-block"
    assert hits[0].severity == "warning"


def test_ratchet_allows_non_worsening_and_blocks_worsening(tmp_path: Path) -> None:
    repo = _init_temp_git_repo(tmp_path)
    legacy = repo / "mod.py"
    branches = "\n".join(f"    if x == {i}:\n        return {i}" for i in range(18))
    legacy.write_text(f"def legacy_fn(x):\n{branches}\n    return -1\n", encoding="utf-8")
    _git(repo, "add", "mod.py")
    _git(repo, "commit", "-m", "init legacy")

    # Edit legacy function without increasing CC (change return value only) -> PASS
    legacy.write_text(f"def legacy_fn(x):\n{branches}\n    return -2\n", encoding="utf-8")
    report_ok = run_check(repo, base_ref="HEAD")
    assert report_ok.passed, report_ok.violations

    # Add one more branch to already over-limit legacy function -> FAIL (ratchet)
    more = branches + "\n    if x == 99:\n        return 99"
    legacy.write_text(f"def legacy_fn(x):\n{more}\n    return -2\n", encoding="utf-8")
    report_fail = run_check(repo, base_ref="HEAD")
    assert not report_fail.passed
    assert any(v.rule == "cyclomatic-complexity-ratchet" for v in report_fail.errors)


def test_cycle_ratchet_and_layer_boundary(tmp_path: Path) -> None:
    repo = _init_temp_git_repo(tmp_path)
    (repo / "pkg").mkdir()
    (repo / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "pkg" / "a.py").write_text("from pkg import b\n", encoding="utf-8")
    (repo / "pkg" / "b.py").write_text("VALUE = 1\n", encoding="utf-8")
    (repo / ".code-guard.yml").write_text(
        "\n".join(
            [
                "ratchet: true",
                "deny_imports:",
                "  - name: b-no-a",
                '    from: "pkg/b.py"',
                '    to: "pkg/a.py"',
                '    reason: "底层模块禁止反调上层"',
            ]
        ),
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init pkg")

    # Introduce both a cycle and a layer violation
    (repo / "pkg" / "b.py").write_text("from pkg import a\nVALUE = 2\n", encoding="utf-8")
    report = run_check(repo, base_ref="HEAD")
    rules = {v.rule for v in report.errors}
    assert "circular-import" in rules
    assert "layer-boundary:b-no-a" in rules


def test_audit_and_cli_json(tmp_path: Path) -> None:
    (tmp_path / "svc.py").write_text("def ok(x):\n    return x + 1\n", encoding="utf-8")
    analyses, cycles, config = run_audit(tmp_path, ".")
    assert len(analyses) == 1
    assert not cycles
    assert config.thresholds == Thresholds()

    proc = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / "code_guard.py"), "audit", ".", "--repo", str(tmp_path), "--format", "json"],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(proc.stdout)
    assert data["file_count"] == 1
    assert data["function_count"] == 1


def test_stdlib_import_in_package_does_not_create_false_cycle(tmp_path: Path) -> None:
    repo = _init_temp_git_repo(tmp_path)
    (repo / "sub").mkdir()
    (repo / "sub" / "__init__.py").write_text("from .io_mod import run\n", encoding="utf-8")
    (repo / "sub" / "io_mod.py").write_text("import os\n\ndef run():\n    return os.getcwd()\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init sub")

    (repo / "sub" / "io_mod.py").write_text("import os\nimport json\n\ndef run():\n    return json.dumps(os.getcwd())\n", encoding="utf-8")
    report = run_check(repo, base_ref="HEAD")
    assert report.passed, report.violations


def test_shrinking_legacy_cycle_passes_ratchet(tmp_path: Path) -> None:
    repo = _init_temp_git_repo(tmp_path)
    (repo / "pkg").mkdir()
    (repo / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "pkg" / "a.py").write_text("from pkg import b\n", encoding="utf-8")
    (repo / "pkg" / "b.py").write_text("from pkg import c\n", encoding="utf-8")
    (repo / "pkg" / "c.py").write_text("from pkg import a\nfrom pkg import b\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init 3-node cycle")

    # Remove `a` from the cycle so only b <-> c remains (strictly smaller!) -> PASS
    (repo / "pkg" / "c.py").write_text("from pkg import b\n", encoding="utf-8")
    report = run_check(repo, base_ref="HEAD")
    assert report.passed, report.violations


def test_ts_regex_literals_and_nested_templates_precision() -> None:
    src = """
function firstUsefulLine(value: unknown): string {
  if (typeof value !== 'string') return '';
  const line = value.replace(/^Error:\\s*/i, '').split('\\n')[0].trim();
  if (!line || /^\\{/.test(line) || /^https?:\\/\\//i.test(line)) return '';
  return line.slice(0, 160);
}

export function classifyPath(path: string): string | null {
  if (/^(?:drafting|modeling)\\/s5(?:-|\\/)/.test(path)) return 'S5';
  if (/^publications\\/[^/]+\\/(?:draft-)?prd\\.md$/.test(path)) return 'PRD';
  return null;
}

export function renderMsg(count: number, extra: number): string {
  const hint = `// @ts-ignore inside template should not trigger`;
  return `${count} items${extra ? ` (extra ${extra} ${hint})` : ''}`;
}
"""
    fa = analyze_brace_language("frontend/src/progress.ts", src, "typescript", GuardConfig())
    by_name = {fn.qualname: fn for fn in fa.functions}
    assert set(by_name) == {"firstUsefulLine", "classifyPath", "renderMsg"}
    assert by_name["firstUsefulLine"].end_line - by_name["firstUsefulLine"].start_line == 5
    assert by_name["firstUsefulLine"].cyclomatic == 5
    assert by_name["classifyPath"].cyclomatic == 3
    assert by_name["renderMsg"].cyclomatic == 2
    assert not check_escape_hatches("frontend/src/progress.ts", "typescript", src)


def test_ts_inline_return_types_multiline_params_and_tsx_jsx() -> None:
    src = """
export type Mapper = (x: number) => { ok: boolean };
export interface Props {
  title: string;
  onClose: () => void;
}

export function parseBox(content: string): { title: string; count: number } {
  if (!content) return { title: '', count: 0 };
  return { title: content.trim(), count: content.length };
}

export function activityFromEvents(
  events: string[],
  context?: { stageId?: string; retries?: number },
): { text: string; elapsed?: number } | null {
  if (!events.length) return null;
  return { text: events[0], elapsed: context?.retries };
}

export function StatusCard({
  title,
  onClose,
}: Props) {
  const helper = (flag: boolean): string => {
    if (flag) return 'yes';
    return 'no';
  };
  return (
    <>
      <p>Don't panic? Visit https://example.com/a/b</p>
      <button onClick={() => onClose()}>{title ? helper(true) : 'empty'}</button>
    </>
  );
}
"""
    fa = analyze_brace_language("frontend/src/StatusCard.tsx", src, "typescript", GuardConfig())
    by_name = {fn.qualname: fn for fn in fa.functions}
    assert set(by_name) == {"parseBox", "activityFromEvents", "StatusCard", "StatusCard.helper"}
    assert by_name["parseBox"].ncss == 4
    assert by_name["parseBox"].cyclomatic == 2
    assert by_name["activityFromEvents"].params == 2
    assert by_name["activityFromEvents"].ncss == 7
    assert by_name["activityFromEvents"].cyclomatic == 2
    assert by_name["StatusCard"].params == 1
    # Helper's `if` is not double-counted into StatusCard (only JSX ternary +1 -> CC=2)
    assert by_name["StatusCard"].cyclomatic == 2
    assert by_name["StatusCard.helper"].cyclomatic == 2


def test_ts_braceless_if_and_precise_rule_checks() -> None:
    src = """
/*
 * eslint-disable
 */
export function buildObj(x: string): Record<string, any> {
  if (!x) return {};
  return { a: 1, b: 2 };
}

export function ruleEdgeCases(items: any[], ok: boolean): Promise<any> {
  const any = 'value';
  const picked = ok ? 'a' : any;
  const fake = ".catch(() => {})";
  Promise.resolve(picked).catch(async () => {});
  Promise.resolve(fake).catch(() => { /* intentionally ignored */ });
  return Promise.resolve(items);
}
"""
    fa = analyze_brace_language("frontend/src/rules.ts", src, "typescript", GuardConfig())
    by_name = {fn.qualname: fn for fn in fa.functions}
    assert by_name["buildObj"].max_nesting == 1
    any_lines = [v.line for v in fa.violations if v.rule == "ts-explicit-any"]
    assert any_lines == [5, 10, 10]
    promise_lines = [v.line for v in fa.violations if v.rule == "ts-empty-promise-catch"]
    assert promise_lines == [14]
    esc = check_escape_hatches("frontend/src/rules.ts", "typescript", src)
    assert len(esc) == 1 and esc[0].line == 3


def test_java_annotations_generics_constructors_overloads_and_text_blocks(tmp_path: Path) -> None:
    src = '''
package com.demo.order;

import java.text.SimpleDateFormat;
import java.time.format.DateTimeFormatter;
import java.util.List;
import java.util.Map;

public class OrderController {
    private final String name;

    public OrderController(String name) {
        this.name = name;
    }

    @GetMapping(value = "/orders/{id}", produces = "application/json")
    public Map<String, List<? extends OrderDto>> getOrder(
            @RequestParam(value = "id", required = false) String id,
            Map<String, List<Integer>> buckets
    ) throws Exception {
        var fmt = new SimpleDateFormat("yyyy-MM-dd"); // avoid YYYY in comments
        var bad = DateTimeFormatter.ofPattern("YYYY-MM-dd");
        String doc = """
            not code } // @SuppressWarnings("all")
            System.out.println("fake");
            Executors.newFixedThreadPool(2);
            """;
        if (id == null) return Map.of();
        return Map.of();
    }

    void packagePrivateSave(String id) {
        if (id != null) {
            return;
        }
    }

    public void save(String a) {
        if (a != null) return;
    }

    @SuppressWarnings({"all"})
    public void save(String a, int count) {
        // @SuppressWarnings("all") in comment should not trigger
        if (a != null && count > 0) return;
    }

    enum Status {
        OK("ok") {
            @Override
            public int code() {
                return 200;
            }
        };
        public abstract int code();
    }
}
'''
    fa = analyze_brace_language("src/main/java/com/demo/order/OrderController.java", src, "java", GuardConfig())
    by_name = {fn.qualname: fn for fn in fa.functions}
    assert "OrderController.OrderController" in by_name
    assert "OrderController.getOrder" in by_name
    assert "OrderController.packagePrivateSave" in by_name
    assert "OrderController.save(1)" in by_name
    assert "OrderController.save(2)" in by_name
    assert "OrderController.Status.OK.code" in by_name
    assert "OrderController.Status.OK" not in by_name

    get_order = by_name["OrderController.getOrder"]
    assert get_order.params == 2
    assert get_order.cyclomatic == 2  # Only `if (id == null)`, NOT wildcard `?`!
    assert get_order.max_nesting == 1

    rules = [(v.rule, v.line) for v in fa.violations]
    assert rules == [("java-uppercase-year", 22)]

    esc = check_escape_hatches("src/main/java/com/demo/order/OrderController.java", "java", src)
    assert len(esc) == 1 and esc[0].line == 42

    # Verify static import resolution for Java layer boundary
    repo = _init_temp_git_repo(tmp_path)
    (repo / "src/domain").mkdir(parents=True)
    (repo / "src/web").mkdir(parents=True)
    (repo / "src/web/WebUtil.java").write_text(
        "package web;\npublic class WebUtil { public static void ping() {} }\n", encoding="utf-8"
    )
    (repo / "src/domain/Core.java").write_text(
        "package domain;\npublic class Core {}\n", encoding="utf-8"
    )
    (repo / ".code-guard.yml").write_text(
        'ratchet: true\ndeny_imports:\n  - name: domain-no-web\n    from: "src/domain/**"\n    to: "src/web/**"\n    reason: "领域层禁止依赖 Web 层"\n',
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init java layers")

    (repo / "src/domain/Core.java").write_text(
        "package domain;\nimport static web.WebUtil.ping;\npublic class Core { void run() { ping(); } }\n",
        encoding="utf-8",
    )
    report = run_check(repo, base_ref="HEAD")
    assert any(v.rule == "layer-boundary:domain-no-web" for v in report.errors)
