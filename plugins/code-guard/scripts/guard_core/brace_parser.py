"""Token-based function, method, and class extractor for TypeScript and Java."""

from __future__ import annotations

from dataclasses import dataclass

from .brace_lexer import Token
from .brace_metrics import ParsedFunction, measure_parsed_functions
from .models import FunctionMetric

CONTROL_KEYWORDS = frozenset(
    {"if", "else", "for", "while", "switch", "catch", "try", "do", "finally", "synchronized", "with"}
)
TS_NON_METHOD_KEYWORDS = CONTROL_KEYWORDS | frozenset(
    {"return", "throw", "case", "new", "typeof", "void", "delete", "await", "yield", "import", "export"}
)
JAVA_MODIFIERS = frozenset(
    {
        "public",
        "protected",
        "private",
        "static",
        "final",
        "synchronized",
        "native",
        "default",
        "abstract",
        "strictfp",
    }
)
TS_CLASS_MODIFIERS = frozenset(
    {"public", "private", "protected", "static", "readonly", "override", "abstract", "async", "declare", "get", "set"}
)
JAVA_TYPE_KEYWORDS = frozenset({"class", "interface", "enum", "record"})
JAVA_NON_METHOD_PREFIX = frozenset({"new", "return", "throw", "case", "else", "assert", "yield"})
TS_TYPE_PREFIX_WORDS = frozenset({"readonly", "keyof", "typeof", "infer", "unique", "asserts", "new"})
TS_TYPE_CONTINUATION_OPS = frozenset({"|", "&", "=>", "?", ":"})
TS_TYPE_CONTINUATION_WORDS = frozenset({"is", "extends"})
ANGLE_CLOSE_DELTAS = {">": 1, ">>": 2, ">>>": 3}


@dataclass
class _ParseState:
    """Shared read-only token state and accumulated extracted functions."""

    code: list[Token]
    pairs: dict[int, int]
    language: str
    out: list[ParsedFunction]
    seen_bodies: set[int]


def parse_brace_functions(tokens: list[Token], language: str) -> list[FunctionMetric]:
    """Extract functions/methods and compute accurate structural metrics from tokens."""
    code = [tok for tok in tokens if tok.kind != "COMMENT"]
    pairs = build_pair_map(code)
    return measure_parsed_functions(code, pairs, function_ranges(code, pairs, language), language)


def function_ranges(code, pairs, language):
    """Share the same body boundaries between metrics and direct call analysis."""
    state = _ParseState(code=code, pairs=pairs, language=language, out=[], seen_bodies=set())
    _walk_scope(state, 0, len(code), [], "module")
    return state.out


def build_pair_map(code: list[Token]) -> dict[int, int]:
    """Precompute matching delimiter indices for (), {}, []."""
    pairs: dict[int, int] = {}
    stacks: dict[str, list[int]] = {"(": [], "{": [], "[": []}
    close_to_open = {")": "(", "}": "{", "]": "["}
    for idx, tok in enumerate(code):
        if tok.kind != "OP":
            continue
        if tok.text in stacks:
            stacks[tok.text].append(idx)
        elif tok.text in close_to_open and stacks[close_to_open[tok.text]]:
            pairs[stacks[close_to_open[tok.text]].pop()] = idx
    return pairs


def _walk_scope(
    state: _ParseState, start: int, end: int, scope: list[str], scope_kind: str
) -> None:
    idx = start
    while idx < end:
        nxt = _step_scope_token(state, idx, end, scope, scope_kind)
        idx = nxt if nxt is not None else idx + 1


def _step_scope_token(
    state: _ParseState, idx: int, end: int, scope: list[str], scope_kind: str
) -> int | None:
    nxt = _try_parse_type_block(state, idx, end, scope)
    if nxt is not None:
        return nxt
    if state.language == "typescript" and _is_ts_type_alias(state.code, idx):
        return _skip_statement(state.code, state.pairs, idx, end)
    parsed = _try_parse_callable(state, idx, end, scope, scope_kind)
    if parsed is not None:
        return _record_and_descend(state, parsed[0], parsed[1], scope)
    if state.language == "java":
        return _try_java_nested_body(state, idx, end, scope, scope_kind)
    return None


