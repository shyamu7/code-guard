"""Token-driven structural complexity metrics for TypeScript and Java functions."""

from __future__ import annotations

from dataclasses import dataclass

from .brace_lexer import Token
from .models import FunctionMetric

WILDCARD_PREV_OPS = frozenset({"<", ",", "(", "&"})
WILDCARD_NEXT_KEYWORDS = frozenset({"extends", "super"})
WILDCARD_NEXT_OPS = frozenset({":", ">", ",", ")", "&"})
LOGICAL_OPS = frozenset({"&&", "||", "??"})
BOOL_COND_OPS = frozenset({"&&", "||"})
STATEMENT_ENDS = frozenset({";", "}", ",", ":"})
NESTED_CONTROL_WORDS = frozenset({"if", "for", "while", "do", "switch", "try"})
NEW_STMT_WORDS = frozenset(
    {
        "if",
        "else",
        "for",
        "while",
        "do",
        "switch",
        "try",
        "catch",
        "return",
        "const",
        "let",
        "var",
        "throw",
        "break",
        "continue",
    }
)


@dataclass(frozen=True)
class ParsedFunction:
    """Extracted function or method header and token index boundaries."""

    name: str
    qualname: str
    header_idx: int
    param_open_idx: int
    param_close_idx: int
    body_open_idx: int
    body_close_idx: int
    single_param: bool = False


def measure_parsed_functions(
    code: list[Token],
    pairs: dict[int, int],
    funcs: list[ParsedFunction],
    language: str,
) -> list[FunctionMetric]:
    """Compute FunctionMetric entries for all extracted functions without double-counting nested ones."""
    disambiguated = _disambiguate_qualnames(code, pairs, funcs, language)
    skip_map = _build_nested_skip_map(disambiguated)
    metrics = [
        _measure_single(code, pairs, fn, skip_map.get(idx, ()))
        for idx, fn in enumerate(disambiguated)
    ]
    metrics.sort(key=lambda item: (item.start_line, item.end_line))
    return metrics


def _disambiguate_qualnames(
    code: list[Token],
    pairs: dict[int, int],
    funcs: list[ParsedFunction],
    language: str,
) -> list[ParsedFunction]:
    counts: dict[str, int] = {}
    for fn in funcs:
        counts[fn.qualname] = counts.get(fn.qualname, 0) + 1
    if all(count == 1 for count in counts.values()):
        return funcs

    if language == "java":
        funcs = _typed_overloads(code, pairs, funcs)
    used: set[str] = set()
    result: list[ParsedFunction] = []
    for fn in funcs:
        if counts.get(fn.qualname, 1) == 1:
            result.append(fn)
            continue
        unique_name = _allocate_unique_qualname(fn, code, pairs, language, used)
        result.append(_with_qualname(fn, unique_name))
    return result


def _typed_overloads(code, pairs, funcs):
    groups = {}
    for fn in funcs:
        arity = count_params(code, pairs, fn.param_open_idx, fn.param_close_idx)
        groups.setdefault((fn.qualname, arity), []).append(fn)
    names = {}
    for group in groups.values():
        if len(group) < 2:
            continue
        for fn in group:
            signature = _java_signature(code, pairs, fn)
            names[fn.header_idx] = _with_qualname(fn, f"{fn.qualname}({signature})")
    return [names.get(fn.header_idx, fn) for fn in funcs]


def _java_signature(code, pairs, fn):
    spans = _parameter_spans(code, pairs, fn.param_open_idx, fn.param_close_idx)
    return ",".join(_parameter_type(code, pairs, start, end) for start, end in spans)


def _parameter_type(code, pairs, start, end):
    tokens = []
    index = start
    while index < end - 1:
        part = code[index].text
        if part == "@":
            index += 2
            while index < end and code[index].text == ".":
                index += 2
            if index in pairs and code[index].text == "(":
                index = pairs[index] + 1
            continue
        if part != "final":
            tokens.append(part)
        index += 1
    return "".join(tokens)


