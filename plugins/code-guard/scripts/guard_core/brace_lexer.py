"""Zero-dependency lexical scanner for TypeScript (.ts/.tsx) and Java (.java)."""

from __future__ import annotations

from dataclasses import dataclass

REGEX_PREV_KEYWORDS = frozenset(
    {
        "return",
        "case",
        "throw",
        "in",
        "instanceof",
        "of",
        "typeof",
        "void",
        "delete",
        "await",
        "yield",
        "new",
        "else",
        "do",
        "export",
        "default",
    }
)

COND_PAREN_KEYWORDS = frozenset({"if", "while", "for", "with"})
DIV_PREV_OPS = frozenset({")", "]", "++", "--"})
JSX_NO_START_OPS = frozenset({")", "]", "++", "--", "."})
GENERIC_AFTER_IDENT = frozenset({",", "="})

THREE_CHAR_OPS = frozenset({"===", "!==", ">>>", "&&=", "||=", "??=", "...", "<<=", ">>="})
TWO_CHAR_OPS = frozenset(
    {
        "=>",
        "?.",
        "??",
        "&&",
        "||",
        "==",
        "!=",
        "<=",
        ">=",
        "++",
        "--",
        "<<",
        ">>",
        "::",
        "->",
        "+=",
        "-=",
        "*=",
        "/=",
        "%=",
        "&=",
        "|=",
        "^=",
        "**",
    }
)


@dataclass(frozen=True)
class Token:
    """Single lexical token with exact source offsets and 1-based line range."""

    kind: str
    text: str
    start: int
    end: int
    line: int
    end_line: int


@dataclass
class _LexerFrame:
    """Nested lexical state for TS template expressions and TSX JSX blocks."""

    kind: str  # "TEMPLATE_EXPR" | "JSX_OPEN" | "JSX_CHILDREN" | "JSX_EXPR"
    brace_depth: int = 0
    tag_name: str = ""
    in_tag_head: bool = False


