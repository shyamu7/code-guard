---
name: audit
description: "只读分析 Rust、Swift、JavaScript、Python、TypeScript、Java 目录或文件的复杂度、超长函数、文件规模和依赖环，确定重构优先级或比较重构前后指标。"
---

# 重构热点审计

按[各语言有效阈值](../../references/policy.md)解释超标数。指标统计不扣除局部例外，不等同于增量违规数。

先按[运行环境](../runtime.md)选择 GUARD_PYTHON。

从本文件所在目录向上两级得到插件目录 PLUGIN。在目标仓库根目录，将 TARGET 设为用户指定的相对路径，默认用当前源码目录。先核对配置、排除范围和当前版本。

```sh
"$GUARD_PYTHON" -B "$PLUGIN/scripts/code_guard.py" audit "$TARGET" --repo . --top 15
```

需要完整前后对比时使用 [refactor](../refactor/SKILL.md) 的 baseline 和 compare，审计 JSON 仅提供摘要与排名。依据[规则说明](../../references/rules-reference.md)核对最突出的函数与调用关系。给出文件位置、指标、风险及建议，区分历史问题和本次引入的问题。排名截断时不能将榜单长度当作总数。审计成功仅表示报告已生成。目标不存在、超出仓库或没有可分析文件时退出码为 2。报告范围问题，不把空结果解释为通过。

仅在明确要求重构时修改。先确认行为测试基线，再按职责小步简化，保持接口和错误语义。每批执行[增量检查](../check/SKILL.md)及相关测试，最后用相同范围、配置和参数复测，列表比较关键指标与测试结果。