def _allocate_unique_qualname(
    fn: ParsedFunction,
    code: list[Token],
    pairs: dict[int, int],
    language: str,
    used: set[str],
) -> str:
    arity = 1 if fn.single_param else count_params(code, pairs, fn.param_open_idx, fn.param_close_idx)
    base = f"{fn.qualname}({arity})" if language == "java" else fn.qualname
    candidate = base if language == "java" else f"{base}#1"
    ordinal = 2
    while candidate in used:
        candidate = f"{base}#{ordinal}"
        ordinal += 1
    used.add(candidate)
    return candidate


def _with_qualname(fn: ParsedFunction, qualname: str) -> ParsedFunction:
    return ParsedFunction(
        name=fn.name,
        qualname=qualname,
        header_idx=fn.header_idx,
        param_open_idx=fn.param_open_idx,
        param_close_idx=fn.param_close_idx,
        body_open_idx=fn.body_open_idx,
        body_close_idx=fn.body_close_idx,
        single_param=fn.single_param,
    )


def _build_nested_skip_map(funcs: list[ParsedFunction]) -> dict[int, tuple[tuple[int, int], ...]]:
    skip_map: dict[int, tuple[tuple[int, int], ...]] = {}
    for outer_idx, outer in enumerate(funcs):
        children = [
            (inner.header_idx, inner.body_close_idx)
            for inner_idx, inner in enumerate(funcs)
            if inner_idx != outer_idx
            and outer.body_open_idx < inner.header_idx
            and inner.body_close_idx < outer.body_close_idx
        ]
        skip_map[outer_idx] = _merge_intervals(children)
    return skip_map


def _merge_intervals(intervals: list[tuple[int, int]]) -> tuple[tuple[int, int], ...]:
    if not intervals:
        return ()
    ordered = sorted(intervals)
    merged: list[tuple[int, int]] = [ordered[0]]
    for start, end in ordered[1:]:
        prev_s, prev_e = merged[-1]
        if start <= prev_e + 1:
            merged[-1] = (prev_s, max(prev_e, end))
        else:
            merged.append((start, end))
    return tuple(merged)


def _measure_single(
    code: list[Token],
    pairs: dict[int, int],
    fn: ParsedFunction,
    skip_ranges: tuple[tuple[int, int], ...],
) -> FunctionMetric:
    start_line = code[fn.header_idx].line
    end_line = code[fn.body_close_idx].end_line
    ncss = _count_token_lines(code, fn.header_idx, fn.body_close_idx)
    params = 1 if fn.single_param else count_params(code, pairs, fn.param_open_idx, fn.param_close_idx)
    walker = _MetricWalker(code, pairs, skip_ranges)
    walker.walk_range(fn.body_open_idx + 1, fn.body_close_idx, nesting=0)
    return FunctionMetric(
        name=fn.name,
        qualname=fn.qualname,
        start_line=start_line,
        end_line=end_line,
        ncss=ncss,
        cyclomatic=walker.cyclomatic,
        cognitive=walker.cognitive,
        max_nesting=walker.max_nesting,
        params=params,
        max_bool_ops=walker.max_bool_ops,
    )


def _count_token_lines(code: list[Token], start_idx: int, end_idx: int) -> int:
    lines: set[int] = set()
    for idx in range(start_idx, end_idx + 1):
        tok = code[idx]
        for line_no in range(tok.line, tok.end_line + 1):
            lines.add(line_no)
    return len(lines)


def count_params(code: list[Token], pairs: dict[int, int], open_idx: int, close_idx: int) -> int:
    """Count top-level comma-separated parameters, ignoring nested (), {}, [], <> and TS `this`."""
    items = _parameter_spans(code, pairs, open_idx, close_idx)
    if items and code[items[0][0]].kind == "IDENT" and code[items[0][0]].text == "this":
        return len(items) - 1
    return len(items)