class _BraceLexer:
    """State-machine lexer handling comments, strings, text blocks, templates, regexes, and JSX."""

    def __init__(self, source: str, language: str, *, is_tsx: bool = False) -> None:
        self.src = source
        self.n = len(source)
        self.language = language
        self.is_tsx = is_tsx and language == "typescript"
        self.pos = 0
        self.line = 1
        self.tokens: list[Token] = []
        self.frames: list[_LexerFrame] = []
        self.paren_cond_stack: list[bool] = []
        self.prev_code: Token | None = None
        self.prev_was_cond_close = False

    def tokenize(self) -> list[Token]:
        while self.pos < self.n:
            top = self.frames[-1] if self.frames else None
            if top is not None and top.kind == "JSX_CHILDREN":
                self._step_jsx_children()
            elif top is not None and top.kind == "JSX_OPEN":
                self._step_jsx_open(top)
            else:
                self._step_code()
        return self.tokens

    def _emit(self, kind: str, start: int, end: int, start_line: int) -> Token:
        tok = Token(kind, self.src[start:end], start, end, start_line, self.line)
        self.tokens.append(tok)
        if kind != "COMMENT":
            self.prev_code = tok
            if kind != "OP" or tok.text != ")":
                self.prev_was_cond_close = False
        return tok

    def _advance_to(self, new_pos: int) -> None:
        self.line += self.src.count("\n", self.pos, new_pos)
        self.pos = new_pos

    def _skip_ws(self) -> None:
        idx = self.pos
        while idx < self.n and self.src[idx] in " \t\r\n\f\v":
            idx += 1
        self._advance_to(idx)

    def _step_code(self) -> None:
        self._skip_ws()
        if self.pos >= self.n:
            return
        ch = self.src[self.pos]
        if self._try_lex_special_code(ch):
            return
        if ch.isalpha() or ch in ("_", "$"):
            self._lex_ident()
            return
        nxt = self.src[self.pos + 1] if self.pos + 1 < self.n else ""
        if ch.isdigit() or (ch == "." and nxt.isdigit()):
            self._lex_number()
            return
        self._lex_operator()

    def _try_lex_special_code(self, ch: str) -> bool:
        nxt = self.src[self.pos + 1] if self.pos + 1 < self.n else ""
        if ch == "/" and nxt in ("/", "*"):
            self._lex_comment()
            return True
        if self._try_lex_string_or_template(ch):
            return True
        if ch == "/" and self._can_start_regex() and self._try_lex_regex():
            return True
        if ch == "<" and self.is_tsx and self._can_start_jsx() and self._try_enter_jsx():
            return True
        return ch == "}" and self._handle_closing_brace_frame()

    def _try_lex_string_or_template(self, ch: str) -> bool:
        if self.language == "java" and ch == '"' and self.src.startswith('"""', self.pos):
            self._lex_java_text_block()
            return True
        if ch in ("'", '"'):
            self._lex_quoted(ch)
            return True
        if ch == "`" and self.language == "typescript":
            self._lex_template_chunk(is_head=True)
            return True
        return False

    def _handle_closing_brace_frame(self) -> bool:
        if not self.frames:
            return False
        top = self.frames[-1]
        if top.kind == "TEMPLATE_EXPR" and top.brace_depth == 0:
            self.frames.pop()
            self._lex_template_chunk(is_head=False)
            return True
        if top.kind == "JSX_EXPR" and top.brace_depth == 0:
            start, start_line = self.pos, self.line
            self._advance_to(self.pos + 1)
            self._emit("OP", start, self.pos, start_line)
            self.frames.pop()
            return True
        return False

    def _lex_comment(self) -> None:
        start, start_line = self.pos, self.line
        if self.src[self.pos + 1] == "/":
            nl = self.src.find("\n", self.pos + 2)
            end = self.n if nl < 0 else nl
            self._advance_to(end)
            self._emit("COMMENT", start, end, start_line)
            return
        end_idx = self.src.find("*/", self.pos + 2)
        end = self.n if end_idx < 0 else end_idx + 2
        self._advance_to(end)
        self._emit("COMMENT", start, end, start_line)

    def _lex_quoted(self, quote: str) -> None:
        start, start_line = self.pos, self.line
        idx = self.pos + 1
        while idx < self.n:
            ch = self.src[idx]
            if ch == "\\" and idx + 1 < self.n:
                idx += 2
                continue
            if ch == quote:
                idx += 1
                break
            if ch == "\n":
                break
            idx += 1
        self._advance_to(idx)
        self._emit("STRING", start, idx, start_line)

    def _lex_java_text_block(self) -> None:
        start, start_line = self.pos, self.line
        idx = self.pos + 3
        while idx < self.n:
            if self.src[idx] == "\\" and idx + 1 < self.n:
                idx += 2
                continue
            if self.src.startswith('"""', idx):
                idx += 3
                break
            idx += 1
        self._advance_to(idx)
        self._emit("STRING", start, idx, start_line)

    def _lex_template_chunk(self, *, is_head: bool) -> None:
        start, start_line = self.pos, self.line
        end_idx, hit_expr = self._scan_template_end(self.pos + 1)
        self._advance_to(end_idx)
        if hit_expr:
            self._emit("TEMPLATE_HEAD" if is_head else "TEMPLATE_MIDDLE", start, end_idx, start_line)
            self.frames.append(_LexerFrame(kind="TEMPLATE_EXPR", brace_depth=0))
            return
        self._emit("TEMPLATE_FULL" if is_head else "TEMPLATE_TAIL", start, end_idx, start_line)

    def _scan_template_end(self, idx: int) -> tuple[int, bool]:
        while idx < self.n:
            ch = self.src[idx]
            if ch == "\\" and idx + 1 < self.n:
                idx += 2
            elif ch == "`":
                return idx + 1, False
            elif ch == "$" and idx + 1 < self.n and self.src[idx + 1] == "{":
                return idx + 2, True
            else:
                idx += 1
        return idx, False

    def _can_start_regex(self) -> bool:
        if self.language != "typescript":
            return False
        if self.prev_was_cond_close:
            return True
        prev = self.prev_code
        if prev is None:
            return True
        if prev.kind == "IDENT":
            return prev.text in REGEX_PREV_KEYWORDS
        if prev.kind in ("TEMPLATE_HEAD", "TEMPLATE_MIDDLE"):
            return True
        if prev.kind == "OP":
            return prev.text not in DIV_PREV_OPS
        return False

    def _try_lex_regex(self) -> bool:
        start, start_line = self.pos, self.line
        close_slash = self._scan_regex_close(self.pos + 1)
        if close_slash < 0:
            return False
        end_idx = close_slash + 1
        while end_idx < self.n and self.src[end_idx].isalpha():
            end_idx += 1
        self._advance_to(end_idx)
        self._emit("REGEX", start, end_idx, start_line)
        return True

    def _scan_regex_close(self, idx: int) -> int:
        in_class = False
        while idx < self.n:
            ch = self.src[idx]
            if ch in ("\n", "\r"):
                return -1
            if ch == "\\" and idx + 1 < self.n:
                idx += 2
                continue
            if ch == "[":
                in_class = True
            elif ch == "]":
                in_class = False
            elif ch == "/" and not in_class:
                return idx
            idx += 1
        return -1

    def _can_start_jsx(self) -> bool:
        prev = self.prev_code
        if prev is None:
            return True
        if prev.kind == "IDENT":
            return prev.text in REGEX_PREV_KEYWORDS
        if prev.kind in ("TEMPLATE_HEAD", "TEMPLATE_MIDDLE", "JSX_TEXT"):
            return True
        if prev.kind == "OP":
            return prev.text not in JSX_NO_START_OPS
        return False

    def _try_enter_jsx(self) -> bool:
        idx = self.pos + 1
        if idx >= self.n:
            return False
        if self.src[idx] == ">":
            start, start_line = self.pos, self.line
            self._advance_to(idx + 1)
            self._emit("JSX_TAG", start, idx + 1, start_line)
            self.frames.append(_LexerFrame(kind="JSX_CHILDREN", tag_name=""))
            return True
        if not (self.src[idx].isalpha() or self.src[idx] in ("_", "$")):
            return False
        tag_end = self._scan_jsx_tag_name(idx)
        if not self._looks_like_jsx_after_tag(tag_end):
            return False
        tag_name = self.src[idx:tag_end]
        start, start_line = self.pos, self.line
        self._advance_to(tag_end)
        self._emit("JSX_TAG", start, tag_end, start_line)
        self.frames.append(_LexerFrame(kind="JSX_OPEN", tag_name=tag_name, in_tag_head=True))
        return True

    def _scan_jsx_tag_name(self, idx: int) -> int:
        while idx < self.n and (self.src[idx].isalnum() or self.src[idx] in ("_", "$", ".", "-", ":")):
            idx += 1
        return idx

    def _looks_like_jsx_after_tag(self, idx: int) -> bool:
        if idx >= self.n:
            return False
        ch = self.src[idx]
        if ch in (">", "/"):
            return True
        if ch in " \t\r\n":
            probe = idx
            while probe < self.n and self.src[probe] in " \t\r\n":
                probe += 1
            if probe < self.n and self.src.startswith("extends", probe):
                after = probe + 7
                if after >= self.n or not (self.src[after].isalnum() or self.src[after] == "_"):
                    return False
            return True
        if ch in GENERIC_AFTER_IDENT:
            return False
        return ch == "<"

    def _step_jsx_open(self, frame: _LexerFrame) -> None:
        self._skip_ws()
        if self.pos >= self.n:
            self.frames.pop()
            return
        if self._try_step_jsx_open_delimiter(frame):
            return
        frame.in_tag_head = False
        self._step_jsx_open_attr_token()

    def _try_step_jsx_open_delimiter(self, frame: _LexerFrame) -> bool:
        ch = self.src[self.pos]
        nxt = self.src[self.pos + 1] if self.pos + 1 < self.n else ""
        if ch == "/" and nxt == ">":
            self._emit_simple("JSX_TAG", 2)
            self.frames.pop()
            return True
        if ch == ">":
            self._emit_simple("JSX_TAG", 1)
            frame.kind = "JSX_CHILDREN"
            return True
        if ch == "<" and frame.in_tag_head:
            self._skip_jsx_type_args()
            frame.in_tag_head = False
            return True
        return False

    def _step_jsx_open_attr_token(self) -> None:
        ch = self.src[self.pos]
        nxt = self.src[self.pos + 1] if self.pos + 1 < self.n else ""
        if ch == "{":
            self._emit_simple("OP", 1)
            self.frames.append(_LexerFrame(kind="JSX_EXPR", brace_depth=0))
            return
        if ch == "/" and nxt in ("/", "*"):
            self._lex_comment()
            return
        if ch in ("'", '"'):
            self._lex_quoted(ch)
            return
        if ch == ";":
            self.frames.pop()
            self._lex_operator()
            return
        if ch.isalpha() or ch in ("_", "$"):
            self._lex_ident()
            return
        self._lex_operator()

    def _emit_simple(self, kind: str, length: int) -> None:
        start, start_line = self.pos, self.line
        self._advance_to(self.pos + length)
        self._emit(kind, start, self.pos, start_line)

    def _skip_jsx_type_args(self) -> None:
        depth = 0
        idx = self.pos
        while idx < self.n:
            ch = self.src[idx]
            if ch == "<":
                depth += 1
            elif ch == ">":
                depth -= 1
                if depth == 0:
                    self._advance_to(idx + 1)
                    return
            elif ch == ";":
                self._advance_to(idx)
                return
            idx += 1
        self._advance_to(idx)

    def _step_jsx_children(self) -> None:
        start, start_line = self.pos, self.line
        ch = self.src[self.pos]
        if ch == "{":
            self._advance_to(self.pos + 1)
            self._emit("OP", start, self.pos, start_line)
            self.frames.append(_LexerFrame(kind="JSX_EXPR", brace_depth=0))
            return
        if ch == "<":
            if self._try_lex_jsx_closing_tag():
                return
            if self._try_enter_jsx():
                return
        idx = self.pos + 1
        while idx < self.n and self.src[idx] not in ("{", "<"):
            idx += 1
        self._advance_to(idx)
        if self.src[start:idx].strip():
            self._emit("JSX_TEXT", start, idx, start_line)

    def _try_lex_jsx_closing_tag(self) -> bool:
        if self.pos + 1 >= self.n or self.src[self.pos + 1] != "/":
            return False
        close_gt = self.src.find(">", self.pos + 2)
        if close_gt < 0:
            self._advance_to(self.n)
            self.frames.pop()
            return True
        start, start_line = self.pos, self.line
        self._advance_to(close_gt + 1)
        self._emit("JSX_TAG", start, close_gt + 1, start_line)
        self.frames.pop()
        return True

    def _lex_ident(self) -> None:
        start, start_line = self.pos, self.line
        idx = self.pos + 1
        while idx < self.n and (self.src[idx].isalnum() or self.src[idx] in ("_", "$")):
            idx += 1
        self._advance_to(idx)
        self._emit("IDENT", start, idx, start_line)

    def _lex_number(self) -> None:
        start, start_line = self.pos, self.line
        idx = self.pos + 1
        while idx < self.n and (self.src[idx].isalnum() or self.src[idx] in ("_", ".")):
            if self.src[idx] in ("e", "E") and idx + 1 < self.n and self.src[idx + 1] in ("+", "-"):
                idx += 2
                continue
            idx += 1
        self._advance_to(idx)
        self._emit("NUMBER", start, idx, start_line)

    def _lex_operator(self) -> None:
        start, start_line = self.pos, self.line
        text = self._match_operator_text()
        self._advance_to(self.pos + len(text))
        self._track_delimiters(text)
        self._emit("OP", start, self.pos, start_line)

    def _match_operator_text(self) -> str:
        three = self.src[self.pos : self.pos + 3]
        if three in THREE_CHAR_OPS:
            return three
        two = self.src[self.pos : self.pos + 2]
        if two in TWO_CHAR_OPS:
            return two
        return self.src[self.pos]

    def _track_delimiters(self, text: str) -> None:
        if text == "{":
            if self.frames and self.frames[-1].kind in ("TEMPLATE_EXPR", "JSX_EXPR"):
                self.frames[-1].brace_depth += 1
        elif text == "}":
            if self.frames and self.frames[-1].kind in ("TEMPLATE_EXPR", "JSX_EXPR"):
                self.frames[-1].brace_depth = max(0, self.frames[-1].brace_depth - 1)
        elif text == "(":
            is_cond = self.prev_code is not None and (
                self.prev_code.kind == "IDENT" and self.prev_code.text in COND_PAREN_KEYWORDS
            )
            self.paren_cond_stack.append(is_cond)
        elif text == ")":
            self.prev_was_cond_close = self.paren_cond_stack.pop() if self.paren_cond_stack else False


def tokenize_brace(source: str, language: str, *, is_tsx: bool = False) -> list[Token]:
    """Tokenize TypeScript, TSX, or Java source into structured tokens (including comments)."""
    return _BraceLexer(source, language, is_tsx=is_tsx).tokenize()


def extract_comment_lines(tokens: list[Token]) -> list[tuple[int, str]]:
    """Expand COMMENT tokens into (1-based line number, line text) pairs."""
    result: list[tuple[int, str]] = []
    for tok in tokens:
        if tok.kind != "COMMENT":
            continue
        for offset, part in enumerate(tok.text.splitlines()):
            result.append((tok.line + offset, part))
    return result
