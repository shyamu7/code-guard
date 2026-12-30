# Code Guard for Codex 0.4.0

参考 pstack-codex 的本地市场布局，四个入口共享检查引擎。独立版 `$code-guard` 与本项目分开维护。运行插件无需安装 pstack。

| 入口 | 请求示例 |
|---|---|
| [$code-guard:check](plugins/code-guard/skills/check/SKILL.md) | 只读检查当前 Rust 改动，列出新增违规及文件行号。 |
| [$code-guard:audit](plugins/code-guard/skills/audit/SKILL.md) | 找出 Swift 的 Sources 里最值得重构的三个函数，说明依据。 |
| [$code-guard:onboard](plugins/code-guard/skills/onboard/SKILL.md) | 根据油猴脚本仓库结构设计分层规则，先给方案。 |
| [$code-guard:doctor](plugins/code-guard/skills/doctor/SKILL.md) | 只读检查本机解析器、配置和钩子状态。 |

## 规则配置

默认无配置运行。可选 [项目预设、语言覆盖与局部豁免](plugins/code-guard/references/policy.md)。0.4.0 统一校验缩进式 YAML 子集和 JSON，升级前用 doctor 检查已有配置。若原先依赖第三方 YAML 解析器的扩展语法，请先转换配置。

```sh
.venv/bin/python -IB plugins/code-guard/scripts/code_guard.py check --explain rust-unsafe --repo "$HOME/project/tetrisbot"
```

## 自动检查

[接入与退出说明](plugins/code-guard/references/hooks.md)涵盖 Codex 回合检查与 Git pre-commit。两者均需单独启用。建议从 warn 模式开始。项目根目录可运行：

```sh
.venv/bin/python -IB plugins/code-guard/scripts/code_guard.py doctor --repo "$HOME/project/tetrisbot"
```

| check 参数 | 范围 | 适用情况 |
|---|---|---|
| --mode fast | 变更文件、触及的函数、增量重复和差异大小，跳过依赖图 | Stop |
| --mode standard | 默认模式，增加相关目录的依赖环和分层检查 | 日常开发、pre-commit |
| --mode full | 扩展依赖图到全仓支持的文件，仍按增量报告 | 跨目录变更 |

完整存量指标使用 audit。check --staged 仅检查暂存内容，不能和 --base、--files、--config 混用。检查命令退出码 0 为没有阻断项，1 为发现错误，2 为参数或环境异常。

## 环境与验证

Python、TypeScript 和 Java 继续使用原分析器。Rust、Swift 和 JavaScript 通过 Tree-sitter 解析。建议使用 Python 3.12 和 Git。首次在项目根目录创建独立环境，已有环境可直接执行最后一行。pytest 只用于验证。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r plugins/code-guard/requirements.txt pytest
bash verify.sh
```

也可用 `uv venv --python 3.12 .venv` 和 `uv pip install --python .venv/bin/python -r plugins/code-guard/requirements.txt pytest`。验证脚本在临时 CODEX_HOME 试装，比对文件，在安装副本中运行测试，并用临时仓库验证三个命令。脚本不会修改日常 Codex 配置。

直接试跑（项目根目录下执行，替换目标仓库和相对目录）：

```sh
.venv/bin/python -B plugins/code-guard/scripts/code_guard.py audit crates --repo "$HOME/project/tetrisbot"
.venv/bin/python -B plugins/code-guard/scripts/code_guard.py check --repo "$HOME/project/tetrisbot"
```

## 安装到日常环境

保留项目源目录和虚拟环境，在项目根目录执行：

```sh
codex plugin marketplace add "$PWD"
codex plugin add code-guard@local-code-guard
```

新会话中选择上表入口。若源目录不在 `~/plugins/code-guard-codex`，请按[运行环境](plugins/code-guard/skills/runtime.md)指定 CODE_GUARD_PYTHON。安装不会迁移全局指令、安装解析器或启用 Git 钩子。更新时同步调整插件清单和 verify.sh 的版本号。

## 覆盖与边界

| 语言 | 文件 | 检查示例和限制 |
|---|---|---|
| Rust | .rs | 函数、impl 方法、闭包、match 分支，提醒 unwrap、expect、panic!、unsafe、dbg!。按常见目录布局解析 crate/self/super 的 use，不展开宏或推断跨 crate 依赖。 |
| Swift | .swift | 方法、初始化器、闭包、guard、switch，提醒强制解包、try! 和 as!。记录模块导入，不推断文件级依赖环或引用循环。 |
| JavaScript | .js、.user.js、.jsx、.mjs、.cjs | 函数、箭头函数、ESM 和字面量 require。检查空 catch、空 Promise 拒绝处理、调试残留和直接 eval。不推断隐式全局变量。 |

详见[规则说明](plugins/code-guard/references/rules-reference.md)。新增语言共用复杂度、增量棘轮、重复块与密钥检查。解析不完整的文件见审计 JSON 的 parse_errors。Swift 的特定 C 函数类型会触发 partial-parse 提醒。检查时缺少必要解析器会退出并返回 2。TypeScript 和 Java 仍采用启发式分析。结果需要结合编译和项目测试判断。