def _record_and_descend(
    state: _ParseState, fn: ParsedFunction, next_idx: int, scope: list[str]
) -> int:
    if fn.body_open_idx not in state.seen_bodies:
        state.seen_bodies.add(fn.body_open_idx)
        state.out.append(fn)
        _walk_scope(state, fn.body_open_idx + 1, fn.body_close_idx, [*scope, fn.name], "function")
    return next_idx


def _try_parse_type_block(
    state: _ParseState, idx: int, end: int, scope: list[str]
) -> int | None:
    tok = state.code[idx]
    if tok.kind != "IDENT":
        return None
    if state.language == "typescript" and tok.text == "interface":
        return _skip_ts_interface(state.code, state.pairs, idx, end)
    if state.language == "typescript" and tok.text == "class":
        return _enter_type_body(state, idx, end, scope, "class")
    if state.language == "java" and tok.text in JAVA_TYPE_KEYWORDS:
        kind = "interface" if tok.text == "interface" else "class"
        return _enter_type_body(state, idx, end, scope, kind)
    return None


def _skip_ts_interface(code: list[Token], pairs: dict[int, int], idx: int, end: int) -> int:
    brace = _find_next_top_brace(code, pairs, idx + 1, end)
    return pairs[brace] + 1 if brace is not None and brace in pairs else idx + 1


def _enter_type_body(
    state: _ParseState, idx: int, end: int, scope: list[str], scope_kind: str
) -> int | None:
    if idx > 0 and _is_op(state.code, idx - 1, "."):
        return None
    name_idx = idx + 1
    type_name = state.code[name_idx].text if name_idx < end and state.code[name_idx].kind == "IDENT" else ""
    brace = _find_next_top_brace(state.code, state.pairs, name_idx, end)
    if brace is None or brace not in state.pairs:
        return None
    close_brace = state.pairs[brace]
    next_scope = [*scope, type_name] if type_name else list(scope)
    _walk_scope(state, brace + 1, close_brace, next_scope, scope_kind)
    return close_brace + 1


def _try_java_nested_body(
    state: _ParseState, idx: int, end: int, scope: list[str], scope_kind: str
) -> int | None:
    if _is_ident(state.code, idx, "new"):
        return _try_enter_java_anonymous_class(state, idx, end, scope)
    if scope_kind == "class":
        return _try_enter_enum_constant_body(state, idx, end, scope)
    return None


def _try_enter_java_anonymous_class(
    state: _ParseState, idx: int, end: int, scope: list[str]
) -> int | None:
    cur = _skip_qualified_ident(state.code, idx + 1, end)
    if cur == idx + 1:
        return None
    if cur < end and _is_op(state.code, cur, "<"):
        cur = _skip_angle_brackets(state.code, cur, end)
    if cur >= end or not _is_op(state.code, cur, "(") or cur not in state.pairs:
        return None
    after_args = state.pairs[cur] + 1
    if after_args < end and _is_op(state.code, after_args, "{") and after_args in state.pairs:
        close_brace = state.pairs[after_args]
        _walk_scope(state, after_args + 1, close_brace, scope, "class")
        return close_brace + 1
    return None


def _try_enter_enum_constant_body(
    state: _ParseState, idx: int, end: int, scope: list[str]
) -> int | None:
    if not _is_java_member_boundary(state.code, idx) or state.code[idx].kind != "IDENT":
        return None
    if state.code[idx].text in CONTROL_KEYWORDS or state.code[idx].text in JAVA_MODIFIERS:
        return None
    cur = idx + 1
    if cur < end and _is_op(state.code, cur, "(") and cur in state.pairs:
        cur = state.pairs[cur] + 1
    if cur < end and _is_op(state.code, cur, "{") and cur in state.pairs:
        close_brace = state.pairs[cur]
        _walk_scope(state, cur + 1, close_brace, [*scope, state.code[idx].text], "class")
        return close_brace + 1
    return None


def _is_ts_type_alias(code: list[Token], idx: int) -> bool:
    if not _is_ident(code, idx, "type") or idx + 2 >= len(code):
        return False
    if code[idx + 1].kind != "IDENT" or (idx > 0 and _is_ident(code, idx - 1, "import")):
        return False
    probe = idx + 2
    if probe < len(code) and _is_op(code, probe, "<"):
        probe = _skip_angle_brackets(code, probe, len(code))
    return probe < len(code) and _is_op(code, probe, "=")


