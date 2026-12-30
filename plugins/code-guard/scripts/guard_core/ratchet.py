"""New-vs-Legacy comparator implementing strict new-code redlines + legacy Ratchet."""

from __future__ import annotations

from dataclasses import dataclass

from .config import GuardConfig
from .models import FileAnalysis, FunctionMetric, Violation


@dataclass(frozen=True)
class _MetricSpec:
    rule: str
    label: str
    attr: str
    error_limit: int
    warn_limit: int | None
    suggestion: str


def evaluate_file_change(
    current: FileAnalysis,
    base: FileAnalysis | None,
    added_lines: set[int] | None,
    config: GuardConfig,
) -> list[Violation]:
    """Evaluate file length, touched function metrics, and added-line violations."""
    violations: list[Violation] = []
    if current.partial_parse:
        violations.append(Violation(
            "partial-parse", "warning", current.path, 1, current.parse_error,
            "当前语法可能超出解析器支持范围，请用 Swift 编译器复核。",
        ))
    elif current.parse_error:
        violations.append(
            Violation(
                rule="syntax-error",
                severity="error",
                file=current.path,
                line=1,
                message=current.parse_error,
                suggestion="先修复语法错误，再重新运行 code-guard。",
            )
        )
        return violations

    violations.extend(_evaluate_file_length(current, base, config))
    violations.extend(_evaluate_functions(current, base, added_lines, config))
    violations.extend(_filter_line_violations(current, added_lines))
    return violations


def _evaluate_file_length(
    current: FileAnalysis, base: FileAnalysis | None, config: GuardConfig
) -> list[Violation]:
    t = config.thresholds
    if base is not None and config.ratchet and base.total_lines > t.file_lines_max:
        if current.total_lines > base.total_lines:
            return [
                Violation(
                    rule="file-length-ratchet",
                    severity="error",
                    file=current.path,
                    line=1,
                    message=(
                        f"存量超大文件净增行数：{base.total_lines} -> {current.total_lines} 行"
                        f"（上限 {t.file_lines_max} 行，棘轮模式禁止继续变大）"
                    ),
                    suggestion="将本次新增的逻辑或子组件拆到独立文件，避免继续膨胀巨型文件。",
                )
            ]
        return []

    if current.total_lines > t.file_lines_max:
        return [
            Violation(
                rule="file-length",
                severity="error",
                file=current.path,
                line=1,
                message=f"单文件总行数 {current.total_lines} 超过红线上限 {t.file_lines_max} 行",
                suggestion="按业务职责或子模块拆分文件（推荐单文件保持在 800 行以内）。",
            )
        ]
    if current.total_lines > t.file_lines_warn:
        return [
            Violation(
                rule="file-length-warn",
                severity="warning",
                file=current.path,
                line=1,
                message=(
                    f"单文件总行数 {current.total_lines} 已超过预警线 {t.file_lines_warn} 行"
                    f"（红线 {t.file_lines_max} 行）"
                ),
                suggestion="后续新增逻辑建议拆到独立模块或辅助文件，防止接近 1500 行红线。",
            )
        ]
    return []


def _evaluate_functions(
    current: FileAnalysis,
    base: FileAnalysis | None,
    added_lines: set[int] | None,
    config: GuardConfig,
) -> list[Violation]:
    specs = _build_metric_specs(config)
    base_map = _index_base_functions(base)
    violations: list[Violation] = []
    for func in current.functions:
        if added_lines is not None and not _function_touched(func, added_lines):
            continue
        base_func = base_map.get(func.qualname)
        for spec in specs:
            hit = _check_single_metric(current.path, func, base_func, spec, config.ratchet)
            if hit is not None:
                violations.append(hit)
    return violations