def _parameter_spans(code, pairs, open_idx, close_idx):
    items: list[tuple[int, int]] = []
    seg_start = open_idx + 1
    cur = open_idx + 1
    angle_depth = 0
    while cur < close_idx:
        tok = code[cur]
        if tok.kind == "OP" and tok.text in ("(", "{", "[") and cur in pairs:
            cur = pairs[cur] + 1
            continue
        angle_depth = _update_angle_depth(tok, angle_depth)
        if tok.kind == "OP" and tok.text == "," and angle_depth == 0:
            if cur > seg_start:
                items.append((seg_start, cur))
            seg_start = cur + 1
        cur += 1
    if seg_start < close_idx:
        items.append((seg_start, close_idx))
    return items


def _update_angle_depth(tok: Token, depth: int) -> int:
    if tok.kind != "OP":
        return depth
    if tok.text == "<":
        return depth + 1
    if tok.text == ">":
        return max(0, depth - 1)
    if tok.text == ">>":
        return max(0, depth - 2)
    if tok.text == ">>>":
        return max(0, depth - 3)
    return depth


class _MetricWalker:
    """Token-driven CC, Cognitive Complexity, nesting, and bool-ops evaluator."""

    def __init__(
        self,
        code: list[Token],
        pairs: dict[int, int],
        skip_ranges: tuple[tuple[int, int], ...],
    ) -> None:
        self.code = code
        self.pairs = pairs
        self.skip_ranges = skip_ranges
        self.cyclomatic = 1
        self.cognitive = 0
        self.max_nesting = 0
        self.max_bool_ops = 0

    def walk_range(self, start: int, end: int, nesting: int) -> None:
        idx = start
        last_logic_op: str | None = None
        while idx < end:
            skipped = self._find_skip_end(idx)
            if skipped is not None:
                idx = skipped + 1
                last_logic_op = None
                continue
            nxt = self._visit_control_or_lambda(idx, end, nesting)
            if nxt is not None:
                idx = nxt
                last_logic_op = None
                continue
            last_logic_op = self._score_token(idx, nesting, last_logic_op)
            idx += 1

    def _find_skip_end(self, idx: int) -> int | None:
        for s_start, s_end in self.skip_ranges:
            if s_start <= idx <= s_end:
                return s_end
        return None

    def _visit_control_or_lambda(self, idx: int, end: int, nesting: int) -> int | None:
        tok = self.code[idx]
        if tok.kind == "IDENT":
            handler = _CONTROL_HANDLERS.get(tok.text)
            if handler is not None:
                return handler(self, idx, end, nesting)
        if tok.kind == "OP" and tok.text in ("=>", "->"):
            return self._visit_inline_arrow(idx, end, nesting)
        return None

    def _visit_if(self, idx: int, end: int, nesting: int, *, is_else_if: bool = False) -> int:
        self.cyclomatic += 1
        self.cognitive += 1 if is_else_if else (1 + nesting)
        next_depth = nesting + 1
        self.max_nesting = max(self.max_nesting, next_depth)
        cur = self._consume_condition(idx + 1, end, nesting, record_bool=True)
        cur = self._walk_statement_or_block(cur, end, next_depth)
        if cur < end and _is_ident(self.code, cur, "else"):
            if cur + 1 < end and _is_ident(self.code, cur + 1, "if"):
                return self._visit_if(cur + 1, end, nesting, is_else_if=True)
            self.cognitive += 1
            return self._walk_statement_or_block(cur + 1, end, next_depth)
        return cur

    def _visit_for(self, idx: int, end: int, nesting: int) -> int:
        return self._visit_loop_head(idx, end, nesting, check_bool=False)

    def _visit_while(self, idx: int, end: int, nesting: int) -> int:
        return self._visit_loop_head(idx, end, nesting, check_bool=True)

    def _visit_loop_head(self, idx: int, end: int, nesting: int, *, check_bool: bool) -> int:
        self.cyclomatic += 1
        self.cognitive += 1 + nesting
        next_depth = nesting + 1
        self.max_nesting = max(self.max_nesting, next_depth)
        cur = self._consume_condition(idx + 1, end, nesting, record_bool=check_bool)
        return self._walk_statement_or_block(cur, end, next_depth)

    def _visit_do_while(self, idx: int, end: int, nesting: int) -> int:
        self.cyclomatic += 1
        self.cognitive += 1 + nesting
        next_depth = nesting + 1
        self.max_nesting = max(self.max_nesting, next_depth)
        cur = self._walk_statement_or_block(idx + 1, end, next_depth)
        if cur < end and _is_ident(self.code, cur, "while"):
            cur = self._consume_condition(cur + 1, end, nesting, record_bool=True)
        return cur

    def _visit_switch(self, idx: int, end: int, nesting: int) -> int:
        self.cognitive += 1 + nesting
        next_depth = nesting + 1
        self.max_nesting = max(self.max_nesting, next_depth)
        cur = self._consume_condition(idx + 1, end, nesting, record_bool=False)
        return self._walk_statement_or_block(cur, end, next_depth)

    def _visit_try(self, idx: int, end: int, nesting: int) -> int:
        next_depth = nesting + 1
        self.max_nesting = max(self.max_nesting, next_depth)
        cur = idx + 1
        if cur < end and _is_op(self.code, cur, "(") and cur in self.pairs:
            self.walk_range(cur + 1, self.pairs[cur], nesting)
            cur = self.pairs[cur] + 1
        return self._walk_statement_or_block(cur, end, next_depth)

    def _visit_catch(self, idx: int, end: int, nesting: int) -> int:
        self.cyclomatic += 1
        self.cognitive += 1 + nesting
        next_depth = nesting + 1
        self.max_nesting = max(self.max_nesting, next_depth)
        cur = idx + 1
        if cur < end and _is_op(self.code, cur, "(") and cur in self.pairs:
            cur = self.pairs[cur] + 1
        return self._walk_statement_or_block(cur, end, next_depth)

    def _visit_finally(self, idx: int, end: int, nesting: int) -> int:
        return self._walk_statement_or_block(idx + 1, end, nesting + 1)

    def _visit_inline_arrow(self, idx: int, end: int, nesting: int) -> int | None:
        body = idx + 1
        if body < end and _is_op(self.code, body, "{") and body in self.pairs:
            close_brace = self.pairs[body]
            extra = 0 if _is_java_switch_arrow(self.code, idx) else 1
            self.walk_range(body + 1, close_brace, nesting + extra)
            return close_brace + 1
        return None

    def _consume_condition(self, idx: int, end: int, nesting: int, *, record_bool: bool) -> int:
        if idx >= end or not _is_op(self.code, idx, "(") or idx not in self.pairs:
            return idx
        close_paren = self.pairs[idx]
        if record_bool:
            bool_count = sum(
                1 for i in range(idx + 1, close_paren)
                if self.code[i].kind == "OP" and self.code[i].text in BOOL_COND_OPS
            )
            self.max_bool_ops = max(self.max_bool_ops, bool_count)
        self.walk_range(idx + 1, close_paren, nesting)
        return close_paren + 1

    def _walk_statement_or_block(self, idx: int, end: int, nesting: int) -> int:
        if idx >= end:
            return idx
        if _is_op(self.code, idx, "{") and idx in self.pairs:
            close_brace = self.pairs[idx]
            self.walk_range(idx + 1, close_brace, nesting)
            return close_brace + 1
        stmt_end = self._find_single_stmt_end(idx, end)
        self.walk_range(idx, stmt_end, nesting)
        return stmt_end

    def _find_single_stmt_end(self, idx: int, end: int) -> int:
        if idx < end and self.code[idx].kind == "IDENT" and self.code[idx].text in NESTED_CONTROL_WORDS:
            return self._skip_nested_control_stmt(idx, end)
        cur = idx
        while cur < end:
            tok = self.code[cur]
            if tok.kind == "OP" and tok.text == ";":
                return cur + 1
            if tok.kind == "OP" and tok.text in ("(", "{", "[") and cur in self.pairs:
                cur = self.pairs[cur] + 1
                continue
            if cur > idx and tok.line > self.code[cur - 1].end_line and _looks_like_new_stmt(self.code, cur):
                return cur
            cur += 1
        return end

    def _skip_nested_control_stmt(self, idx: int, end: int) -> int:
        cur = idx + 1
        if cur < end and _is_op(self.code, cur, "(") and cur in self.pairs:
            cur = self.pairs[cur] + 1
        if cur < end and _is_op(self.code, cur, "{") and cur in self.pairs:
            return self.pairs[cur] + 1
        return self._find_single_stmt_end(cur, end)

    def _score_token(self, idx: int, nesting: int, last_logic_op: str | None) -> str | None:
        tok = self.code[idx]
        if tok.kind == "IDENT":
            if tok.text == "case":
                self.cyclomatic += 1
                return None
            if tok.text in ("break", "continue"):
                self.cognitive += 1
                return None
            return last_logic_op
        if tok.kind != "OP":
            return last_logic_op
        if tok.text in LOGICAL_OPS:
            self.cyclomatic += 1
            if tok.text != last_logic_op:
                self.cognitive += 1
            return tok.text
        if tok.text == "?" and _is_ternary_question(self.code, idx):
            self.cyclomatic += 1
            self.cognitive += 1 + nesting
            return None
        if tok.text in STATEMENT_ENDS:
            return None
        return last_logic_op


