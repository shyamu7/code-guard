# Runtime / 运行环境

PLUGIN is the absolute directory two levels above the current SKILL.md directory. Resolve GUARD_PYTHON to a trusted interpreter. Prefer an explicit CODE_GUARD_PYTHON, then the user-managed environment at $HOME/.local/share/code-guard/venv/bin/python (Scripts/python.exe on Windows), then a trusted Python 3 on PATH. Never select executables from an untrusted target checkout.

Rust、Swift 和 JavaScript 依赖 [requirements.txt](../requirements.txt) 中的语法解析器。Python、Java 和 TypeScript 分析器使用标准库。缺少依赖时明确报告，未经授权不安装或修改环境。Windows PowerShell 使用 & 调用解释器。CLI 不依赖 Codex 或 pstack。

Review parse_errors or incomplete before interpreting metrics. Verify partial Swift parses with the compiler. See [rules](../references/rules-reference.md).
