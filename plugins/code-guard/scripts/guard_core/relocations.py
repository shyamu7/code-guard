"""Conservative one-to-one function matches across paths and names."""
import ast
from collections import Counter
from copy import copy
import hashlib
import json

from .analyzer_tree import FUNCTIONS


def _python(tree):
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        match node.body:
            case [ast.Pass()] | [ast.Expr(value=ast.Constant())]:
                continue
        anonymous = copy(node)
        anonymous.name = ""
        yield node.name, node.lineno, ast.dump(anonymous)


def _tree(source, nodes, functions):
    data = source.encode()
    for node, fn in zip(nodes, functions, strict=True):
        if fn.name == "<closure>":
            continue
        body = node.child_by_field_name("body")
        if body is None or body.text.strip() == b"{}":
            continue
        name = node.child_by_field_name("name")
        if name is None:
            parts = [node.text.decode()]
        else:
            parts = [data[node.start_byte:name.start_byte].decode(),
                     data[name.end_byte:node.end_byte].decode()]
        yield fn.name, fn.start_line, parts


def _brace(source, code, ranges):
    for fn in ranges:
        header = code[fn.header_idx:fn.param_open_idx]
        names = [t for t in header if t.kind == "IDENT" and t.text == fn.name]
        if len(names) != 1 or fn.body_close_idx <= fn.body_open_idx + 1:
            continue
        first, last = code[fn.header_idx], code[fn.body_close_idx]
        yield fn.name, first.line, [source[first.start:names[0].start], source[names[0].end:last.end]]


def _declarations(analysis, source, parsed):
    if analysis.language == "python":
        return _python(parsed)
    if analysis.language in FUNCTIONS:
        return _tree(source, parsed, analysis.functions)
    return _brace(source, *parsed)


def fingerprints(analysis, source, parsed):
    if analysis.parse_error or not analysis.functions:
        return {}
    result = {}
    for name, line, parts in _declarations(analysis, source, parsed):
        if name == "<closure>":
            continue
        key = (analysis.path, name, line)
        payload = json.dumps([analysis.language, parts]).encode()
        result[key] = None if key in result else hashlib.sha256(payload).hexdigest()
    return result


def _eligible(rows, counts):
    for row in rows:
        key = row.get("fingerprint")
        name = row["qualname"]
        if key and counts[key] == 1 and "<closure>" not in name and "#" not in name:
            yield key, row


def _unique(snapshot, rows):
    functions = snapshot["functions"]
    counts = Counter(r.get("fingerprint") for r in functions)
    names = Counter((r["file"], r["qualname"].split("#")[0].split("(")[0]) for r in functions)
    return {key: row for key, row in _eligible(rows, counts)
            if names[row["file"], row["qualname"]] == 1}


def _location(row):
    return dict(file=row["file"], line=row["start_line"], name=row["qualname"])


def match_relocations(saved, current, added, removed):
    if saved["incomplete"] or current["incomplete"]:
        return [], added, removed
    old = _unique(saved, removed)
    new = _unique(current, added)
    paired = old.keys() & new.keys()
    matches = []
    for key in sorted(paired, key=lambda k: (new[k]["file"], new[k]["start_line"])):
        before, after = _location(old[key]), _location(new[key])
        moved = before["file"] != after["file"]
        renamed = before["name"] != after["name"]
        kind = "moved-and-renamed" if moved and renamed else "moved" if moved else "renamed"
        matches.append(dict(kind=kind, before=before, after=after))
    return (matches, [r for r in added if r.get("fingerprint") not in paired],
            [r for r in removed if r.get("fingerprint") not in paired])