_CONTROL_HANDLERS = {
    "if": _MetricWalker._visit_if,
    "for": _MetricWalker._visit_for,
    "while": _MetricWalker._visit_while,
    "do": _MetricWalker._visit_do_while,
    "switch": _MetricWalker._visit_switch,
    "try": _MetricWalker._visit_try,
    "catch": _MetricWalker._visit_catch,
    "finally": _MetricWalker._visit_finally,
}


def _is_java_switch_arrow(code: list[Token], arrow_idx: int) -> bool:
    if code[arrow_idx].text != "->":
        return False
    for probe in range(arrow_idx - 1, max(-1, arrow_idx - 12), -1):
        tok = code[probe]
        if tok.kind == "IDENT" and tok.text in ("case", "default"):
            return True
        if tok.kind == "OP" and tok.text in (";", "{", "}", "("):
            return False
    return False


def _looks_like_new_stmt(code: list[Token], idx: int) -> bool:
    prev = code[idx - 1]
    tok = code[idx]
    if prev.kind == "OP" and prev.text not in (")", "]", "}", "++", "--"):
        return False
    return tok.kind == "IDENT" and tok.text in NEW_STMT_WORDS


def _is_ternary_question(code: list[Token], idx: int) -> bool:
    if idx + 1 < len(code):
        nxt = code[idx + 1]
        if nxt.kind == "OP" and nxt.text in WILDCARD_NEXT_OPS:
            return False
        if nxt.kind == "IDENT" and nxt.text in WILDCARD_NEXT_KEYWORDS:
            return False
    if idx > 0:
        prev = code[idx - 1]
        if prev.kind == "OP" and prev.text in WILDCARD_PREV_OPS:
            return False
    return True


def _is_ident(code: list[Token], idx: int, text: str) -> bool:
    return idx < len(code) and code[idx].kind == "IDENT" and code[idx].text == text


def _is_op(code: list[Token], idx: int, text: str) -> bool:
    return idx < len(code) and code[idx].kind == "OP" and code[idx].text == text
