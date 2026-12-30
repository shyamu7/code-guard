<p align="center">
  <img src="assets/logo.svg" width="104" alt="Code Guard">
</p>
<h1 align="center">Code Guard</h1>
<p align="center">
  <a href="https://github.com/ywu73/code-guard/releases/latest"><img src="https://img.shields.io/github/v/release/ywu73/code-guard?style=flat-square&amp;color=7356d9" alt="Release"></a>
  <a href="https://github.com/ywu73/code-guard/actions/workflows/test.yml"><img src="https://img.shields.io/github/actions/workflow/status/ywu73/code-guard/test.yml?branch=main&amp;style=flat-square&amp;label=CI" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-283353?style=flat-square" alt="MIT"></a>
  <img src="https://img.shields.io/badge/languages-6-087568?style=flat-square" alt="6 languages">
</p>
<p align="center">
  <strong>「复杂度降了一半。」</strong><br>
  「那我改个运费，怎么要看四个函数了？」
</p>
<p align="center">
  Code Guard 在本地检查 Git 改动，帮你看清重构把复杂度带去了哪里。<br>
  既能在 Codex 里用，也能直接跑命令行。
</p>
<p align="center">
  <a href="#运费去哪了">看个例子</a> ·
  <a href="#快速安装">快速安装</a> ·
  <a href="#拿我的改动试试">拿我的改动试试</a> ·
  <a href="#常见问题">常见问题</a> ·
  <a href="README.md">English</a>
</p>

---

## 运费去哪了

你让 AI 把运费计算整理一下。规则很简单，自提、会员、满 99 元，满足任意一条就免运费。其他订单收 8 元。

它把三个判断分别提取成了 `step1`、`step2`、`step3`，然后交来了一份漂亮的成绩单。

> 重构完成。单个函数的最大圈复杂度从 4 降到了 2。

第二天，产品说免邮门槛要改成 129 元。

你打开 `shipping()`。里面只有一行。

```python
return step1(order)
```

**猜猜满额免邮在第几步？**

![运费重构实测。最大圈复杂度从 4 降到 2，决策点仍为 3，函数从 1 个增至 4 个，代码从 8 行增至 20 行。](assets/readme/refactor.svg)

那三个绿点就是原来的三个判断。现在要一路点到 `step3` 才能改金额。

Code Guard 在这次对比中给出 5 条提醒。三个编号函数各触发一次 `mechanical-split`，另外两条指出函数数量增加、复杂度发生转移。它们不会拦截提交。评审时值得问一句，**新函数的名字能告诉我该去哪里改规则吗？**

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

以上数据来自 v0.5.0。图中的行数包含空行。两个版本都未超过默认复杂度阈值。要验证运费是否算对，还得测自提、会员和刚好达到免邮门槛的订单。

</details>

## 新加的两行，要拦吗

调试 Rust 服务时，你临时写了两行，想看看程序读到的端口。

![Rust 改动。第 2 行用 unwrap 读取 PORT，第 3 行用 dbg! 打印端口。](assets/readme/diff.svg)

```sh
code-guard check --files src/main.rs
```

![默认规则下，rust-dbg 和 rust-unwrap 各提醒一次，0 个错误，退出码 0。](assets/readme/terminal.svg)

没设置 `PORT` 时程序会 panic。启动失败是否符合预期，得看服务约定。至于临时加的 `dbg!`，团队可以明确要求提交前删掉。

用仓库里的 [Rust 示例配置](plugins/code-guard/examples/rust.yml) 再检查同一个文件，`rust-dbg` 升为错误，`rust-unwrap` 保持提醒，退出码变成 1。图中展示的是实测结果摘要，完整位置、规则和建议可用 `--format json` 查看。

## 其他编程助手

v0.8.0 提供 Claude Code 插件，以及 OpenCode 1.x、Pi、Oh My Pi、DeepSeek Harness Web 和 Hermes CLI 的提醒功能。只有 Codex 和 Claude Code 可以请求继续处理。使用这些适配器时请**从同一份源码安装 CLI**，v0.5.0 发布包还没有 `turn` 命令。

[各平台安装](INSTALL.md) · [验证范围](EVIDENCE.md) · [六语言案例](cases/README.md) · [架构说明](ARCHITECTURE.md)

## 快速安装

准备好 Git 和 Python 3.12。选一个入口即可，无需安装 pstack。

<a id="install-in-codex"></a>

### 在 Codex 里用

在 macOS 或 Linux 上从准备长期保留的目录执行。下面为插件创建独立的解析器环境，已有环境可参考[运行环境说明](plugins/code-guard/skills/runtime.md)。

```sh
git clone https://github.com/ywu73/code-guard.git
cd code-guard
python3.12 -m venv "$HOME/.local/share/code-guard/venv"
"$HOME/.local/share/code-guard/venv/bin/python" -m pip install -r plugins/code-guard/requirements.txt
codex plugin marketplace add "$PWD"
codex plugin add code-guard@local-code-guard
```

