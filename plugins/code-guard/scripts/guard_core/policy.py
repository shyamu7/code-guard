"""Canonical rule names, opt-in presets and strict repository policies."""
from __future__ import annotations

from dataclasses import replace

LANGUAGE_RULES = {
    "rust": {"rust-unwrap", "rust-expect", "rust-panic", "rust-dbg", "rust-unsafe"},
    "swift": {"swift-force-try", "swift-force-cast", "swift-force-unwrap", "partial-parse"},
    "javascript": {"js-eval", "js-console", "js-empty-promise-catch"},
    "typescript": {"ts-explicit-any", "ts-no-var", "ts-empty-promise-catch"},
    "python": {"py-bare-except", "py-mutable-default", "py-star-import"},
    "java": {"java-illegal-import", "java-unbounded-executor", "java-uppercase-year"},
}
METRICS = {"param-count", "cyclomatic-complexity", "cognitive-complexity", "max-nesting",
           "function-ncss", "bool-expression-complexity", "file-length"}
SHARED = METRICS | {"debug-residue", "empty-catch", "syntax-error", "hardcoded-secret",
                    "unjustified-escape-hatch", "circular-import", "layer-boundary",
                    "diff-too-large", "duplicate-block"}
ALL = SHARED.union(*LANGUAGE_RULES.values())
PROJECT_ONLY = {"diff-too-large", "duplicate-block"}
NONLOCAL = PROJECT_ONLY | {"file-length", "circular-import", "partial-parse", "syntax-error"}
PRESETS = {
    "default": {},
    "performance": {"rust-dbg": "error"},
    "desktop": {"swift-force-cast": "error"},
    "userscript": {"js-eval": "error"},
    "backend": {},
}
PAIRS = (("cognitive_warn", "cognitive_max"), ("file_lines_warn", "file_lines_max"),
         ("duplicate_warn_lines", "duplicate_error_lines"))


def canonical(rule):
    name = rule.split(":", 1)[0]
    return name.removesuffix("-warn").removesuffix("-ratchet")


def _keys(mapping, allowed, location):
    if not isinstance(mapping, dict):
        raise ValueError(f"{location} 必须是映射")
    for key in mapping:
        if key not in allowed:
            raise ValueError(f"{location} 未知或不适用的配置项 {key}")


def _levels(raw, language=None):
    valid = ALL if language is None else (SHARED | LANGUAGE_RULES[language]) - PROJECT_ONLY
    _keys(raw, valid, f"{language or 'project'}.rules")
    for key, level in raw.items():
        if level not in ("warning", "error", "off"):
            raise ValueError(f"rules.{key} 只支持 error、warning、off")


def _thresholds(raw, base, language=None):
    keys = set(vars(base))
    if language:
        keys -= {"diff_lines_warn", "duplicate_warn_lines", "duplicate_error_lines"}
    _keys(raw, keys, f"{language or 'project'}.thresholds")
    for key, value in raw.items():
        if type(value) is not int or value < 1:
            raise ValueError(f"thresholds.{key} 必须为正整数")
    merged = replace(base, **raw)
    for warn, limit in PAIRS:
        if getattr(merged, warn) > getattr(merged, limit):
            raise ValueError(f"{language or 'project'} 的 {warn} 不能超过 {limit}")
    return merged


def _legacy_options(raw):
    for key in ("check_tests", "ratchet"):
        if key in raw and type(raw[key]) is not bool:
            raise ValueError(f"{key} 必须为 true 或 false")
    for key in ("exclude_globs", "test_globs", "allow_debug_globs", "java_illegal_imports"):
        value = raw.get(key, [])
        if not isinstance(value, list) or any(not isinstance(s, str) or not s.strip() for s in value):
            raise ValueError(f"{key} 必须为非空字符串组成的列表")
    _architecture_options(raw)


def _architecture_options(raw):
    aliases = raw.get("ts_aliases", {})
    if not isinstance(aliases, dict) or not all(isinstance(v, str) for v in aliases.values()):
        raise ValueError("ts_aliases 必须为路径映射")
    layers = raw.get("deny_imports", [])
    if not isinstance(layers, list):
        raise ValueError("deny_imports 必须为列表")
    names = set()
    for layer in layers:
        _keys(layer, {"name", "from", "to", "reason"}, "deny_imports")
        if not layer.get("from") or not layer.get("to") or not all(isinstance(v, str) for v in layer.values()):
            raise ValueError("deny_imports 需要 from、to 和字符串字段")
        name = layer.get("name", f"{layer['from']}->{layer['to']}")
        if not name.strip() or name in names:
            raise ValueError("deny_imports 规则名不能为空或重复")
        names.add(name)


