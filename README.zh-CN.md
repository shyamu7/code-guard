<p align="center">
  <img src="plugins/code-guard/assets/icon.svg" width="104" alt="Code Guard">
</p>
<h1 align="center">Code Guard</h1>
<p align="center">
  <a href="https://github.com/shyamu7/code-guard/releases/latest"><img src="https://img.shields.io/github/v/release/shyamu7/code-guard?style=flat-square&amp;color=7356d9" alt="Release"></a>
  <a href="https://github.com/shyamu7/code-guard/actions/workflows/test.yml"><img src="https://img.shields.io/github/actions/workflow/status/shyamu7/code-guard/test.yml?branch=main&amp;style=flat-square&amp;label=CI" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-283353?style=flat-square" alt="MIT"></a>
  <img src="https://img.shields.io/badge/languages-6-087568?style=flat-square" alt="6 languages">
  <img src="https://img.shields.io/badge/agents-7-335bc0?style=flat-square" alt="7 coding agents">
</p>
<p align="center">
  <strong>在本地检查 Git 改动，发现 AI 重构中可能过度拆分的代码。</strong><br>
  支持七种 AI 编程助手，也可以单独使用命令行。
</p>
<p align="center">
  <a href="#支持平台">支持平台</a> · <a href="#快速安装">快速安装</a> · <a href="#standalone-cli">CLI</a> · <a href="#示例">示例</a> · <a href="README.md">English</a>
</p>

## 圈复杂度从 4 降到 2，代码更好改了吗？

一个运费函数拆成四个后，最大圈复杂度从 4 降到 2。下次要调整免邮门槛，却得沿着调用链追三步才能找到 `step3`。

![运费重构实测。最大圈复杂度从 4 降到 2，决策点仍为 3，函数从 1 个增至 4 个，代码从 8 行增至 20 行。](assets/readme/refactor.svg)

