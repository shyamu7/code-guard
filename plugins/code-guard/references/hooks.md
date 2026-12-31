# Code Guard 自动化

插件注册 UserPromptSubmit 与 Stop 两个事件。Git pre-commit 独立安装。两条路径都不会自动修改业务文件、暂存改动或提交。启用前应核对项目授权。下面的配置命令均在目标 Git 仓库根目录执行。

## 从 v0.4.0 升级

保留原市场标识 `local-code-guard` 和原来的源目录。更新该目录的源码后，先核对 `codex plugin list` 中的市场来源与预期一致，再刷新安装副本。

```sh
codex plugin add code-guard@local-code-guard
codex plugin list
```

确认只有一份启用的 `code-guard@local-code-guard`，版本与当前源码清单一致。在新会话中调用 `$code-guard:doctor`，复核解析器、配置和钩子信任。若曾安装开发版 `code-guard@code-guard-plugins`，先在插件管理中停用该副本，再在原源码目录运行 `codex plugin marketplace add "$PWD"`。已有旧版 `$code-guard` 转发脚本可继续按原标识查找插件。全新安装使用五个命名空间入口。

## Codex 回合检查

0.9.1 的 Bash 启动器可借助已有的 `/usr/bin/jq` 读取事件中的工作目录，再查询该仓库的 Git 本地配置。仅在未启用检查且数据目录没有 `*.pending.json` 时跳过 Python。其他会话仍有待结束的回合、事件取消、输入异常或缺少 jq 时，保留 Python 处理。已完成的缓存不会单独阻止快速退出。关闭检查不会启动全仓扫描，也不会清空历史缓存。

在 Codex 中检查并信任插件钩子后，按仓库选择一种模式。默认关闭。Git 本地配置通常由同仓库的关联工作树共享。

```sh
git config --local codeguard.stop warn
git config --local codeguard.stop block
git config --local codeguard.stop off
```

- warn 只显示提醒。block 遇到新增错误时请求 Codex 继续一次，纯警告不阻断。遇到 stop_hook_active 时直接退出。解析器缺失等运行错误只发诊断提示。
- UserPromptSubmit 以当前 HEAD 和已有工作区差异为基线。Stop 比较同一工作树相对原 HEAD 的结果。使用 fast 模式。输入指纹相同则复用缓存。无基线时不阻断。每个命令超时为 12 秒，超时或中断不能视为检查通过。
- 复用 fast 模式的函数指标。已有修改以回合开始时的状态为准，原先干净的文件使用开始时的 HEAD。仅当同一文件有新增函数且已有函数缩短或复杂度下降时，才进一步查找调用链。两种结构提醒均不阻断。手动执行 `code-guard compare --base HEAD` 可以复核累计变化，范围可能与本轮不同。
- 按会话与工作树在 PLUGIN_DATA/turns 保存最近一次基线版本、输入摘要、问题摘要及计数、等待状态，以及已改文件和函数的哈希标识、有效行数和圈复杂度。不保存源码、用户提示词或对话内容。比较使用文件、规则、符号、消息的摘要及出现次数，不依赖行号。移除一处问题同时引入等价问题可能抵消，其他进程同一时段写入也可能计入。
- 范围限于事件 cwd 对应的 Git 工作树。跨工作树开发应在实际修改目录另跑 check，或安装 Git 钩子。关闭只停用检查，不会删除历史摘要。插件加载、钩子信任和仓库设置需分别核实。
- 解释器优先使用 CODE_GUARD_PYTHON，其次为$HOME/.local/share/code-guard/venv/bin/python，最后尝试 python3。插件移动后复核路径。参见 [Codex hooks](https://learn.chatgpt.com/docs/hooks)。

## Git pre-commit

使用稳定源目录和解释器，在主工作树执行。不要从带版本号的插件缓存目录安装。

```sh
src="/path/to/code-guard"
guard="$src/plugins/code-guard/scripts/code_guard.py"
"$CODE_GUARD_PYTHON" -IB "$guard" doctor --repo .
"$CODE_GUARD_PYTHON" -IB "$guard" install-hook --repo .
"$CODE_GUARD_PYTHON" -IB "$guard" doctor --repo .
```

安装器只在默认 `.git/hooks` 中新建 pre-commit，作用于共享该目录的工作树。已有自定义钩子可由维护者设置 CODE_GUARD_SCRIPT 和 CODE_GUARD_PYTHON 后调用[模板](../scripts/guard_core/templates/pre-commit.sh)，需保留原检查与退出码。

### 更新与卸载

在主工作树使用准备长期保留的解释器和引擎。以下命令适用于已安装的 CLI。从源码运行时将 `code-guard` 换为上面的 `"$CODE_GUARD_PYTHON" -IB "$guard"`。

| 目的 | 命令 | 预期结果 |
|---|---|---|
| 检查现状 | `code-guard doctor` | 查看 pre_commit 状态 |
| 切换到当前运行环境或恢复执行权限 | `code-guard update-hook` | 重新诊断为 managed |
| 退出 Git 检查 | `code-guard uninstall-hook` | 重新诊断为 absent |

升级 v0.4.0、移动解释器或更换安装位置后，原钩子可能显示 different-runtime。更新和卸载只接受符合当前或旧版完整生成格式的普通文件，包括失去执行权限的钩子。遇到 external、符号链接、非默认路径或自定义内容时手动核对，不能仅凭标记覆盖或删除。先卸载钩子再移除运行环境。上述命令不会更改 Codex 回合检查设置。

提交时按 Git 索引选行，通过 git cat-file 读取普通文件对象，在临时目录分析暂存的源文件、配置与依赖，结束后清理。忽略符号链接和子模块，不执行检出过滤器。仅提醒时放行，错误或无法执行检查时阻断。doctor 检查解释器、解析器可用性、常见配置问题和钩子路径，不替代实际提交验证。
