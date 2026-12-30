# Code Guard 自动化

插件注册 UserPromptSubmit 与 Stop 两个事件。Git pre-commit 独立安装。两条路径都不会自动修改业务文件、暂存改动或提交。启用前应核对项目授权。下面的配置命令均在目标 Git 仓库根目录执行。

## Codex 回合检查

在 Codex 中检查并信任插件钩子后，按仓库选择一种模式。默认关闭。Git 本地配置通常由同仓库的关联工作树共享。

```sh
git config --local codeguard.stop warn
git config --local codeguard.stop block
git config --local codeguard.stop off
```

- warn 只显示提醒。block 遇到新增错误时请求 Codex 继续一次，纯警告不阻断。遇到 stop_hook_active 时直接退出。解析器缺失等运行错误只发诊断提示。
- UserPromptSubmit 以当前 HEAD 和已有工作区差异为基线。Stop 比较同一工作树相对原 HEAD 的结果。使用 fast 模式。输入指纹相同则复用缓存。无基线时不阻断。每个命令超时为 12 秒，超时或中断不能视为检查通过。
- 按会话与工作树在 PLUGIN_DATA/turns 保存最近一次基线版本、输入摘要、问题摘要及计数和等待状态。不保存源码、用户提示词或对话内容。比较使用文件、规则、符号、消息的摘要及出现次数，不依赖行号。移除一处问题同时引入等价问题可能抵消，其他进程同一时段写入也可能计入。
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

安装器只在默认 .git/hooks 中新建 pre-commit，作用于共享该钩子目录的工作树。拒绝覆盖已有文件和自定义路径。已有钩子可由维护者显式设置 CODE_GUARD_SCRIPT 和 CODE_GUARD_PYTHON 后调用[模板](../scripts/guard_core/templates/pre-commit.sh)，需保留原检查与退出码。卸载时先确认 doctor 显示 managed，核对 .git/hooks/pre-commit 与生成内容一致，只移除该入口。移动源目录或解释器后需重新核对。

提交时按 Git 索引选行，通过 git cat-file 读取普通文件对象，在临时目录分析暂存的源文件、配置与依赖，结束后清理。忽略符号链接和子模块，不执行检出过滤器。仅提醒时放行，错误或无法执行检查时阻断。doctor 检查解释器、解析器可用性、常见配置问题和钩子路径，不替代实际提交验证。