def _skip_statement(code: list[Token], pairs: dict[int, int], idx: int, end: int) -> int:
    cur = idx
    while cur < end:
        tok = code[cur]
        if tok.kind == "OP" and tok.text == ";":
            return cur + 1
        if tok.kind == "OP" and tok.text in ("{", "(", "[") and cur in pairs:
            cur = pairs[cur] + 1
            continue
        cur += 1
    return end


def _try_parse_callable(
    state: _ParseState, idx: int, end: int, scope: list[str], scope_kind: str
) -> tuple[ParsedFunction, int] | None:
    if state.language == "java":
        if scope_kind in ("class", "interface"):
            return _try_parse_java_method(state, idx, end, scope)
        return None
    fn = _try_parse_ts_function_decl(state, idx, end, scope)
    if fn is not None:
        return fn
    fn = _try_parse_ts_var_callable(state, idx, end, scope)
    if fn is not None:
        return fn
    if scope_kind == "class":
        return _try_parse_ts_class_method(state, idx, end, scope)
    return _try_parse_ts_object_method(state, idx, end, scope)


def _try_parse_ts_function_decl(
    state: _ParseState, idx: int, end: int, scope: list[str]
) -> tuple[ParsedFunction, int] | None:
    if not _is_ident(state.code, idx, "function"):
        return None
    cur = idx + 2 if idx + 1 < end and _is_op(state.code, idx + 1, "*") else idx + 1
    if cur >= end or state.code[cur].kind != "IDENT":
        return None
    header_start = _rewind_ts_prefix(state.code, idx)
    return _finish_ts_sig(state, header_start, cur + 1, end, state.code[cur].text, scope)


def _rewind_ts_prefix(code: list[Token], idx: int) -> int:
    cur = idx
    while cur > 0 and code[cur - 1].kind == "IDENT" and code[cur - 1].text in ("async", "default", "export"):
        cur -= 1
    return cur


def _try_parse_ts_var_callable(
    state: _ParseState, idx: int, end: int, scope: list[str]
) -> tuple[ParsedFunction, int] | None:
    code = state.code
    if not _is_ident_in(code, idx, ("const", "let", "var")) or idx + 1 >= end:
        return None
    if code[idx + 1].kind != "IDENT":
        return None
    eq_idx = _find_var_assign_eq(code, state.pairs, idx + 2, end)
    if eq_idx is None:
        return None
    rhs = eq_idx + 2 if eq_idx + 1 < end and _is_ident(code, eq_idx + 1, "async") else eq_idx + 1
    header_start = idx - 1 if idx > 0 and _is_ident(code, idx - 1, "export") else idx
    name = code[idx + 1].text
    if rhs < end and _is_ident(code, rhs, "function"):
        return _finish_ts_func_expr(state, header_start, rhs, end, name, scope)
    return _try_parse_ts_arrow_rhs(state, header_start, rhs, end, name, scope)


def _finish_ts_func_expr(
    state: _ParseState, header_start: int, fn_idx: int, end: int, name: str, scope: list[str]
) -> tuple[ParsedFunction, int] | None:
    cur = fn_idx + 1
    if cur < end and _is_op(state.code, cur, "*"):
        cur += 1
    if cur < end and state.code[cur].kind == "IDENT":
        cur += 1
    return _finish_ts_sig(state, header_start, cur, end, name, scope)


def _find_var_assign_eq(code: list[Token], pairs: dict[int, int], start: int, end: int) -> int | None:
    if start >= end:
        return None
    if _is_op(code, start, "="):
        return start
    if not _is_op(code, start, ":"):
        return None
    cur = start + 1
    while cur < end:
        if _is_op(code, cur, "="):
            return cur
        if _is_op(code, cur, ";"):
            return None
        cur = _advance_type_token(code, pairs, cur, end)
    return None


def _try_parse_ts_arrow_rhs(
    state: _ParseState, header_start: int, rhs: int, end: int, name: str, scope: list[str]
) -> tuple[ParsedFunction, int] | None:
    code = state.code
    cur = _skip_angle_brackets(code, rhs, end) if rhs < end and _is_op(code, rhs, "<") else rhs
    if cur >= end:
        return None
    if code[cur].kind == "IDENT" and cur + 2 < end and _is_op(code, cur + 1, "=>"):
        return _build_single_param_arrow(state, header_start, cur, name, scope)
    if not _is_op(code, cur, "(") or cur not in state.pairs:
        return None
    close_paren = state.pairs[cur]
    arrow_idx = _find_ts_arrow_after_params(code, state.pairs, close_paren + 1, end)
    if arrow_idx is None:
        return None
    body_open = arrow_idx + 1
    if body_open >= end or not _is_op(code, body_open, "{") or body_open not in state.pairs:
        return None
    fn = _make_fn(name, scope, (header_start, cur, close_paren, body_open, state.pairs[body_open]))
    return fn, state.pairs[body_open] + 1


