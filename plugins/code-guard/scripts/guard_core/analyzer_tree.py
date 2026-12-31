"""Tree-sitter adapters. Keep native packages lazy for legacy languages."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from importlib import import_module

from .models import FileAnalysis, FunctionMetric
from .tree_rules import field, inspect_node, text

FUNCTIONS = {
    "rust": {"function_item", "closure_expression"},
    "swift": {"function_declaration", "init_declaration", "deinit_declaration", "lambda_literal"},
    "javascript": {"function_declaration", "function_expression", "arrow_function",
                   "method_definition", "generator_function", "generator_function_declaration"},
}
SCOPES = {"class_declaration", "impl_item", "trait_item", "mod_item", "protocol_declaration"}
BRANCHES = {
    "if_statement", "if_expression", "guard_statement", "while_statement", "while_expression",
    "for_statement", "for_in_statement", "for_expression", "loop_expression", "do_statement",
    "repeat_while_statement", "catch_clause", "catch_block", "ternary_expression",
    "match_expression", "switch_statement",
}
ARMS = {"switch_case", "switch_entry", "match_arm"}


class MissingGrammar(RuntimeError):
    """The optional parser environment is incomplete."""


@lru_cache(maxsize=3)
def parser_for(language):
    try:
        from tree_sitter import Language, Parser
        grammar = import_module("tree_sitter_" + language)
        return Parser(Language(grammar.language()))
    except (ImportError, ValueError, TypeError, OSError) as exc:
        raise MissingGrammar(
            f"{language} 解析器不可用，请在插件虚拟环境中安装 requirements.txt：{exc}"
        ) from exc


def _walk(root, stop_at=()):
    stack = [(root, 0)]
    while stack:
        node, depth = stack.pop()
        yield node, depth
        if node != root and node.type in stop_at:
            continue
        inner = depth + int(node.type in BRANCHES)
        stack.extend((child, inner) for child in reversed(node.named_children))


def _name(node):
    if node.type == "impl_item":
        return text(field(node, "type"))
    if node.type in {"init_declaration", "deinit_declaration"}:
        return node.type.split("_")[0]
    name = field(node, "name")
    if not name and node.parent and node.parent.type in {
        "variable_declarator", "let_declaration", "property_declaration", "pair", "field_definition"
    }:
        parent = node.parent
        name = field(parent, "name") or field(parent, "pattern") or field(parent, "key") or field(parent, "property")
    return text(name) or "<closure>"


def _qualname(node, functions, counts):
    names = [_name(node)]
    parent = node.parent
    while parent:
        if parent.type in SCOPES or parent.type in functions:
            names.append(_name(parent))
        parent = parent.parent
    key = ".".join(reversed(names))
    counts[key] += 1
    return key if counts[key] == 1 else f"{key}#{counts[key]}"


def _parameters(node):
    if node.type == "lambda_literal":
        signature = field(node, "type")
        return sum(c.type == "lambda_parameter" for c, _ in _walk(signature)) if signature else 0
    params = field(node, "parameters")
    if params:
        return sum(not c.is_extra and c.type not in {"self_parameter", "attribute_item"}
                   for c in params.named_children)
    if field(node, "parameter"):
        return 1
    return sum(c.type in {"parameter", "lambda_parameter"}
               for c in node.named_children)


def _boolean_count(node):
    if node.type not in {"binary_expression", "conjunction_expression", "disjunction_expression",
                         "logical_expression", "infix_expression"}:
        return 0
    return sum(c.type in {"&&", "||"} or
               (c.type == "custom_operator" and text(c) in {"&&", "||"}) for c in node.children)


def _data_match(node):
    if node.type != "match_expression":
        return False
    block = field(node, "body")
    if not block:
        return False
    arms = [arm for arm in block.named_children if arm.type == "match_arm"]
    return bool(arms) and all(_constant_arm(arm) for arm in arms)


def _constant_arm(arm):
    pattern, value = field(arm, "pattern"), field(arm, "value")
    if not pattern or field(pattern, "condition") or not value:
        return False
    return value.type.endswith("_literal") or value.type in {"identifier", "scoped_identifier"}


def _condition_ops(node, functions):
    conditions = node.children_by_field_name("condition")
    return sum(_boolean_count(n) for cond in conditions for n, _ in _walk(cond, functions))


def _complexity(node, functions):
    cyclomatic, cognitive, nesting, max_ops = 1, 0, 0, 0
    mappings = set()
    for child, depth in _walk(node, functions):
        if _data_match(child):
            mappings.add(field(child, "body"))
            cyclomatic += 1
        if child.type in BRANCHES:
            nesting = max(nesting, depth + 1)
            cognitive += 1 + depth
            cyclomatic += int(child.type not in {"match_expression", "switch_statement"})
            max_ops = max(max_ops, _condition_ops(child, functions))
        elif child.type in ARMS and child.parent not in mappings:
            cyclomatic += int(not any(c.type == "default_keyword" for c in child.named_children))
        else:
            ops = _boolean_count(child)
            cognitive += ops
            cyclomatic += ops
    return cyclomatic, cognitive, nesting, max_ops


def _code_lines(root):
    lines = set()
    stack = [root]
    while stack:
        node = stack.pop()
        if node.is_extra or "comment" in node.type:
            continue
        if node.child_count:
            stack.extend(node.children)
        else:
            lines.update(range(node.start_point.row, node.end_point.row + 1))
    return lines


def _record_parse_issue(result, root):
    errors = [n for n, _ in _walk(root) if n.is_error or n.is_missing]
    line = errors[0].start_point.row + 1 if errors else 1
    result.parse_error = f"Tree-sitter 未完整解析 {result.language}，请核查第 {line} 行"
    # Swift's grammar rejects C function metatypes that swiftc accepts.
    if result.language == "swift" and errors and all(
        n.is_error and "".join(text(n).split()).startswith("@convention(c)") and "->" in text(n)
        for n in errors
    ):
        result.partial_parse = True


@dataclass(frozen=True)
class TreePolicy:
    allow_debug: bool
    test_file: bool
    overrides: dict


def analyze_tree(path, source, language, policy, *, observe=None):
    root = parser_for(language).parse(source.encode("utf-8")).root_node
    lines = _code_lines(root)
    result = FileAnalysis(path, language, len(source.splitlines()), len(lines))
    functions = FUNCTIONS[language]
    counts = Counter()
    declarations = []
    if root.has_error:
        _record_parse_issue(result, root)
    for node, _ in _walk(root):
        inspect_node(result, node, policy.allow_debug, policy.test_file, policy.overrides)
        if node.type not in functions:
            continue
        if observe:
            declarations.append(node)
        start, end = node.start_point.row + 1, node.end_point.row + 1
        cc, cognitive, depth, ops = _complexity(node, functions)
        result.functions.append(FunctionMetric(
            _name(node), _qualname(node, functions, counts), start, end,
            sum(i in lines for i in range(start - 1, end)), cc, cognitive,
            depth, _parameters(node), ops
        ))
    if observe:
        observe(result, source, declarations)
    return result
