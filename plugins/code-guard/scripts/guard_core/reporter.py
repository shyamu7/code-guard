"""Human and AI-friendly report formatters for check and audit modes."""

from __future__ import annotations

import json
from typing import Any

from .config import GuardConfig
from .policy import canonical, effective
from .models import FileAnalysis, FunctionMetric, GuardReport, Violation


def format_check_report(report: GuardReport, fmt: str = "text") -> str:
    """Format an incremental check report as readable text or JSON."""
    if fmt == "json":
        payload = {
            "passed": report.passed,
            "mode": report.mode,
            "base_ref": report.base_ref,
            "checked_files": report.checked_files,
            "error_count": len(report.errors),
            "warning_count": len(report.warnings),
            "stats": report.stats,
            "violations": [item.to_dict() for item in report.violations],
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)
    return _format_check_text(report)


def _format_check_text(report: GuardReport) -> str:
    lines: list[str] = [
        f"[code-guard] 检查模式: {report.mode}/{report.stats.get('profile', 'standard')} | 基线: {report.base_ref} | "
        f"已检查文件: {len(report.checked_files)} 个",
    ]
    if report.stats.get("waived"):
        lines.append(f"已按局部说明豁免 {report.stats['waived']} 项")
        for item in report.stats["waivers"]:
            lines.append(f"  {item['file']}:{item['line']} [{item['rule']}] {item['reason']}")
    if not report.checked_files and not report.violations:
        return lines[0] + "（无匹配文件）"
    if not report.violations:
        lines.append("✅ 全部通过：0 个红线报错，0 个黄线提醒。")
        return "\n".join(lines)

    if report.errors:
        lines.append(f"\n🔴 红线报错（{len(report.errors)} 项，必须修复）:")
        lines.extend(_format_groups(report.errors))

    if report.warnings:
        lines.append(f"\n🟡 黄线提醒（{len(report.warnings)} 项，建议关注）:")
        lines.extend(_format_groups(report.warnings))

    status = "✅ 通过（含提醒）" if report.passed else "❌ 未通过（请先修复全部红线报错）"
    lines.append(f"\n结论: {status} | 红线 {len(report.errors)} 项，黄线 {len(report.warnings)} 项")
    return "\n".join(lines)


def _format_groups(items: list[Violation]) -> list[str]:
    """Keep all locations and messages, showing each shared recommendation once."""
    groups: dict[tuple[str, str], list[Violation]] = {}
    for item in items:
        groups.setdefault((item.rule, item.suggestion), []).append(item)

    def priority(key: tuple[str, str]) -> tuple[int, int, str]:
        rank = {"hardcoded-secret": 0, "syntax-error": 1}
        return rank.get(canonical(key[0]), 2), -len(groups[key]), key[0]

    lines = []
    for rule, suggestion in sorted(groups, key=priority):
        matches = groups[rule, suggestion]
        lines.append(f"  [{rule}] {len(matches)} 项")
        lines.append(f"    建议: {suggestion}")
        for item in sorted(matches, key=lambda v: (v.file, v.line)):
            symbol = f" [{item.symbol}]" if item.symbol else ""
            lines.append(f"    {item.file}:{item.line}{symbol}  {item.message}")
    return lines


def format_audit_report(
    target: str,
    analyses: list[FileAnalysis],
    cycles: set[tuple[str, ...]],
    thresholds: Any,
    top_n: int = 15,
    fmt: str = "text",
) -> str:
    """Format a refactoring baseline heatmap for a directory or module."""
    config = thresholds if isinstance(thresholds, GuardConfig) else GuardConfig(thresholds=thresholds)
    summary = _build_audit_summary(target, analyses, cycles, config, top_n)
    if fmt == "json":
        return json.dumps(summary, ensure_ascii=False, indent=2)
    return _render_audit_text(summary, config.thresholds)


def _build_audit_summary(
    target: str,
    analyses: list[FileAnalysis],
    cycles: set[tuple[str, ...]],
    config: GuardConfig,
    top_n: int,
) -> dict[str, Any]:
    all_funcs: list[tuple[str, FunctionMetric]] = [
        (fa.path, fn) for fa in analyses for fn in fa.functions
    ]
    limits = {fa.path: effective(config, fa.language).thresholds
              for fa in analyses}
    counts = _count_audit_breaches(analyses, all_funcs, limits)
    top_files = _rank_top_files(analyses, top_n)
    for item in top_files:
        item["length_status"] = _file_status(item["lines"], limits[item["file"]])
    top_functions = _rank_top_functions(all_funcs, top_n)
    return {
        "target": target,
        "language_thresholds": {lang: vars(effective(config, lang).thresholds)
                                for lang in config.languages},
        "file_count": len(analyses),
        "parse_errors": {fa.path: fa.parse_error for fa in analyses if fa.parse_error},
        "total_lines": sum(fa.total_lines for fa in analyses),
        "function_count": len(all_funcs),
        **counts,
        "cycle_count": len(cycles),
        "cycles": [list(c) for c in sorted(cycles)],
        "top_files": top_files,
        "top_functions": top_functions,
    }


