---
name: check
description: "检查 Rust、Swift、JavaScript、Python、TypeScript、Java 的 Git 增量改动，定位新增复杂度、异常吞噬、重复代码、依赖环和分层违规。适用于改完代码后的验证或只读审查。"
---

# 增量检查

先按[运行环境](../runtime.md)选择 GUARD_PYTHON。

从本文件所在目录向上两级得到插件目录 PLUGIN。进入目标仓库根目录，确认分支、工作区和要比较的基线，再执行：

```sh
"$GUARD_PYTHON" -B "$PLUGIN/scripts/code_guard.py" check --repo .
```

- 工作区有改动时默认对比 HEAD，包含未跟踪源码。审查整个分支时使用已核实的 `--base <共同祖先提交>`，说明是否包含本地改动。无首个提交时用 `--files <相对路径...>` 检查指定文件。
- 仅检查暂存改动用 `--staged`。源码、配置和依赖均来自 Git 索引。不要与 --base、--files、--config 混用。不要自行暂存或还原文件。
- 默认 standard 模式。快速反馈可用 --mode fast，跳过依赖图。跨目录架构检查用 --mode full，仍按增量报告。
- 可加 `--format json`。确认实际覆盖的文件，区分无匹配文件、执行失败、警告和违规。报告基线、文件行号、规则和建议，敏感内容脱敏。
- 用户询问规则时，使用 `check --explain 规则名` 并核对[配置与例外](../../references/policy.md)。说明实际覆盖来源和风险。未经授权不得新增豁免或调整级别。
- 依据[规则说明](../../references/rules-reference.md)和仓库配置判断。新代码按阈值检查，存量超标指标关注是否恶化。只读审查到此结束。
- 已授权修复时，优先提前返回、简化分支或提取有业务含义的函数。禁止机械拆分、放宽阈值或添加无理由的忽略标记。复跑相同范围及相关测试，分开汇报结果。
