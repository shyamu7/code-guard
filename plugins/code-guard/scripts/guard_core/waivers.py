"""Match a single local finding to a reasoned, standalone comment pair."""
from __future__ import annotations

from dataclasses import replace
import re

from .analyzer_tree import FUNCTIONS, _walk, parser_for
from .common_checks import SECRET_PATTERNS, _extract_comments_by_line
from .models import Violation
from .policy import LANGUAGE_RULES, NONLOCAL, SHARED, canonical, effective, severity


def _line_comments(analysis, source):
    if analysis.language in FUNCTIONS:
        root = parser_for(analysis.language).parse(source.encode()).root_node
        return {node.start_point.row + 1: node.text.decode().strip()
                for node, _ in _walk(root) if node.type in {"line_comment", "comment"}}
    return dict(_extract_comments_by_line(analysis.path, analysis.language, source))


def _reason(comment, marker):
    match = re.fullmatch(marker + r"\s*reason:\s*(\S.*)", comment)
    if not match:
        return ""
    value = match[1]
    key = "".join(c for c in value.casefold() if c.isalnum())
    if not any(c.isalpha() for c in key) or key in {
        "todo", "fixme", "na", "none", "tbd", "placeholder", "xxx", "待补充", "待定", "无", "暂无",
    }:
        return ""
    if any(pattern.search(value) for _, pattern in SECRET_PATTERNS):
        return "[敏感内容已隐藏]"
    return "".join(c for c in value if c.isprintable())[:240]


def _directive(comments, number, lines, language):
    marker = "#" if language == "python" else "//"
    line = lines[number - 1].strip()
    if comments[number].strip() != line or not line.startswith(marker):
        return None
    body = line[len(marker):].strip()
    if not body.startswith("code-guard:"):
        return None
    match = re.fullmatch(r"code-guard:\s*allow\s+([a-z-]+)", body)
    if not match or match[1] not in (SHARED | LANGUAGE_RULES[language]) - NONLOCAL:
        return ""
    reason = comments.get(number + 1, "").strip()
    detail = _reason(reason, marker)
    if not detail or number + 1 >= len(lines) or lines[number].strip() != reason:
        return ""
    target = lines[number + 1].strip()
    return (match[1], detail) if target and not target.startswith((marker, "/*")) else ""


def _waivers(ctx, report):
    allowed = {}
    for path, analysis in ctx.current_analyses.items():
        source = ctx.current_sources[path]
        if "code-guard:" not in source:
            continue
        comments = _line_comments(analysis, source)
        lines = source.splitlines()
        touched = ctx.scope.added_lines.get(path)
        for number in comments:
            rule = _directive(comments, number, lines, analysis.language)
            if rule:
                allowed[path, number + 2, rule[0]] = rule[1]
            elif rule == "" and (touched is None or touched.intersection(range(number, number + 3))):
                report.violations.append(Violation(
                    "invalid-waiver", "error", path, number,
                    "局部豁免缺少适用规则、理由或紧邻的目标。",
                    "使用两行独立注释 code-guard: allow 规则名 与 reason: 具体依据。",
                ))
    return allowed


def apply_policy(ctx, report):
    allowed = _waivers(ctx, report)
    configs = {path: effective(ctx.config, analysis.language)
               for path, analysis in ctx.current_analyses.items()}
    kept = []
    waived = []
    for hit in report.violations:
        key = hit.file, hit.line, canonical(hit.rule)
        level = severity(configs.get(hit.file, ctx.config), hit)
        if level == "off":
            continue
        if key in allowed:
            waived.append(dict(file=hit.file, line=hit.line, rule=hit.rule, reason=allowed.pop(key)))
            continue
        kept.append(replace(hit, severity=level))
    report.stats.update(waived=len(waived), waivers=waived, preset=ctx.config.preset)
    report.violations = kept