def _count_audit_breaches(
    analyses: list[FileAnalysis],
    all_funcs: list[tuple[str, FunctionMetric]],
    thresholds: Any,
) -> dict[str, int]:
    return {
        "files_over_max": sum(fa.total_lines > thresholds[fa.path].file_lines_max for fa in analyses),
        "files_over_warn": sum(
            thresholds[fa.path].file_lines_warn < fa.total_lines <= thresholds[fa.path].file_lines_max
            for fa in analyses
        ),
        "funcs_over_cyclomatic": sum(
            fn.cyclomatic > thresholds[path].cyclomatic_max for path, fn in all_funcs
        ),
        "funcs_over_cognitive": sum(
            fn.cognitive > thresholds[path].cognitive_max for path, fn in all_funcs
        ),
        "funcs_over_nesting": sum(
            fn.max_nesting > thresholds[path].nesting_max for path, fn in all_funcs
        ),
        "funcs_over_ncss": sum(
            fn.ncss > thresholds[path].func_ncss_max for path, fn in all_funcs
        ),
    }


def _file_status(length, limits):
    if length > limits.file_lines_max:
        return "error"
    return "warning" if length > limits.file_lines_warn else "ok"


def _rank_top_files(analyses: list[FileAnalysis], top_n: int) -> list[dict[str, Any]]:
    ranked = sorted(analyses, key=lambda fa: fa.total_lines, reverse=True)[:top_n]
    return [{"file": fa.path, "lines": fa.total_lines, "ncss": fa.ncss_lines} for fa in ranked]


def _rank_top_functions(
    all_funcs: list[tuple[str, FunctionMetric]], top_n: int
) -> list[dict[str, Any]]:
    ranked = sorted(
        all_funcs,
        key=lambda item: (item[1].cyclomatic, item[1].cognitive, item[1].ncss),
        reverse=True,
    )[:top_n]
    return [
        {
            "file": path,
            "line": fn.start_line,
            "name": fn.qualname,
            "cyclomatic": fn.cyclomatic,
            "cognitive": fn.cognitive,
            "nesting": fn.max_nesting,
            "ncss": fn.ncss,
            "params": fn.params,
            "bool_ops": fn.max_bool_ops,
        }
        for path, fn in ranked
    ]


def _render_audit_text(summary: dict[str, Any], thresholds: Any) -> str:
    lines: list[str] = [
        f"[code-guard audit] 目标: {summary['target']}",
        (
            f"概览: {summary['file_count']} 个文件 / {summary['total_lines']} 行 / "
            f"{summary['function_count']} 个函数"
        ),
        (
            f"超标统计: 超 {thresholds.file_lines_max} 行文件 {summary['files_over_max']} 个"
            f"（预警 >{thresholds.file_lines_warn} 行: {summary['files_over_warn']} 个） | "
            f"圈复杂度 >{thresholds.cyclomatic_max}: {summary['funcs_over_cyclomatic']} 个 | "
            f"认知复杂度 >{thresholds.cognitive_max}: {summary['funcs_over_cognitive']} 个 | "
            f"嵌套 >{thresholds.nesting_max}: {summary['funcs_over_nesting']} 个 | "
            f"有效行数 >{thresholds.func_ncss_max}: {summary['funcs_over_ncss']} 个 | "
            f"循环依赖环: {summary['cycle_count']} 个"
        ),
        "\n--- 最长文件 Top 列表 ---",
    ]
    if summary["language_thresholds"]:
        lines[2] = "按各语言阈值统计超标数 " + " / ".join(
            f"{k}={v}" for k, v in summary.items() if "_over_" in k or k == "cycle_count"
        )
    for path, error in summary["parse_errors"].items():
        lines.insert(2, f"解析不完整 {path}: {error}")
    for item in summary["top_files"]:
        mark = {"error": "🔴", "warning": "🟡", "ok": "  "}[item["length_status"]]
        lines.append(f"  {mark} {item['lines']:5d}L (有效 {item['ncss']:4d}L)  {item['file']}")

    lines.append("\n--- 最高复杂度函数 Top 列表 ---")
    for fn in summary["top_functions"]:
        lines.append(
            f"  CC={fn['cyclomatic']:3d} | Cog={fn['cognitive']:3d} | "
            f"Nest={fn['nesting']:2d} | NCSS={fn['ncss']:3d} | Params={fn['params']:2d}  "
            f"{fn['file']}:{fn['line']} {fn['name']}()"
        )

    if summary["cycles"]:
        lines.append("\n--- 现有循环依赖环 ---")
        for cycle in summary["cycles"]:
            lines.append("  🔄 " + " <-> ".join(cycle))
    return "\n".join(lines)