def _build_single_param_arrow(
    state: _ParseState, header_start: int, param_idx: int, name: str, scope: list[str]
) -> tuple[ParsedFunction, int] | None:
    body_open = param_idx + 2
    if not _is_op(state.code, body_open, "{") or body_open not in state.pairs:
        return None
    fn = _make_fn(
        name,
        scope,
        (header_start, param_idx, param_idx, body_open, state.pairs[body_open]),
        single_param=True,
    )
    return fn, state.pairs[body_open] + 1


def _try_parse_ts_class_method(
    state: _ParseState, idx: int, end: int, scope: list[str]
) -> tuple[ParsedFunction, int] | None:
    code = state.code
    if not _is_method_start_boundary(code, idx):
        return None
    cur = idx
    while cur < end and code[cur].kind == "IDENT" and code[cur].text in TS_CLASS_MODIFIERS:
        if cur + 1 < end and _is_op(code, cur + 1, "("):
            break
        cur += 1
    if cur >= end or code[cur].kind != "IDENT" or code[cur].text in TS_NON_METHOD_KEYWORDS:
        return None
    return _finish_ts_sig(state, idx, cur + 1, end, code[cur].text, scope)


def _try_parse_ts_object_method(
    state: _ParseState, idx: int, end: int, scope: list[str]
) -> tuple[ParsedFunction, int] | None:
    code = state.code
    if idx == 0 or not (code[idx - 1].kind == "OP" and code[idx - 1].text in ("{", ",")):
        return None
    cur = idx + 1 if _is_ident_in(code, idx, ("async", "get", "set")) and idx + 1 < end and code[idx + 1].kind == "IDENT" else idx
    if cur >= end or code[cur].kind != "IDENT" or code[cur].text in TS_NON_METHOD_KEYWORDS:
        return None
    if cur + 1 >= end or not _is_op(code, cur + 1, "(") or (cur + 1) not in state.pairs:
        return None
    return _finish_ts_sig(state, idx, cur + 1, end, code[cur].text, scope)


def _is_method_start_boundary(code: list[Token], idx: int) -> bool:
    if idx == 0:
        return True
    prev = code[idx - 1]
    return prev.kind == "OP" and prev.text in ("{", "}", ";")


def _finish_ts_sig(
    state: _ParseState, header_start: int, after_name: int, end: int, name: str, scope: list[str]
) -> tuple[ParsedFunction, int] | None:
    code = state.code
    cur = _skip_angle_brackets(code, after_name, end) if after_name < end and _is_op(code, after_name, "<") else after_name
    if cur >= end or not _is_op(code, cur, "(") or cur not in state.pairs:
        return None
    close_paren = state.pairs[cur]
    body_open = _find_ts_body_after_params(code, state.pairs, close_paren + 1, end)
    if body_open is None or body_open not in state.pairs:
        return None
    fn = _make_fn(name, scope, (header_start, cur, close_paren, body_open, state.pairs[body_open]))
    return fn, state.pairs[body_open] + 1


def _find_ts_body_after_params(
    code: list[Token], pairs: dict[int, int], start: int, end: int
) -> int | None:
    if start >= end:
        return None
    if _is_op(code, start, "{"):
        return start
    if not _is_op(code, start, ":"):
        return None
    cur = _skip_ts_type_expr(code, pairs, start + 1, end, stop_op="{")
    return cur if cur < end and _is_op(code, cur, "{") else None


def _find_ts_arrow_after_params(
    code: list[Token], pairs: dict[int, int], start: int, end: int
) -> int | None:
    if start >= end:
        return None
    if _is_op(code, start, "=>"):
        return start
    if not _is_op(code, start, ":"):
        return None
    cur = _skip_ts_type_expr(code, pairs, start + 1, end, stop_op="=>")
    return cur if cur < end and _is_op(code, cur, "=>") else None


