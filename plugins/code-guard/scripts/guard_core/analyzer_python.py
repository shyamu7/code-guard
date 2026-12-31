"""AST-based static analyzer for Python source files."""

from __future__ import annotations

import ast
from pathlib import Path

from .common_checks import _extract_python_comments
from .config import GuardConfig
from .models import FileAnalysis, FunctionMetric, ImportRecord, Violation

MUTABLE_DEFAULT_CALLS = frozenset({"list", "dict", "set"})
DEBUG_ATTR_CALLS = frozenset({"set_trace"})
DEBUG_ATTR_OWNERS = frozenset({"pdb", "ipdb", "pudb"})


def analyze_python(
    rel_path: str,
    source: str,
    config: GuardConfig,
    *,
    allow_debug: bool = False,
    observe=None,
) -> FileAnalysis:
    """Analyze a Python file for metrics, imports, and Python-specific rules."""
    lines = source.splitlines()
    ncss_total = _count_ncss(lines, 1, len(lines))
    analysis = FileAnalysis(
        path=rel_path,
        language="python",
        total_lines=len(lines),
        ncss_lines=ncss_total,
    )
    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError as exc:
        analysis.parse_error = f"Python 语法解析失败（第 {exc.lineno or 1} 行）：{exc.msg}"
        return analysis

    analysis.imports = _extract_imports(tree)
    _collect_functions(tree, lines, [], analysis.functions)
    if observe:
        observe(analysis, source, tree)
    _collect_python_violations(
        tree=tree,
        comments={} if "empty-catch" in config.rules else _extract_python_comments(source),
        rel_path=rel_path,
        allow_debug=allow_debug,
        out=analysis.violations,
    )
    return analysis


def _count_ncss(lines: list[str], start_line: int, end_line: int) -> int:
    """Count non-blank, non-comment source lines within [start_line, end_line]."""
    count = 0
    for idx in range(max(1, start_line) - 1, min(len(lines), end_line)):
        stripped = lines[idx].strip()
        if not stripped or stripped.startswith("#"):
            continue
        count += 1
    return count


def _extract_imports(tree: ast.AST) -> list[ImportRecord]:
    imports: list[ImportRecord] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(
                ImportRecord(target=alias.name, line=node.lineno) for alias in node.names
            )
        elif isinstance(node, ast.ImportFrom):
            imports.extend(_extract_import_from(node))
    return imports


def _extract_import_from(node: ast.ImportFrom) -> list[ImportRecord]:
    prefix = "." * node.level
    module = node.module or ""
    if any(alias.name == "*" for alias in node.names):
        return [ImportRecord(target=f"{prefix}{module}", line=node.lineno, is_wildcard=True)]
    records: list[ImportRecord] = []
    for alias in node.names:
        target = f"{prefix}{module}.{alias.name}" if module else f"{prefix}{alias.name}"
        records.append(ImportRecord(target=target, line=node.lineno))
    return records


def _collect_functions(
    node: ast.AST,
    lines: list[str],
    scope: list[str],
    out: list[FunctionMetric],
) -> None:
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.ClassDef):
            _collect_functions(child, lines, [*scope, child.name], out)
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            qualname = ".".join([*scope, child.name])
            out.append(_measure_function(child, qualname, lines))
            _collect_functions(child, lines, [*scope, child.name], out)


def _measure_function(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    qualname: str,
    lines: list[str],
) -> FunctionMetric:
    end_line = func.end_lineno or func.lineno
    ncss = _count_ncss(lines, func.lineno, end_line)
    params = _count_params(func.args)
    walker = _FunctionMetricWalker()
    walker.measure_body(func.body, nesting=0)
    return FunctionMetric(
        name=func.name,
        qualname=qualname,
        start_line=func.lineno,
        end_line=end_line,
        ncss=ncss,
        cyclomatic=walker.cyclomatic,
        cognitive=walker.cognitive,
        max_nesting=walker.max_nesting,
        params=params,
        max_bool_ops=walker.max_bool_ops,
    )


def _count_params(args: ast.arguments) -> int:
    all_args = [*args.posonlyargs, *args.args, *args.kwonlyargs]
    filtered = [
        arg for idx, arg in enumerate(all_args) if not (idx == 0 and arg.arg in ("self", "cls"))
    ]
    total = len(filtered)
    if args.vararg is not None:
        total += 1
    if args.kwarg is not None:
        total += 1
    return total


