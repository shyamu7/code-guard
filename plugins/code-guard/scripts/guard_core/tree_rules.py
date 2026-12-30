"""Language-specific AST checks and static import extraction."""
from __future__ import annotations

from .models import ImportRecord, Violation


def text(node):
    return node.text.decode("utf-8") if node is not None else ""


def field(node, name):
    return node.child_by_field_name(name)


def _rust(node):
    if node.type == "unsafe_block" or (
        node.type == "function_modifiers" and "unsafe" in text(node).split()
    ):
        return "rust-unsafe", "unsafe", "确认安全前提，并记录调用方必须满足的不变量。"
    if node.type == "macro_invocation":
        name = text(field(node, "macro")).split("::")[-1]
        if name in {"panic", "dbg"}:
            return "rust-" + name, name + "!", "确认异常路径或调试输出是否应保留。"
    if node.type == "call_expression":
        callee = field(node, "function")
        if callee and callee.type == "field_expression":
            name = text(field(callee, "field"))
            if name in {"unwrap", "expect"}:
                return "rust-" + name, name, "确认失败是否符合预期，考虑传播错误或显式处理。"
    return None


def _swift(node):
    if node.type == "bang" and node.parent.type == "postfix_expression" and field(node.parent, "target"):
        return "swift-force-unwrap", "!", "确认非空前提，考虑可选绑定。"
    if node.type == "try_operator" and text(node).endswith("!"):
        return "swift-force-try", "try!", "确认调用不会抛错，考虑传播错误。"
    if node.type == "as_operator" and text(node).endswith("!"):
        return "swift-force-cast", "as!", "确认动态类型，考虑条件转换。"
    return None


def _empty_block(body):
    return body and body.type == "statement_block" and all(
        c.type in {"comment", "empty_statement"} for c in body.named_children
    )


def _js_call(node):
    callee = field(node, "function")
    if text(callee) == "eval":
        return "js-eval", "eval", "复核动态执行的必要性和输入来源。"
    if not callee or callee.type != "member_expression":
        return None
    if text(field(callee, "object")) == "console" and text(field(callee, "property")) in {"log", "debug"}:
        return "js-console", "console." + text(field(callee, "property")), "确认是否需要保留调试输出。"
    args = field(node, "arguments")
    if text(field(callee, "property")) == "catch" and args and args.named_child_count:
        handler = next((c for c in args.named_children if not c.is_extra), None)
        if handler and _empty_block(field(handler, "body")):
            return "js-empty-promise-catch", "空 .catch 回调", "处理异常或继续抛出。"
    return None


def _javascript(node):
    if node.type == "debugger_statement":
        return "debug-residue", "debugger", "移除调试断点。"
    if node.type == "call_expression":
        return _js_call(node)
    if node.type == "catch_clause":
        body = field(node, "body")
        if _empty_block(body):
            return "empty-catch", "空 catch", "明确处理、记录或继续抛出异常。"
    return None


RULES = {"rust": _rust, "swift": _swift, "javascript": _javascript}


def _test_item(node):
    while node:
        if node.type in {"function_item", "mod_item"}:
            prev = node.prev_named_sibling
            while prev and prev.type == "attribute_item":
                if "".join(text(prev).split()) in {"#[test]", "#[cfg(test)]", "#[tokio::test]"}:
                    return True
                prev = prev.prev_named_sibling
        node = node.parent
    return False


def _safety_note(node):
    while node and node.parent and node.parent.start_point.row == node.start_point.row:
        if node.prev_named_sibling:
            break
        node = node.parent
    prev = node.prev_named_sibling
    if not prev or prev.type != "line_comment" or prev.start_point.row + 1 != node.start_point.row:
        return False
    note = text(prev).removeprefix("//").strip()
    return note.startswith("SAFETY:") and bool(note[7:].strip())


def _queue_continuation(call):
    assignment = call.parent
    if not assignment or assignment.type != "assignment_expression":
        return False
    result = field(field(call, "function"), "object")
    queue = field(assignment, "left")
    if not result or not queue or result.type != "identifier" or queue.type != "identifier":
        return False
    statement = assignment.parent
    if statement.type != "expression_statement" or text(result) == text(queue):
        return False
    after = statement.next_named_sibling
    return bool(after and after.type == "return_statement" and after.named_child_count == 1
                and text(after.named_child(0)) == text(result))


def _direct_value(statement, value):
    if statement.type == "property_declaration":
        return field(statement, "value") == value
    return statement.type == "control_transfer_statement" and field(statement, "result") == value


def _previous_statement(statement):
    previous = statement.prev_named_sibling
    while previous and previous.type in {"comment", "multiline_comment"}:
        previous = previous.prev_named_sibling
    return previous


def _verified_ax_cast(operator):
    cast = operator.parent
    variable = field(cast, "expr")
    if not variable or variable.type != "simple_identifier" or text(field(cast, "name")) != "AXUIElement":
        return False
    value = cast.parent if cast.parent.type == "tuple_expression" else cast
    statement = value.parent
    if not _direct_value(statement, value):
        return False
    guard = _previous_statement(statement)
    if not guard or guard.type != "guard_statement":
        return False
    conditions = guard.children_by_field_name("condition")
    expected = f"CFGetTypeID({text(variable)})==AXUIElementGetTypeID()"
    return bool(conditions and conditions[-1].type == "equality_expression"
                and "".join(text(conditions[-1]).split()) == expected)


def _intentional(rule, node, allow_debug, test_file):
    if rule == "js-empty-promise-catch":
        return _queue_continuation(node)
    if rule == "swift-force-cast":
        return _verified_ax_cast(node)
    if rule in {"rust-dbg", "js-console"}:
        return allow_debug
    if rule in {"rust-unwrap", "rust-expect"}:
        return test_file or _test_item(node)
    return rule == "rust-unsafe" and _safety_note(node)


def inspect_node(result, node, allow_debug, test_file=False, overrides=()):
    issue = RULES[result.language](node)
    line = node.start_point.row + 1
    if issue and (issue[0] in overrides or not _intentional(issue[0], node, allow_debug, test_file)):
        rule, label, suggestion = issue
        level = "error" if rule in {"empty-catch", "debug-residue", "js-empty-promise-catch"} else "warning"
        result.violations.append(Violation(
            rule, level, result.path, line, f"发现 {label}", suggestion
        ))
    for target in _imports(node, result.language):
        result.imports.append(ImportRecord(target, line))


def _imports(node, language):
    if language == "rust" and node.type == "use_declaration":
        yield from _rust_paths(field(node, "argument"))
    elif language == "swift" and node.type == "import_declaration":
        for child in node.named_children:
            if child.type == "identifier":
                yield text(child)
    elif language == "javascript":
        target = _js_import(node)
        if target and target.type == "string":
            yield text(target)[1:-1]


def _js_import(node):
    if node.type in {"import_statement", "export_statement"}:
        return field(node, "source")
    if node.type == "call_expression" and text(field(node, "function")) in {"require", "import"}:
        args = field(node, "arguments")
        if args and args.named_child_count:
            return args.named_child(0)
    return None


def _rust_paths(node, prefix=""):
    if node is None or node.is_extra:
        return
    if node.type == "scoped_use_list":
        yield from _rust_paths(field(node, "list"), prefix + text(field(node, "path")) + "::")
    elif node.type == "use_list":
        for item in node.named_children:
            yield from _rust_paths(item, prefix)
    elif node.type == "use_as_clause":
        yield prefix + text(field(node, "path"))
    else:
        yield prefix + text(node)