def _skip_ts_type_expr(
    code: list[Token], pairs: dict[int, int], start: int, end: int, *, stop_op: str
) -> int:
    """Skip a full TypeScript type expression (including inline `{ ... }` object types & unions)."""
    cur = start
    while cur < end:
        cur = _skip_ts_type_atom(code, pairs, cur, end)
        if cur >= end or _is_op(code, cur, ";"):
            return cur
        if stop_op == "=>" and _is_op(code, cur, "=>") and cur + 1 < end and _is_op(code, cur + 1, "{"):
            return cur
        if stop_op == "{" and _is_op(code, cur, "{"):
            return cur
        if _is_type_continuation(code, cur):
            cur += 1
            continue
        return cur
    return cur


def _skip_ts_type_atom(code: list[Token], pairs: dict[int, int], cur: int, end: int) -> int:
    while cur < end and code[cur].kind == "IDENT" and code[cur].text in TS_TYPE_PREFIX_WORDS:
        cur += 1
    if cur < end and _is_op(code, cur, "|"):
        cur += 1
    cur = _advance_type_token(code, pairs, cur, end)
    while cur < end:
        if _is_op(code, cur, ".") and cur + 1 < end and code[cur + 1].kind == "IDENT":
            cur += 2
        elif _is_op(code, cur, "<"):
            cur = _skip_angle_brackets(code, cur, end)
        elif _is_op(code, cur, "[") and cur in pairs:
            cur = pairs[cur] + 1
        else:
            break
    return cur


def _advance_type_token(code: list[Token], pairs: dict[int, int], cur: int, end: int) -> int:
    if cur >= end:
        return cur
    if _is_op(code, cur, "<"):
        return _skip_angle_brackets(code, cur, end)
    if code[cur].kind == "OP" and code[cur].text in ("{", "(", "[") and cur in pairs:
        return pairs[cur] + 1
    return cur + 1


def _is_type_continuation(code: list[Token], cur: int) -> bool:
    tok = code[cur]
    if tok.kind == "OP" and tok.text in TS_TYPE_CONTINUATION_OPS:
        return True
    return tok.kind == "IDENT" and tok.text in TS_TYPE_CONTINUATION_WORDS


def _try_parse_java_method(
    state: _ParseState, idx: int, end: int, scope: list[str]
) -> tuple[ParsedFunction, int] | None:
    code = state.code
    if not _is_java_member_boundary(code, idx):
        return None
    cur = _skip_java_annotations_and_mods(code, state.pairs, idx, end)
    if cur >= end or code[cur].kind != "IDENT":
        return None
    if code[cur].text in CONTROL_KEYWORDS or code[cur].text in JAVA_TYPE_KEYWORDS:
        return None
    name_idx = _locate_java_method_name(code, state.pairs, cur, end, scope)
    if name_idx is None:
        return None
    open_paren = name_idx + 1
    if open_paren >= end or not _is_op(code, open_paren, "(") or open_paren not in state.pairs:
        return None
    close_paren = state.pairs[open_paren]
    body_open = _find_java_method_body(code, close_paren + 1, end)
    if body_open is None or body_open not in state.pairs:
        return None
    fn = _make_fn(
        code[name_idx].text,
        scope,
        (idx, open_paren, close_paren, body_open, state.pairs[body_open]),
    )
    return fn, state.pairs[body_open] + 1


def _is_java_member_boundary(code: list[Token], idx: int) -> bool:
    if idx == 0:
        return True
    prev = code[idx - 1]
    return prev.kind == "OP" and prev.text in ("{", "}", ";", ",")


def _skip_java_annotations_and_mods(
    code: list[Token], pairs: dict[int, int], idx: int, end: int
) -> int:
    cur = idx
    while cur < end:
        if _is_op(code, cur, "@"):
            cur = _skip_java_annotation(code, pairs, cur, end)
        elif code[cur].kind == "IDENT" and code[cur].text in JAVA_MODIFIERS:
            cur += 1
        elif _is_op(code, cur, "<"):
            cur = _skip_angle_brackets(code, cur, end)
        else:
            break
    return cur


def _skip_java_annotation(code: list[Token], pairs: dict[int, int], idx: int, end: int) -> int:
    cur = _skip_qualified_ident(code, idx + 1, end)
    if cur < end and _is_op(code, cur, "(") and cur in pairs:
        return pairs[cur] + 1
    return cur


