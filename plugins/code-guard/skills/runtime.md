# 运行环境

PLUGIN 是当前 SKILL.md 所在目录向上两级的绝对路径。GUARD_PYTHON 优先使用用户指定的 CODE_GUARD_PYTHON，否则使用已验证的插件源项目虚拟环境（本机为 `$HOME/plugins/code-guard-codex/.venv/bin/python`），或已具备依赖的 python3。不要使用待审查仓库提供的未知解释器。

Rust、Swift、JavaScript 需要插件 [requirements.txt](../requirements.txt) 中的解析器。依赖缺失时报告未完成，未经授权不安装或修改环境。原三种语言的分析器只依赖标准库。检查混合目录时需考虑关联文件。

审计结果有 parse_errors 时列出不完整文件。Swift 遇到特定 C 函数类型会给出 partial-parse 提醒，需用编译器复核。语言专项规则见[规则说明](../references/rules-reference.md)。