保留源目录，在新会话里打开你的项目。已经装过 v0.4.0？沿用原市场，先看[升级说明](plugins/code-guard/references/hooks.md)。

### 单独用命令行

在已激活的 Python 3.12 虚拟环境中安装[正式版](https://github.com/ywu73/code-guard/releases/tag/v0.8.0)。已克隆仓库也可在根目录执行 `python -m pip install .`。

```sh
python -m pip install https://github.com/ywu73/code-guard/releases/download/v0.8.0/code_guard_cli-0.8.0-py3-none-any.whl
code-guard --version
```

进入你的 Git 仓库，按实际目录替换 `src`。

```sh
code-guard doctor
code-guard check
code-guard audit src --top 5
```

## 拿我的改动试试

复制一行到 Codex。做重构对比时，记得在改代码之前留一份基线。

| 我想做什么 | 直接发给 Codex |
|---|---|
| 检查当前改动 | `$code-guard:check 看一下这次 diff，只列出新增问题和所在行，先别改。` |
| 找重构起点 | `$code-guard:audit 找出 src 里最值得重构的三个函数，解释原因。` |
| 看重构有没有用 | `$code-guard:refactor 先保存 src 的基线，等我改完再比较复杂度和函数数量。` |
| 给项目配规则 | `$code-guard:onboard 根据仓库结构建议排除目录和分层规则，先给方案。` |
| 排查没生效的检查 | `$code-guard:doctor 核对解析器、项目配置和 Git 钩子状态。` |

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

[规则清单](plugins/code-guard/references/rules-reference.md) · [配置与例外](plugins/code-guard/references/policy.md) · [重构比较的判断依据](plugins/code-guard/references/refactor.md)

## 自动检查

两种钩子都需要主动启用。可以先手动跑几次，确认哪些问题值得阻断。

- **Codex 回合结束时**，在 Codex 中核对并信任插件钩子，然后在目标仓库执行 `git config --local codeguard.stop warn`。改成 `off` 即可关闭。若用 `block`，本轮新增错误会请求 Codex 再处理一次。
- **Git 提交前**，在主工作树执行 `code-guard install-hook`，只检查暂存内容。共享该钩子目录的工作树也会生效。换运行环境用 `update-hook`，移除环境前用 `uninstall-hook`。保留已有自定义钩子。

钩子启动器需要 POSIX 和 Bash。Windows 可直接使用 CLI。详见[接入、更新与卸载](plugins/code-guard/references/hooks.md)。

## 它怎么判断

![读取 Git 差异，执行检查，人工核对后再次检查。](assets/readme/workflow.svg)

新代码按当前阈值检查。已有函数超过阈值时，增量检查重点看这次有没有让问题继续恶化。要看整个目录的存量热点，用 `audit`。

<details>
<summary>比较范围、检查模式和退出码</summary>

- 工作区有改动时，默认对比 HEAD。用 `--base <ref>` 指定基线，或用 `--staged` 单独检查索引。后者不能和 `--base`、`--files`、`--config` 混用。
- `check --mode fast` 跳过依赖图，默认的 `standard` 检查附近模块，`full` 将依赖图扩到全仓，仍按增量报告。
- `check` 返回 0 表示没有阻断项，1 表示有错误，2 表示参数、环境或配置异常。先确认实际检查了哪些文件。审计目标不存在或排除后没有可分析文件时，`audit` 返回 2。

</details>

## 验证结果

[CI](https://github.com/ywu73/code-guard/actions/workflows/test.yml) 在 Ubuntu、macOS 和 Windows 上验证 CLI 安装并运行测试。Windows 跳过 POSIX 专用用例。Codex 插件安装另用临时环境验证。

<details>
<summary>从源码复验</summary>

在本仓库根目录、已激活的 Python 3.12 虚拟环境中执行。最后一步需要 Codex CLI 和 Bash，会用临时 CODEX_HOME 安装并测试插件副本。

```sh
python -m pip install . pytest
python -IB verify_cli.py
python -m pytest -q -p no:cacheprovider plugins/code-guard/tests
bash verify.sh
```

[发布检查清单](RELEASING.md)

</details>

## 常见问题

**会自动修改我的代码吗？**

`check`、`audit` 和 `compare` 只输出报告。`baseline` 写入快照，`init` 生成配置，钩子管理命令会更改 Git 钩子。

**代码会上传吗？**

CLI 在本地分析。快照包含相对路径、符号和指标，可能泄露项目细节，请勿提交。Codex 会话的数据处理取决于你的 Codex 设置。

**重构之后函数改名了怎么办？**

对比按文件和限定名匹配。改名或移动可能显示为删除和新增。请保持仓库目录、范围、配置和引擎版本一致，检查 `complete`、`ambiguous` 和审计中的 `parse_errors`，再解读指标。

**为什么检查通过了，代码还是有 Bug？**

静态分析无法证明行为正确。宏展开、动态导入和部分 Swift 语法可能影响结果。业务行为靠测试验证，性能变化靠测量确认。

## License

[MIT](LICENSE)