def _skip_qualified_ident(code: list[Token], idx: int, end: int) -> int:
    if idx >= end or code[idx].kind != "IDENT":
        return idx
    cur = idx + 1
    while cur + 1 < end and _is_op(code, cur, ".") and code[cur + 1].kind == "IDENT":
        cur += 2
    return cur


def _locate_java_method_name(
    code: list[Token], pairs: dict[int, int], start: int, end: int, scope: list[str]
) -> int | None:
    cur = start
    last_ident: int | None = None
    while cur < end:
        tok = code[cur]
        if tok.kind == "OP" and tok.text == "(":
            return _validate_java_method_name(code, start, last_ident, scope)
        if tok.kind == "OP" and tok.text in (";", "{", "}", "="):
            return None
        if tok.kind == "IDENT":
            if tok.text in JAVA_TYPE_KEYWORDS:
                return None
            last_ident = cur
        cur = _advance_java_sig_token(code, pairs, cur, end)
    return None


def _validate_java_method_name(
    code: list[Token], start: int, last_ident: int | None, scope: list[str]
) -> int | None:
    if last_ident is None or code[last_ident].text in CONTROL_KEYWORDS:
        return None
    if last_ident == start:
        return last_ident if scope and code[last_ident].text == scope[-1] else None
    if code[last_ident - 1].text in JAVA_NON_METHOD_PREFIX:
        return None
    return last_ident


def _advance_java_sig_token(code: list[Token], pairs: dict[int, int], cur: int, end: int) -> int:
    if _is_op(code, cur, "@"):
        return _skip_java_annotation(code, pairs, cur, end)
    if _is_op(code, cur, "<"):
        return _skip_angle_brackets(code, cur, end)
    if _is_op(code, cur, "[") and cur in pairs:
        return pairs[cur] + 1
    return cur + 1


def _find_java_method_body(code: list[Token], start: int, end: int) -> int | None:
    cur = start
    if cur < end and _is_ident(code, cur, "throws"):
        cur += 1
        while cur < end and not _is_op(code, cur, "{") and not _is_op(code, cur, ";"):
            cur += 1
    return cur if cur < end and _is_op(code, cur, "{") else None


def _find_next_top_brace(code: list[Token], pairs: dict[int, int], start: int, end: int) -> int | None:
    cur = start
    while cur < end:
        tok = code[cur]
        if tok.kind == "OP" and tok.text == "{":
            return cur
        if tok.kind == "OP" and tok.text == ";":
            return None
        if tok.kind == "OP" and tok.text == "<":
            cur = _skip_angle_brackets(code, cur, end)
            continue
        if tok.kind == "OP" and tok.text in ("(", "[") and cur in pairs:
            cur = pairs[cur] + 1
            continue
        cur += 1
    return None


def _skip_angle_brackets(code: list[Token], start: int, end: int) -> int:
    depth = 0
    cur = start
    while cur < end:
        tok = code[cur]
        if tok.kind == "OP":
            if tok.text == "<":
                depth += 1
            elif tok.text in ANGLE_CLOSE_DELTAS:
                depth -= ANGLE_CLOSE_DELTAS[tok.text]
                if depth <= 0:
                    return cur + 1
            elif tok.text == ";":
                return start + 1
        cur += 1
    return start + 1


def _make_fn(
    name: str,
    scope: list[str],
    bounds: tuple[int, int, int, int, int],
    *,
    single_param: bool = False,
) -> ParsedFunction:
    header_idx, param_open_idx, param_close_idx, body_open_idx, body_close_idx = bounds
    qualname = ".".join([*scope, name]) if scope else name
    return ParsedFunction(
        name=name,
        qualname=qualname,
        header_idx=header_idx,
        param_open_idx=param_open_idx,
        param_close_idx=param_close_idx,
        body_open_idx=body_open_idx,
        body_close_idx=body_close_idx,
        single_param=single_param,
    )


def _is_ident(code: list[Token], idx: int, text: str) -> bool:
    return idx < len(code) and code[idx].kind == "IDENT" and code[idx].text == text


def _is_ident_in(code: list[Token], idx: int, options: tuple[str, ...]) -> bool:
    return idx < len(code) and code[idx].kind == "IDENT" and code[idx].text in options


def _is_op(code: list[Token], idx: int, text: str) -> bool:
    return idx < len(code) and code[idx].kind == "OP" and code[idx].text == text
