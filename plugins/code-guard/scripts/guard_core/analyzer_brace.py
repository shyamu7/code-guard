"""Token-driven static analyzer for TypeScript (.ts/.tsx) and Java (.java)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .brace_lexer import Token, tokenize_brace
from .brace_parser import build_pair_map, function_ranges
from .brace_metrics import measure_parsed_functions
from .config import GuardConfig
from .models import FileAnalysis, ImportRecord, Violation


@dataclass(frozen=True)
class _RuleContext:
    code: list[Token]
    comments: list[Token]
    pairs: dict[int, int]
    rel_path: str
    allow_debug: bool

JAVA_IGNORE_VAR_RE = re.compile(r"\b(?:ignore|ignored|expected|impossible)\b", re.IGNORECASE)
TS_EXPORT_DECL_STOP = frozenset(
    {"function", "class", "const", "let", "var", "interface", "type", "enum", "default", "async"}
)
TS_ANY_GENERIC_PREV = frozenset({"<", ",", "|", "&"})
TS_ANY_GENERIC_NEXT = frozenset({">", ",", "|", "&", "["})


def analyze_brace_language(
    rel_path: str,
    source: str,
    language: str,
    config: GuardConfig,
    *,
    allow_debug: bool = False,
    observe=None,
) -> FileAnalysis:
    """Analyze a TypeScript, TSX, or Java source file with token-level precision."""
    is_tsx = Path(rel_path).suffix.lower() in (".tsx", ".jsx")
    tokens = tokenize_brace(source, language, is_tsx=is_tsx)
    code = [tok for tok in tokens if tok.kind != "COMMENT"]
    comments = [tok for tok in tokens if tok.kind == "COMMENT"]
    pairs = build_pair_map(code)

    analysis = FileAnalysis(
        path=rel_path,
        language=language,
        total_lines=len(source.splitlines()),
        ncss_lines=_count_code_lines(code),
    )
    if language == "java":
        analysis.package_name = _extract_java_package(code)
        analysis.imports = _extract_java_imports(code)
    else:
        analysis.imports = _extract_ts_imports(code)

    ranges = function_ranges(code, pairs, language)
    analysis.functions = measure_parsed_functions(code, pairs, ranges, language)
    if observe:
        observe(analysis, source, (code, ranges))
    ctx = _RuleContext(code=code, comments=comments, pairs=pairs, rel_path=rel_path, allow_debug=allow_debug)
    _collect_empty_catch(ctx, language, analysis.violations, "empty-catch" in config.rules)
    if language == "typescript":
        _collect_ts_violations(ctx, analysis.violations, "ts-empty-promise-catch" in config.rules)
    elif language == "java":
        _collect_java_violations(ctx, analysis.imports, config, analysis.violations)
    return analysis


def _count_code_lines(code: list[Token]) -> int:
    lines: set[int] = set()
    for tok in code:
        for line_no in range(tok.line, tok.end_line + 1):
            lines.add(line_no)
    return len(lines)


def _unquote(text: str) -> str:
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    return text


def _extract_ts_imports(code: list[Token]) -> list[ImportRecord]:
    imports: list[ImportRecord] = []
    seen: set[tuple[str, int]] = set()
    n = len(code)
    for idx, tok in enumerate(code):
        if tok.kind != "IDENT":
            continue
        hit: tuple[str, int] | None = None
        if tok.text == "import":
            hit = _match_ts_import_at(code, idx, n)
        elif tok.text == "export":
            hit = _match_ts_export_from_at(code, idx, n)
        elif tok.text == "require":
            hit = _match_ts_require_at(code, idx, n)
        if hit is not None and hit not in seen:
            seen.add(hit)
            imports.append(ImportRecord(target=hit[0], line=hit[1]))
    return imports


def _match_ts_import_at(code: list[Token], idx: int, n: int) -> tuple[str, int] | None:
    if idx + 1 >= n:
        return None
    nxt = code[idx + 1]
    if nxt.kind == "STRING":
        return (_unquote(nxt.text), code[idx].line)
    if nxt.kind == "OP" and nxt.text == "(" and idx + 2 < n and code[idx + 2].kind == "STRING":
        return (_unquote(code[idx + 2].text), code[idx].line)
    return _scan_ts_from_target(code, idx + 1, n, code[idx].line)


def _match_ts_export_from_at(code: list[Token], idx: int, n: int) -> tuple[str, int] | None:
    if idx + 1 >= n:
        return None
    nxt = code[idx + 1]
    if nxt.kind == "IDENT" and nxt.text in TS_EXPORT_DECL_STOP:
        is_type_reexport = nxt.text == "type" and idx + 2 < n and code[idx + 2].text in ("{", "*")
        if not is_type_reexport:
            return None
    return _scan_ts_from_target(code, idx + 1, n, code[idx].line)


def _scan_ts_from_target(code: list[Token], start: int, n: int, line: int) -> tuple[str, int] | None:
    for cur in range(start, n):
        if _is_op(code, cur, ";"):
            return None
        if _is_ident(code, cur, "from"):
            if cur + 1 < n and code[cur + 1].kind == "STRING":
                return (_unquote(code[cur + 1].text), line)
            return None
    return None


def _match_ts_require_at(code: list[Token], idx: int, n: int) -> tuple[str, int] | None:
    if idx > 0 and code[idx - 1].kind == "OP" and code[idx - 1].text == ".":
        return None
    if idx + 3 < n and _is_op(code, idx + 1, "(") and code[idx + 2].kind == "STRING" and _is_op(code, idx + 3, ")"):
        return (_unquote(code[idx + 2].text), code[idx].line)
    return None


def _extract_java_package(code: list[Token]) -> str:
    n = len(code)
    for idx, tok in enumerate(code):
        if tok.kind == "IDENT" and tok.text == "package":
            parts: list[str] = []
            cur = idx + 1
            while cur < n and not _is_op(code, cur, ";"):
                if code[cur].kind == "IDENT" or _is_op(code, cur, "."):
                    parts.append(code[cur].text)
                cur += 1
            return "".join(parts)
    return ""


def _extract_java_imports(code: list[Token]) -> list[ImportRecord]:
    imports: list[ImportRecord] = []
    for idx, tok in enumerate(code):
        if tok.kind != "IDENT" or tok.text != "import":
            continue
        target = _read_java_import_target(code, idx + 1)
        if target:
            imports.append(ImportRecord(target=target, line=tok.line, is_wildcard=target.endswith(".*")))
    return imports


def _read_java_import_target(code: list[Token], start: int) -> str:
    cur = start + 1 if _is_ident(code, start, "static") else start
    parts: list[str] = []
    while cur < len(code) and not _is_op(code, cur, ";"):
        tok = code[cur]
        if tok.kind == "IDENT" or (tok.kind == "OP" and tok.text in (".", "*")):
            parts.append(tok.text)
        cur += 1
    return "".join(parts)


def _collect_empty_catch(
    ctx: _RuleContext,
    language: str,
    out: list[Violation],
    strict: bool,
) -> None:
    comments = [] if strict else ctx.comments
    for idx, tok in enumerate(ctx.code):
        if tok.kind != "IDENT" or tok.text != "catch":
            continue
        if idx > 0 and _is_op(ctx.code, idx - 1, "."):
            continue
        if _is_uncommented_empty_catch(ctx.code, comments, ctx.pairs, idx, "" if strict else language):
            out.append(
                Violation(
                    rule="empty-catch",
                    severity="error",
                    file=ctx.rel_path,
                    line=tok.line,
                    message="禁止空的 catch 块静默吞掉异常",
                    suggestion="记录或传播异常。显式配置 empty-catch 时，仅写注释或使用忽略变量名不会豁免。",
                )
            )


def _is_uncommented_empty_catch(
    code: list[Token], comments: list[Token], pairs: dict[int, int], idx: int, language: str
) -> bool:
    cur = idx + 1
    param_text = ""
    if cur < len(code) and _is_op(code, cur, "(") and cur in pairs:
        close_p = pairs[cur]
        param_text = " ".join(code[i].text for i in range(cur + 1, close_p))
        cur = close_p + 1
    if cur >= len(code) or not _is_op(code, cur, "{") or cur not in pairs:
        return False
    close_b = pairs[cur]
    if close_b > cur + 1:
        return False
    if _has_comment_between(comments, code[cur].end, code[close_b].start):
        return False
    return not (language == "java" and JAVA_IGNORE_VAR_RE.fullmatch(param_text.split()[-1] if param_text else ""))


def _has_comment_between(comments: list[Token], start_offset: int, end_offset: int) -> bool:
    return any(c.start >= start_offset and c.end <= end_offset for c in comments)


def _collect_ts_violations(ctx: _RuleContext, out: list[Violation], strict: bool) -> None:
    code = ctx.code
    n = len(code)
    for idx, tok in enumerate(code):
        if tok.kind != "IDENT":
            continue
        if tok.text == "any" and _is_ts_explicit_any(code, idx, n):
            out.append(
                Violation(
                    rule="ts-explicit-any",
                    severity="error",
                    file=ctx.rel_path,
                    line=tok.line,
                    message="禁止新增显式 `any` 类型（会关闭类型保护，降低重构安全性）",
                    suggestion="替换为具体类型、泛型或 `unknown`（配合类型守卫收窄）。",
                )
            )
        elif tok.text == "var" and _is_ts_var_decl(code, idx, n):
            out.append(
                Violation(
                    rule="ts-no-var",
                    severity="error",
                    file=ctx.rel_path,
                    line=tok.line,
                    message="禁止使用 `var` 声明变量（存在变量提升和作用域泄漏风险）",
                    suggestion="统一使用 `const` 或 `let`。",
                )
            )
        elif tok.text == "catch" and _is_empty_promise_catch(code, [] if strict else ctx.comments, ctx.pairs, idx, n):
            out.append(
                Violation(
                    rule="ts-empty-promise-catch",
                    severity="error",
                    file=ctx.rel_path,
                    line=tok.line,
                    message="禁止用空 `.catch(() => {})` 静默吞掉异步异常",
                    suggestion="记录或上报异常；若确需忽略，请在块内写明注释原因。",
                )
            )
        elif not ctx.allow_debug and _is_ts_debug(code, idx, n):
            out.append(
                Violation(
                    rule="debug-residue",
                    severity="error",
                    file=ctx.rel_path,
                    line=tok.line,
                    message="检测到残留调试代码（`console.log` 或 `debugger`）",
                    suggestion="提交前清理调试日志或改用项目统一 logger。",
                )
            )


def _is_ts_explicit_any(code: list[Token], idx: int, n: int) -> bool:
    if idx > 0 and _is_op(code, idx - 1, "."):
        return False
    if idx >= 3 and _is_op(code, idx - 1, "=") and _is_ident(code, idx - 3, "type"):
        return True
    if idx > 0 and _is_ident(code, idx - 1, "as"):
        return not _module_alias(code, idx)
    if idx + 2 < n and _is_op(code, idx + 1, "[") and _is_op(code, idx + 2, "]"):
        return True
    if idx > 0 and _is_op(code, idx - 1, ":"):
        return not (_is_ternary_colon(code, idx - 1) or _object_value(code, idx))
    return _is_generic_any_arg(code, idx, n)


def _module_alias(code, idx):
    for pos in range(idx - 2, -1, -1):
        if code[pos].text in {";", "=", "(", "}", "default", "return"}:
            return False
        if code[pos].text in {"import", "export"}:
            return code[pos + 1].text in {"{", "*", "type"}
    return False


def _object_value(code, idx):
    # An identifier used as a value in an object literal is not a type annotation.
    for pos in range(idx - 2, 0, -1):
        if code[pos].text in {";", "}", "("}:
            return False
        if code[pos].text == "{":
            if pos >= 3 and code[pos - 3].text == "type":
                return False
            return code[pos - 1].text in {"=", "return", "(", "["}
    return False


def _is_generic_any_arg(code: list[Token], idx: int, n: int) -> bool:
    if idx == 0 or idx + 1 >= n:
        return False
    prev, nxt = code[idx - 1], code[idx + 1]
    if prev.kind != "OP" or prev.text not in TS_ANY_GENERIC_PREV:
        return False
    if nxt.kind != "OP" or nxt.text not in (TS_ANY_GENERIC_NEXT | {">>", ">>>"}):
        return False
    return _is_inside_angle_type(code, idx)


def _is_ternary_colon(code: list[Token], colon_idx: int) -> bool:
    depth = 0
    for probe in range(colon_idx - 1, max(-1, colon_idx - 25), -1):
        tok = code[probe]
        if tok.kind == "OP" and tok.text in (")", "]", "}"):
            depth += 1
        elif tok.kind == "OP" and tok.text in ("(", "[", "{"):
            if depth == 0:
                return False
            depth -= 1
        elif depth == 0 and tok.kind == "OP" and tok.text == "?":
            return probe + 1 != colon_idx
        elif depth == 0 and tok.kind == "OP" and tok.text in (";", ","):
            return False
    return False


def _is_inside_angle_type(code: list[Token], idx: int) -> bool:
    depth = 0
    close_deltas = {">": 1, ">>": 2, ">>>": 3}
    for probe in range(idx - 1, max(-1, idx - 30), -1):
        tok = code[probe]
        if tok.kind != "OP":
            continue
        if tok.text in close_deltas:
            depth += close_deltas[tok.text]
        elif tok.text == "<":
            if depth == 0:
                return True
            depth -= 1
        elif tok.text in (";", "{", "}"):
            return False
    return False


def _is_ts_var_decl(code: list[Token], idx: int, n: int) -> bool:
    if idx > 0 and _is_op(code, idx - 1, "."):
        return False
    if idx + 1 >= n:
        return False
    nxt = code[idx + 1]
    return nxt.kind == "IDENT" or (nxt.kind == "OP" and nxt.text in ("{", "["))


def _is_empty_promise_catch(
    code: list[Token], comments: list[Token], pairs: dict[int, int], idx: int, n: int
) -> bool:
    if idx == 0 or not _is_op(code, idx - 1, "."):
        return False
    open_p = idx + 1
    if open_p >= n or not _is_op(code, open_p, "(") or open_p not in pairs:
        return False
    close_p = pairs[open_p]
    body_open = _find_promise_callback_body(code, pairs, open_p + 1, close_p)
    if body_open is None or body_open not in pairs:
        return False
    body_close = pairs[body_open]
    if body_close != body_open + 1:
        return False
    return not _has_comment_between(comments, code[body_open].end, code[body_close].start)


def _find_promise_callback_body(
    code: list[Token], pairs: dict[int, int], start: int, end: int
) -> int | None:
    cur = start + 1 if start < end and _is_ident(code, start, "async") else start
    if cur >= end:
        return None
    if _is_ident(code, cur, "function"):
        return _find_func_expr_body(code, pairs, cur + 1, end)
    after_params = _skip_arrow_params(code, pairs, cur, end)
    if after_params is None or after_params + 1 >= end:
        return None
    if _is_op(code, after_params, "=>") and _is_op(code, after_params + 1, "{"):
        return after_params + 1
    return None


def _find_func_expr_body(
    code: list[Token], pairs: dict[int, int], start: int, end: int
) -> int | None:
    cur = start + 1 if start < end and code[start].kind == "IDENT" else start
    if cur >= end or not _is_op(code, cur, "(") or cur not in pairs:
        return None
    body_open = pairs[cur] + 1
    return body_open if body_open < end and _is_op(code, body_open, "{") else None


def _skip_arrow_params(
    code: list[Token], pairs: dict[int, int], cur: int, end: int
) -> int | None:
    if _is_op(code, cur, "(") and cur in pairs:
        return pairs[cur] + 1
    if code[cur].kind == "IDENT":
        return cur + 1
    return None


def _is_ts_debug(code: list[Token], idx: int, n: int) -> bool:
    tok = code[idx]
    if tok.text == "debugger":
        return idx == 0 or not _is_op(code, idx - 1, ".")
    if tok.text == "console":
        return (
            idx + 3 < n
            and _is_op(code, idx + 1, ".")
            and _is_ident(code, idx + 2, "log")
            and _is_op(code, idx + 3, "(")
        )
    return False


def _collect_java_violations(
    ctx: _RuleContext,
    imports: list[ImportRecord],
    config: GuardConfig,
    out: list[Violation],
) -> None:
    for imp in imports:
        if any(imp.target.startswith(bad) for bad in config.java_illegal_imports):
            out.append(
                Violation(
                    rule="java-illegal-import",
                    severity="error",
                    file=ctx.rel_path,
                    line=imp.line,
                    message=f"禁止引入黑名单高危或老旧依赖 `{imp.target}`",
                    suggestion="替换为团队推荐的安全组件（如 Jackson / commons-lang3 / java.util.Base64）。",
                )
            )
    for idx, tok in enumerate(ctx.code):
        if tok.kind == "IDENT":
            _check_java_token(ctx, idx, out)


def _check_java_token(ctx: _RuleContext, idx: int, out: list[Violation]) -> None:
    code = ctx.code
    n = len(code)
    tok = code[idx]
    if tok.text == "Executors" and _is_java_unbounded_executor(code, idx, n):
        out.append(
            Violation(
                rule="java-unbounded-executor",
                severity="error",
                file=ctx.rel_path,
                line=tok.line,
                message="禁止使用 `Executors.new*` 创建线程池（默认无界队列或无界线程数易触发 OOM）",
                suggestion="使用 `ThreadPoolExecutor` 显式指定核心/最大线程数、有界队列和拒绝策略。",
            )
        )
    elif _is_java_uppercase_year(code, ctx.pairs, idx, n):
        out.append(
            Violation(
                rule="java-uppercase-year",
                severity="error",
                file=ctx.rel_path,
                line=tok.line,
                message="日期格式化中禁止使用大写 `YYYY`（周历年会导致跨年日期错位）",
                suggestion="将年份格式改为小写 `yyyy`。",
            )
        )
    elif not ctx.allow_debug and _is_java_debug(code, idx, n):
        out.append(
            Violation(
                rule="debug-residue",
                severity="error",
                file=ctx.rel_path,
                line=tok.line,
                message="禁止使用 `System.out` / `System.err` / `printStackTrace` 打日志",
                suggestion="改用 SLF4J 等标准日志框架输出。",
            )
        )


def _is_java_unbounded_executor(code: list[Token], idx: int, n: int) -> bool:
    return (
        idx + 3 < n
        and _is_op(code, idx + 1, ".")
        and code[idx + 2].kind == "IDENT"
        and code[idx + 2].text.startswith("new")
        and _is_op(code, idx + 3, "(")
    )


def _is_java_uppercase_year(code: list[Token], pairs: dict[int, int], idx: int, n: int) -> bool:
    tok = code[idx]
    open_p: int | None = None
    if tok.text == "SimpleDateFormat" and idx + 1 < n and _is_op(code, idx + 1, "("):
        open_p = idx + 1
    elif (
        tok.text == "DateTimeFormatter"
        and idx + 3 < n
        and _is_op(code, idx + 1, ".")
        and _is_ident(code, idx + 2, "ofPattern")
        and _is_op(code, idx + 3, "(")
    ):
        open_p = idx + 3
    if open_p is None or open_p not in pairs:
        return False
    close_p = pairs[open_p]
    return any(
        code[i].kind == "STRING" and "YYYY" in re.sub(r"'[^']*'", "", code[i].text) for i in range(open_p + 1, close_p)
    )


def _is_java_debug(code: list[Token], idx: int, n: int) -> bool:
    tok = code[idx]
    if tok.text == "System" and idx + 2 < n and _is_op(code, idx + 1, "."):
        return code[idx + 2].kind == "IDENT" and code[idx + 2].text in ("out", "err")
    if tok.text == "printStackTrace" and idx > 0 and _is_op(code, idx - 1, "."):
        return idx + 1 < n and _is_op(code, idx + 1, "(")
    return False


def _is_ident(code: list[Token], idx: int, text: str) -> bool:
    return idx < len(code) and code[idx].kind == "IDENT" and code[idx].text == text


def _is_op(code: list[Token], idx: int, text: str) -> bool:
    return idx < len(code) and code[idx].kind == "OP" and code[idx].text == text
