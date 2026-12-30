---
name: onboard
description: "为 Rust、Swift、JavaScript、Python、TypeScript、Java 仓库设计或实施 Code Guard 接入，配置排除目录、导入边界与 TypeScript 别名。"
---

# 仓库接入

先按[运行环境](../runtime.md)选择 GUARD_PYTHON。

1. 从本文件所在目录向上两级得到插件目录 PLUGIN。确认目标仓库、项目指令、现有配置与生成目录。仅咨询时给出建议和配置示例，不写文件。
2. 已授权接入且缺少配置时，在目标仓库根目录执行 `"$GUARD_PYTHON" -B "$PLUGIN/scripts/code_guard.py" init --repo .`。已有配置按需增量编辑，保留自定义规则，不使用强制覆盖。
3. 先阅读[规则配置与预设](../../references/policy.md)，不自动套用预设、放宽门槛或写入局部豁免。对照[默认配置](../../scripts/guard_core/templates/code-guard.yml)、[Rust](../../examples/rust.yml)、[Swift](../../examples/swift.yml)、[油猴脚本](../../examples/userscript.yml)示例和真实依赖关系设置 exclude_globs、deny_imports 和 ts_aliases。不要凭目录名虚构分层。用[热点审计](../audit/SKILL.md)确认扫描范围，再按[增量检查](../check/SKILL.md)验证。
4. [项目指令模板](../../references/agents-md-template.md)与[提交钩子](../../scripts/guard_core/templates/pre-commit.sh)均为可选项。修改指令、安装钩子或接入 CI 需有相应授权。不要覆盖既有钩子或写死插件缓存版本路径。按[钩子说明](../../references/hooks.md)区分 Codex 和 Git 两条接入路径，先用 [Doctor](../doctor/SKILL.md) 核实状态。
5. 汇报修改文件、验证范围、跳过项及未启用的集成。