class _FunctionMetricWalker:
    """Computes CC, Sonar-like Cognitive Complexity, nesting, and boolean ops."""

    def __init__(self) -> None:
        self.cyclomatic = 1
        self.cognitive = 0
        self.max_nesting = 0
        self.max_bool_ops = 0

    def measure_body(self, stmts: list[ast.stmt], nesting: int) -> None:
        for stmt in stmts:
            self._visit_stmt(stmt, nesting)

    def _visit_stmt(self, stmt: ast.stmt, nesting: int) -> None:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        if isinstance(stmt, ast.If):
            self._visit_if(stmt, nesting, is_elif=False)
            return
        if isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
            self._visit_loop(stmt, nesting)
            return
        if isinstance(stmt, ast.Try):
            self._visit_try(stmt, nesting)
            return
        if isinstance(stmt, (ast.With, ast.AsyncWith)):
            self._visit_with(stmt, nesting)
            return
        if hasattr(ast, "Match") and isinstance(stmt, ast.Match):
            self._visit_match(stmt, nesting)
            return
        if isinstance(stmt, (ast.Break, ast.Continue)):
            self.cognitive += 1
            return
        self._scan_expressions(stmt, nesting)

    def _visit_if(self, node: ast.If, nesting: int, *, is_elif: bool) -> None:
        self.cyclomatic += 1
        self.cognitive += 1 if is_elif else (1 + nesting)
        next_depth = nesting + 1
        self.max_nesting = max(self.max_nesting, next_depth)
        self._measure_condition(node.test)
        self._scan_expressions(node.test, nesting)
        self.measure_body(node.body, next_depth)
        self._visit_if_orelse(node.orelse, nesting, next_depth)

    def _visit_if_orelse(
        self, orelse: list[ast.stmt], nesting: int, next_depth: int
    ) -> None:
        if not orelse:
            return
        if len(orelse) == 1 and isinstance(orelse[0], ast.If):
            self._visit_if(orelse[0], nesting, is_elif=True)
            return
        self.cognitive += 1
        self.measure_body(orelse, next_depth)

    def _visit_loop(
        self, node: ast.For | ast.AsyncFor | ast.While, nesting: int
    ) -> None:
        self.cyclomatic += 1
        self.cognitive += 1 + nesting
        next_depth = nesting + 1
        self.max_nesting = max(self.max_nesting, next_depth)
        if isinstance(node, ast.While):
            self._measure_condition(node.test)
            self._scan_expressions(node.test, nesting)
        else:
            self._scan_expressions(node.iter, nesting)
        self.measure_body(node.body, next_depth)
        if node.orelse:
            self.cognitive += 1
            self.measure_body(node.orelse, next_depth)

    def _visit_try(self, node: ast.Try, nesting: int) -> None:
        next_depth = nesting + 1
        self.max_nesting = max(self.max_nesting, next_depth)
        self.measure_body(node.body, next_depth)
        for handler in node.handlers:
            self.cyclomatic += 1
            self.cognitive += 1 + nesting
            self.measure_body(handler.body, next_depth)
        if node.orelse:
            self.measure_body(node.orelse, next_depth)
        if node.finalbody:
            self.measure_body(node.finalbody, next_depth)

    def _visit_with(self, node: ast.With | ast.AsyncWith, nesting: int) -> None:
        next_depth = nesting + 1
        self.max_nesting = max(self.max_nesting, next_depth)
        for item in node.items:
            self._scan_expressions(item.context_expr, nesting)
        self.measure_body(node.body, next_depth)

    def _visit_match(self, node: ast.AST, nesting: int) -> None:
        self.cognitive += 1 + nesting
        next_depth = nesting + 1
        self.max_nesting = max(self.max_nesting, next_depth)
        for case in getattr(node, "cases", []):
            self.cyclomatic += 1
            guard = getattr(case, "guard", None)
            if guard is not None:
                self._measure_condition(guard)
            self.measure_body(case.body, next_depth)

    def _measure_condition(self, expr: ast.AST) -> None:
        op_count = _count_bool_operators(expr)
        self.max_bool_ops = max(self.max_bool_ops, op_count)

    def _scan_expressions(self, root: ast.AST, nesting: int) -> None:
        stack: list[ast.AST] = [root]
        while stack:
            current = stack.pop()
            if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            self._score_expr_node(current, nesting)
            stack.extend(ast.iter_child_nodes(current))

    def _score_expr_node(self, node: ast.AST, nesting: int) -> None:
        if isinstance(node, ast.IfExp):
            self.cyclomatic += 1
            self.cognitive += 1 + nesting
            self._measure_condition(node.test)
        elif isinstance(node, ast.BoolOp):
            self.cyclomatic += len(node.values) - 1
            self.cognitive += 1
        elif isinstance(node, ast.comprehension):
            self.cyclomatic += 1 + len(node.ifs)
            self.cognitive += 1 + nesting