默认增量检查通过了。与重构前的快照对比后，Code Guard 给出 **5 条提醒**。原来的三个决策点一个没少，只是分散到了四个函数里。[复现这次对比](#运费去哪了)

## 支持平台

| 安装指南 | 接入方式 | `block` 模式下发现新增错误 |
|---|---|---|
| [Codex](README.zh-CN.md#install-in-codex) | 内置引擎、五个技能和可选钩子 | 请求再处理一轮 |
| [Claude Code](adapters/claude/README.md) | 插件、一个审查技能和可选钩子 | 请求再处理一轮 |
| [OpenCode 1.x](adapters/opencode/README.md) | 服务端插件 | 空闲时弹出提醒 |
| [Pi](adapters/pi/README.md) | 扩展 | 发送通知 |
| [Oh My Pi](adapters/omp/README.md) | 复用 Pi 通信方式的扩展 | 发送通知 |
| [DeepSeek Harness Web](adapters/dsh/README.md) | Web 配置补丁 | 仅后端警告 |
| [Hermes CLI](adapters/hermes/README.md) | 本地 CLI 插件 | 仅日志警告 |

除 Codex 外，其他平台需要[从适配器所在的同一份源码安装 CLI](INSTALL.md#shared-setup-for-non-codex-adapters)。[查看各平台验证范围](EVIDENCE.md)

## 快速安装

<a id="install-in-codex"></a>

### 在 Codex 中安装

准备好 Git、Python 3.12 和支持插件的 Codex CLI。直接从 GitHub 安装，源码由 Codex 管理。

```sh
codex plugin marketplace add shyamu7/code-guard
codex plugin add code-guard@local-code-guard
```

在项目里新开 Codex 会话，运行 `$code-guard:doctor`。Python、TypeScript 和 Java 只用标准库。Rust、Swift 和 JavaScript 需要额外的解析器，确认后由该技能在专用环境中安装。命令行 `code-guard doctor` 只做诊断。[从本地源码手动安装](INSTALL.md#manual-codex-installation)

使用 **Code Guard 0.9.1**时，可以直接运行 `code-guard compare --base HEAD --target src`，无需事先保存快照。把基线换成 `main` 或 `HEAD~3`，还能覆盖已提交的改动。

开启回合检查后，Code Guard 会对比本轮开始时的函数结构。即使在 block 模式下，拆分和复杂度转移也只提醒。手动 Git 对比显示累计变化，可能包含之前回合的修改。

**改代码前**输入 `$code-guard:refactor 为 src 保存基线快照，等待我修改。` 改完后，在同一会话里让它与刚才的快照对比。

<a id="standalone-cli"></a>

### 独立命令行

确保可以运行 Git，激活 Python 3.12 虚拟环境，在要检查的仓库中执行。

```sh
python -m pip install https://github.com/shyamu7/code-guard/releases/download/v0.9.1/code_guard_cli-0.9.1-py3-none-any.whl
code-guard check
```

[Windows 与源码运行](INSTALL.md#run-from-source) · [升级与钩子维护](plugins/code-guard/references/hooks.md)

## 它怎么判断

![读取 Git 差异，执行检查，人工核对后再次检查。](assets/readme/workflow.svg)

新代码按当前阈值检查。已有函数超过阈值时，增量检查重点看这次有没有让问题继续恶化。要看整个目录的存量热点，用 `audit`。

回合检查**默认关闭**。使用 Codex 时，先审阅并信任插件钩子。在项目中执行 `git config --local codeguard.stop warn` 开启提醒。改为 `block` 时按上表处理，改为 `off` 即可关闭。各平台和关联工作树共享该设置。

系统有 `/usr/bin/jq`、检查已关闭且没有待结束的回合时，Codex 钩子可以跳过 Python 启动。其他情况保留 Python 路径。[本地性能回归测试](evals/README.md#performance-regression-check)。

如需在 Git 提交前检查暂存内容，可在主工作树单独执行 `code-guard install-hook`。共用该钩子目录的工作树都会受影响。启动器需要 POSIX 和 Bash。

<details>
<summary>比较范围、检查模式和退出码</summary>

- 工作区有改动时，默认对比 HEAD。用 `--base <ref>` 指定基线，或用 `--staged` 单独检查索引。后者不能和 `--base`、`--files`、`--config` 混用。
- `check --mode fast` 跳过依赖图，默认的 `standard` 检查附近模块，`full` 将依赖图扩到全仓，仍按增量报告。
- `check` 返回 0 表示没有阻断项，1 表示有错误，2 表示参数、环境或配置异常。先确认实际检查了哪些文件。审计目标不存在或排除后没有可分析文件时，`audit` 返回 2。

</details>

## 六种语言

| 语言 | 文件 | 检查示例和限制 |
|---|---|---|
| Python | .py | 使用 AST 检查可变默认参数、裸 except 和星号导入。 |
| TypeScript | .ts、.tsx | 启发式检查显式 any、var 和空 Promise 拒绝处理，不解析完整类型。 |
| Java | .java | 启发式检查无界线程池和日期格式，不执行编译。 |
| Rust | .rs | 函数、impl 方法、闭包、match 分支，提醒 unwrap、expect、panic!、unsafe、dbg!。按常见目录布局解析 crate/self/super 的 use，不展开宏或推断跨 crate 依赖。 |
| Swift | .swift | 方法、初始化器、闭包、guard、switch，提醒强制解包、try! 和 as!。记录模块导入，不推断文件级依赖环或引用循环。 |
| JavaScript | .js、.user.js、.jsx、.mjs、.cjs | 函数、箭头函数、ESM 和字面量 require。检查空 catch、空 Promise 拒绝处理、调试残留和直接 eval。不推断隐式全局变量。 |

项目无需配置就能运行。想改规则，先对照 [Rust](plugins/code-guard/examples/rust.yml)、[Swift](plugins/code-guard/examples/swift.yml)、[油猴脚本](plugins/code-guard/examples/userscript.yml) 示例，选合适的内容写入项目根目录的 `.code-guard.yml`。用 `code-guard check --explain rust-unsafe` 查看具体规则。

## Codex 技能与命令行

| 我想做什么 | 直接发给 Codex |
|---|---|
| 检查当前改动 | `$code-guard:check 看一下这次 diff，只列出新增问题和所在行，先别改。` |
| 找重构起点 | `$code-guard:audit 找出 src 里最值得重构的三个函数，解释原因。` |
| 看重构有没有用 | `$code-guard:refactor 先保存 src 的基线，等我改完再比较复杂度和函数数量。` |
| 给项目配规则 | `$code-guard:onboard 根据仓库结构建议排除目录和分层规则，先给方案。` |
| 排查没生效的检查 | `$code-guard:doctor 核对解析器、项目配置和 Git 钩子状态。` |

用 `check` 检查改动，`audit` 审查目录，`doctor` 排查环境问题。请将 `src` 换成实际目录。

```sh
code-guard doctor
code-guard check
code-guard audit src --top 5
```

## 示例

### Rust

两行 Rust 代码读取并打印服务端口。如果没有设置 `PORT`，`unwrap()` 会触发 panic。临时调试用的 `dbg!` 也会把端口写到标准错误流。

![默认规则下，rust-dbg 和 rust-unwrap 各提醒一次，0 个错误，退出码 0。](assets/readme/terminal.svg)

默认规则给出两条提醒。使用 [Rust 示例配置](plugins/code-guard/examples/rust.yml) 后，遗留的调试输出会被判为错误。

![Rust 改动。第 2 行用 unwrap 读取 PORT，第 3 行用 dbg! 打印端口。](assets/readme/diff.svg)

```sh
code-guard check --files src/main.rs
```

应用示例配置后，退出码从 0 变为 1。文本报告包含中文说明和稳定的规则 ID。用 `--format json` 查看完整结果。

### 运费去哪了

Code Guard 在这次对比中给出 5 条提醒。三个编号函数各触发一次 `mechanical-split`，另外两条指出函数数量增加、复杂度发生转移。它们不会拦截提交。评审时值得问一句，**新函数的名字能告诉我该去哪里改规则吗？**

对比报告会显示调用路径 `shipping -> step1 -> step2 -> step3`。判断函数拆分和复杂度转移时，Code Guard 只统计每个缩短或复杂度下降的函数，以及它通过同文件调用链到达的新增函数。无关的新增函数不计入。[调用关系判断及局限](plugins/code-guard/references/refactor.md)

<details>
<summary>展开实测代码，自己跑一次对比</summary>

在空的 Git 仓库里创建 `src/shipping.py`，先保存原版。

```python
def shipping(order):
    if order.pickup:
        return 0
    if order.member:
        return 0
    if order.total >= 99:
        return 0
    return 8
```

保存重构前的指标。快照文件名必须是新的。

```sh
code-guard baseline src --output before.code-guard.snapshot.json
```

把文件替换成下面的版本。

```python
def shipping(order):
    return step1(order)


def step1(order):
    if order.pickup:
        return 0
    return step2(order)


def step2(order):
    if order.member:
        return 0
    return step3(order)


def step3(order):
    if order.total >= 99:
        return 0
    return 8
```

```sh
code-guard compare before.code-guard.snapshot.json
```

已用 v0.8.0 复现。图中的行数包含空行。两个版本都未超过默认复杂度阈值。要验证运费是否算对，还得测自提、会员和刚好达到免邮门槛的订单。

</details>

[查看六种语言的案例](cases/README.md)

## 常见问题

**会自动修改我的代码吗？**

`check`、`audit` 和 `compare` 只输出报告。`baseline` 写入快照，`init` 生成配置，钩子管理命令会更改 Git 钩子。

**代码会上传吗？**

CLI 在本地分析。快照包含相对路径、符号和指标，可能泄露项目细节，请勿提交。会话数据由各编程助手按其自身设置处理。

**重构之后函数改名了怎么办？**

Code Guard 0.9.1 会在 `relocations` 中列出可能的函数迁移和改名，标明前后的文件、行号和限定名。遇到重复实现或函数体同时改动时，仍可能显示为删除和新增。请保持仓库目录、范围、配置和引擎版本一致，检查 `complete`、`ambiguous` 和审计中的 `parse_errors`，再解读指标。

**为什么检查通过了，代码还是有 Bug？**

静态分析无法证明行为正确。宏展开、动态导入和部分 Swift 语法可能影响结果。业务行为靠测试验证，性能变化靠测量确认。

## 文档

[规则](plugins/code-guard/references/rules-reference.md) · [配置](plugins/code-guard/references/policy.md) · [重构对比](plugins/code-guard/references/refactor.md) · [参与开发](CONTRIBUTING.md) · [安全反馈](SECURITY.md) · [MIT 许可](LICENSE)
