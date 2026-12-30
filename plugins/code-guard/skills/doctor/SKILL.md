---
name: doctor
description: "诊断 Code Guard 环境、Git pre-commit、Codex Stop Hook、解析器缺失或配置异常。仅排查接入和生效问题，不用于一般代码审查。"
---

# 只读诊断

先按[运行环境](../runtime.md)确定 GUARD_PYTHON 和 PLUGIN，在目标 Git 仓库根目录运行：

```sh
"$GUARD_PYTHON" -IB "$PLUGIN/scripts/code_guard.py" doctor --repo . --format json
```

区分解释器、解析器、配置、Git 钩子和 Codex 事件投递。报告失效项及最小修复建议。未启用的可选功能无需修复。检查 preset 和 config_error，按[配置说明](../../references/policy.md)定位层级和冲突。不能将配置通过等同于规则适合项目。外部钩子不代表已接入，stop_setting 只表示项目设置，不能证明 Codex 信任或实际调用。按需核对当前 Codex 钩子列表和最近运行结果。

不要自行安装依赖、修改项目设置或执行提交。需要接入时参考[接入流程](../onboard/SKILL.md)与[钩子说明](../../references/hooks.md)。
