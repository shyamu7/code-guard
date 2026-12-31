"""Extract direct calls without interpreting source or resolving arbitrary receivers."""
import ast
from collections import Counter, defaultdict

from .analyzer_tree import FUNCTIONS, _name, _walk, parser_for
from .brace_lexer import tokenize_brace
from .brace_parser import build_pair_map, function_ranges
from .runner import detect_language
from .tree_rules import text


def _python_calls(body):
    stack = list(body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                yield node.func.id
            elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                yield f"{node.func.value.id}.{node.func.attr}"
        stack.extend(ast.iter_child_nodes(node))


def _python(source):
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            parameters = {arg.arg for arg in ast.iter_child_nodes(node.args) if isinstance(arg, ast.arg)}
            calls = (name for name in _python_calls(node.body) if name not in parameters)
            yield node.name, node.lineno, calls


def _tree(source, language):
    root = parser_for(language).parse(source.encode()).root_node
    kinds = FUNCTIONS[language]
    for node, _ in _walk(root):
        if node.type not in kinds:
            continue
        body = node.child_by_field_name("body")
        if body is None or body.type in kinds:
            continue
        calls = (text(child.named_children[0]) for child, _ in _walk(body, kinds)
                 if child.type == "call_expression" and child.named_child_count)
        yield _name(node), node.start_point.row + 1, calls


def _brace_calls(code, start, end, nested):
    i = start
    while i < end:
        if i in nested:
            i = nested[i] + 1
            continue
        if code[i].kind == "IDENT" and code[i + 1].text == "(":
            if code[i - 1].text == "." and code[i - 2].text == "this":
                yield "this." + code[i].text
            elif code[i - 1].text not in {".", "?.", "new", "::"}:
                yield code[i].text
        i += 1


def _brace(source, language, tsx):
    tokens = tokenize_brace(source, language, is_tsx=tsx)
    code = [token for token in tokens if token.kind != "COMMENT"]
    functions = function_ranges(code, build_pair_map(code), language)
    nested = {fn.header_idx: fn.body_close_idx for fn in functions}
    for fn in functions:
        calls = _brace_calls(code, fn.body_open_idx + 1, fn.body_close_idx, nested)
        yield fn.name, code[fn.header_idx].line, calls


def _bodies(path, source, language):
    if language == "python":
        return _python(source)
    if language in FUNCTIONS:
        return _tree(source, language)
    return _brace(source, language, path.suffix.lower() == ".tsx")


def _candidates(owner, language, call):
    scope = owner.rpartition(".")[0]
    if call.startswith(("self.", "cls.", "this.", "Self::")):
        member = call.replace("::", ".").partition(".")[2]
        if scope and member.isidentifier():
            yield f"{scope}.{member}"
    elif call.isidentifier():
        yield f"{owner}.{call}"
        if scope and language in {"java", "swift"}:
            yield f"{scope}.{call}"
        yield call


def _targets(owner, language, calls, unique):
    for call in calls:
        matches = unique.intersection(_candidates(owner, language, call))
        if len(matches) == 1 and owner not in matches:
            yield from matches


def direct_calls(path, rows):
    """Map qualified names to same-file candidates. Skip overloaded names."""
    language = detect_language(str(path))
    locations = defaultdict(list)
    counts = Counter()
    for row in rows:
        name = row["qualname"]
        locations[row["name"], row["start_line"]].append(name)
        counts[name.split("#")[0].split("(")[0]] += 1
    unique = {names[0] for names in locations.values() if len(names) == 1 and counts[names[0]] == 1}
    edges = {}
    source = path.read_text(encoding="utf-8", errors="replace")
    for name, line, calls in _bodies(path, source, language):
        owners = locations[name, line]
        if owners and owners[0] in unique:
            owner = owners[0]
            edges[owner] = set(_targets(owner, language, calls, unique))
    return edges