def _build_metric_specs(config: GuardConfig) -> tuple[_MetricSpec, ...]:
    t = config.thresholds
    return (
        _MetricSpec(
            rule="cyclomatic-complexity",
            label="圈复杂度",
            attr="cyclomatic",
            error_limit=t.cyclomatic_max,
            warn_limit=None,
            suggestion="优先用早 return 拍平分支、用策略映射表代替长 if-else，或按业务含义提取私有函数（禁止机械拆成 step1/step2）。",
        ),
        _MetricSpec(
            rule="cognitive-complexity",
            label="认知复杂度",
            attr="cognitive",
            error_limit=t.cognitive_max,
            warn_limit=t.cognitive_warn,
            suggestion="减少深层嵌套与条件跳转，把独立子流程抽成“看名字就懂”的函数，让主路径保持扁平顺畅。",
        ),
        _MetricSpec(
            rule="max-nesting",
            label="最大嵌套深度",
            attr="max_nesting",
            error_limit=t.nesting_max,
            warn_limit=None,
            suggestion="将非法参数与异常分支改为卫语句提前 return/continue，保证主流程靠左对齐。",
        ),
        _MetricSpec(
            rule="function-ncss",
            label="函数有效行数",
            attr="ncss",
            error_limit=t.func_ncss_max,
            warn_limit=None,
            suggestion="按单一职责拆分高内聚子步骤，确保每个拆出函数有清晰输入输出与业务语义。",
        ),
        _MetricSpec(
            rule="param-count",
            label="函数入参个数",
            attr="params",
            error_limit=t.params_max,
            warn_limit=None,
            suggestion="将相关联的多个参数封装为 dataclass / Config / Options 对象，降低调用方传错位风险。",
        ),
        _MetricSpec(
            rule="bool-expression-complexity",
            label="单条布尔条件运算符数",
            attr="max_bool_ops",
            error_limit=t.bool_ops_max,
            warn_limit=None,
            suggestion="把复杂复合判断抽成带业务名称的局部变量或私有判断函数（如 `is_eligible()`）。",
        ),
    )


def _index_base_functions(base: FileAnalysis | None) -> dict[str, FunctionMetric]:
    if base is None:
        return {}
    return {func.qualname: func for func in base.functions}


def _function_touched(func: FunctionMetric, added_lines: set[int]) -> bool:
    return any(func.start_line <= line <= func.end_line for line in added_lines)


def _check_single_metric(
    rel_path: str,
    func: FunctionMetric,
    base_func: FunctionMetric | None,
    spec: _MetricSpec,
    ratchet: bool,
) -> Violation | None:
    curr_val = int(getattr(func, spec.attr))
    base_val = int(getattr(base_func, spec.attr)) if base_func is not None else None

    if base_val is not None and ratchet and base_val > spec.error_limit:
        if curr_val > base_val:
            return Violation(
                rule=f"{spec.rule}-ratchet",
                severity="error",
                file=rel_path,
                line=func.start_line,
                symbol=func.qualname,
                message=(
                    f"存量超标函数 `{func.qualname}()` 的{spec.label}恶化：{base_val} -> {curr_val}"
                    f"（红线 {spec.error_limit}，棘轮模式只许持平或下降）"
                ),
                suggestion=f"不要继续往旧函数堆逻辑，把本次新增逻辑抽成干净的新函数。{spec.suggestion}",
            )
        return None

    if curr_val > spec.error_limit:
        return Violation(
            rule=spec.rule,
            severity="error",
            file=rel_path,
            line=func.start_line,
            symbol=func.qualname,
            message=f"函数 `{func.qualname}()` 的{spec.label}为 {curr_val}，超过红线上限 {spec.error_limit}",
            suggestion=spec.suggestion,
        )

    if spec.warn_limit is not None and curr_val > spec.warn_limit:
        if base_val is not None and ratchet and base_val > spec.warn_limit and curr_val <= base_val:
            return None
        return Violation(
            rule=f"{spec.rule}-warn",
            severity="warning",
            file=rel_path,
            line=func.start_line,
            symbol=func.qualname,
            message=(
                f"函数 `{func.qualname}()` 的{spec.label}为 {curr_val}"
                f"（预警 {spec.warn_limit} / 红线 {spec.error_limit}）"
            ),
            suggestion=spec.suggestion,
        )
    return None


def _filter_line_violations(
    current: FileAnalysis, added_lines: set[int] | None
) -> list[Violation]:
    if added_lines is None:
        return list(current.violations)
    return [v for v in current.violations if v.line in added_lines]