def validate(raw, defaults):
    _keys(raw, vars(defaults), "project")
    preset = raw.get("preset", "default")
    if not isinstance(preset, str) or preset not in PRESETS:
        raise ValueError("preset 仅支持 " + ", ".join(PRESETS))
    _legacy_options(raw)
    _levels(raw.get("rules", {}))
    base = _thresholds(raw.get("thresholds", {}), defaults.thresholds)
    languages = raw.get("languages", {})
    _keys(languages, LANGUAGE_RULES, "languages")
    for name, options in languages.items():
        _keys(options, {"rules", "thresholds"}, name)
        _levels(options.get("rules", {}), name)
        _thresholds(options.get("thresholds", {}), base, name)
    return base


def effective(config, language):
    options = config.languages.get(language)
    if not options:
        return config
    return replace(config, thresholds=replace(config.thresholds, **options.get("thresholds", {})),
                   rules={**config.rules, **options.get("rules", {})})


def severity(config, finding):
    key = canonical(finding.rule)
    return config.rules.get(key, PRESETS[config.preset].get(key, finding.severity))


EXPLANATIONS = {
    "cyclomatic-complexity": "分支路径过多，先分离独立决策，保留有依据的热路径。",
    "cognitive-complexity": "嵌套和控制流增加理解成本，优先提前返回。",
    "max-nesting": "控制流嵌套过深，优先处理边界条件。",
    "function-ncss": "函数有效行数偏多，按职责划分，避免机械切割。",
    "param-count": "参数过多，确认是否有可以独立建模的概念。",
    "bool-expression-complexity": "单个条件包含过多布尔运算，给判断条件命名。",
    "file-length": "文件过长，检查是否混合了多个职责。",
    "empty-catch": "异常分支缺少处理，明确恢复方式或继续传播。",
    "debug-residue": "调试调用可能遗留在正式代码中。",
    "syntax-error": "解析失败，先通过原生编译器或解释器核实。",
    "partial-parse": "已知语法兼容性问题，结果可能不完整。",
    "hardcoded-secret": "疑似敏感字面量。检查来源，避免在报告中展示原文。",
    "unjustified-escape-hatch": "抑制检查时应限定规则并附理由。",
    "circular-import": "新增依赖环，检查公共抽象的归属。",
    "layer-boundary": "导入方向违反 deny_imports 约定。",
    "diff-too-large": "变更范围较大，考虑按独立任务拆分。",
    "duplicate-block": "新增重复代码块，核对是否应共享实现。",
    "rust-unwrap": "unwrap 可能触发 panic。复核非空或成功前提。",
    "rust-expect": "expect 仍可能触发 panic。检查错误传播策略。",
    "rust-unsafe": "复核 unsafe 的安全不变量。紧邻的 SAFETY 说明只表示已记录依据。",
    "rust-panic": "显式 panic，确认失败路径是否可恢复。",
    "rust-dbg": "dbg! 会输出调试信息，检查是否属于工具代码。",
    "swift-force-unwrap": "解包 nil 会失败，考虑可选绑定。",
    "swift-force-try": "try! 在抛错时失败，核实是否应传播错误。",
    "swift-force-cast": "as! 在类型不符时失败，考虑条件转换。",
    "js-console": "检查 console 日志是否应在生产环境保留。",
    "js-eval": "动态求值需检查输入来源和执行必要性。",
    "js-empty-promise-catch": "空拒绝处理器可能掩盖异步错误。",
    "ts-explicit-any": "显式 any 会丢失类型检查，考虑 unknown 或泛型。",
    "ts-no-var": "var 具有函数作用域，优先使用块级声明。",
    "ts-empty-promise-catch": "空拒绝处理器可能掩盖异步错误。",
    "py-mutable-default": "默认可变对象会跨调用共享，考虑在函数内初始化。",
    "py-bare-except": "裸 except 可能捕获退出和中断信号。",
    "py-star-import": "星号导入使名称来源不明确。",
    "java-illegal-import": "该导入命中项目依赖限制。",
    "java-unbounded-executor": "检查执行器队列容量、线程上限和拒绝策略。",
    "java-uppercase-year": "日期模式 YYYY 表示周年份，核实是否需要日历年。",
}


def explain(config, rule):
    key = canonical(rule)
    if key not in ALL:
        raise ValueError(f"未知规则 {key}")
    overrides = {name: options["rules"][key] for name, options in config.languages.items()
                 if key in options.get("rules", {})}
    return dict(rule=key, explanation=EXPLANATIONS[key], preset=config.preset,
                level=config.rules.get(key, PRESETS[config.preset].get(key, "builtin")), languages=overrides,
                explicit=key in config.rules,
                local_waiver=key not in NONLOCAL)