def _count_bool_operators(expr: ast.AST) -> int:
    if isinstance(expr, ast.BoolOp):
        nested = sum(_count_bool_operators(val) for val in expr.values)
        return (len(expr.values) - 1) + nested
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Not):
        return _count_bool_operators(expr.operand)
    return 0


def _collect_python_violations(
    tree: ast.AST,
    comments: dict[int, str],
    rel_path: str,
    allow_debug: bool,
    out: list[Violation],
) -> None:
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            _check_except_handler(node, comments, rel_path, out)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _check_mutable_defaults(node, rel_path, out)
        elif isinstance(node, ast.ImportFrom):
            _check_star_import(node, rel_path, out)
        elif isinstance(node, ast.Call) and not allow_debug:
            _check_debug_call(node, rel_path, out)


def _check_except_handler(
    node: ast.ExceptHandler,
    comments: dict[int, str],
    rel_path: str,
    out: list[Violation],
) -> None:
    if node.type is None:
        out.append(
            Violation(
                rule="py-bare-except",
                severity="error",
                file=rel_path,
                line=node.lineno,
                message="禁止使用裸 except:（会误吞 KeyboardInterrupt / SystemExit 等系统异常）",
                suggestion="改为捕获明确异常类型，至少写 `except Exception as exc:`。",
            )
        )
    if _is_empty_except_body(node.body) and not any(
        comments.get(i, "").strip("# ") for i in range(node.lineno, (node.end_lineno or node.lineno) + 1)
    ):
        out.append(
            Violation(
                rule="empty-catch",
                severity="error",
                file=rel_path,
                line=node.lineno,
                message="禁止空的 except 块静默吞掉异常",
                suggestion="记录或传播异常。显式配置 empty-catch 时，仅写注释不会豁免。",
            )
        )


def _is_empty_except_body(body: list[ast.stmt]) -> bool:
    if len(body) != 1:
        return False
    only = body[0]
    if isinstance(only, ast.Pass):
        return True
    if isinstance(only, ast.Expr) and isinstance(only.value, ast.Constant):
        return only.value.value is Ellipsis or isinstance(only.value.value, str)
    return False


def _check_mutable_defaults(
    func: ast.FunctionDef | ast.AsyncFunctionDef,
    rel_path: str,
    out: list[Violation],
) -> None:
    defaults = [*func.args.defaults, *(d for d in func.args.kw_defaults if d is not None)]
    for default in defaults:
        if _is_mutable_expr(default):
            out.append(
                Violation(
                    rule="py-mutable-default",
                    severity="error",
                    file=rel_path,
                    line=default.lineno,
                    symbol=func.name,
                    message=f"函数 `{func.name}()` 使用了可变对象作为默认参数（多次调用会串数据）",
                    suggestion="把默认值改为 `None`，在函数体内用 `if param is None: param = []` 初始化。",
                )
            )


def _is_mutable_expr(node: ast.AST) -> bool:
    if isinstance(node, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)):
        return True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        return node.func.id in MUTABLE_DEFAULT_CALLS
    if isinstance(node, ast.Tuple):
        return any(_is_mutable_expr(item) for item in node.elts)
    return False


def _check_star_import(
    node: ast.ImportFrom, rel_path: str, out: list[Violation]
) -> None:
    if any(alias.name == "*" for alias in node.names):
        out.append(
            Violation(
                rule="py-star-import",
                severity="error",
                file=rel_path,
                line=node.lineno,
                message="禁止使用通配符导入 `from ... import *`（会污染命名空间并掩盖符号来源）",
                suggestion="改为显式列出需要导入的具体类或函数名。",
            )
        )


def _check_debug_call(
    node: ast.Call, rel_path: str, out: list[Violation]
) -> None:
    if isinstance(node.func, ast.Name) and node.func.id == "breakpoint":
        out.append(
            Violation(
                rule="debug-residue",
                severity="error",
                file=rel_path,
                line=node.lineno,
                message="检测到残留的调试断点 `breakpoint()`",
                suggestion="提交前删除调试断点代码。",
            )
        )
        return
    if (
        isinstance(node.func, ast.Attribute)
        and node.func.attr in DEBUG_ATTR_CALLS
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id in DEBUG_ATTR_OWNERS
    ):
        out.append(
            Violation(
                rule="debug-residue",
                severity="error",
                file=rel_path,
                line=node.lineno,
                message=f"检测到残留的调试调用 `{node.func.value.id}.{node.func.attr}()`",
                suggestion="提交前删除 pdb/ipdb 调试语句。",
            )
        )
