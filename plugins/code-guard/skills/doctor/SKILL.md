---
name: doctor
description: "诊断 Code Guard 环境、Git pre-commit、Codex Stop Hook、解析器缺失或配置异常。经用户同意后可在专用环境补齐解析器，不用于一般代码审查。"
---

# 先做只读诊断

先按[运行环境](../runtime.md)确定 GUARD_PYTHON 和 PLUGIN，在目标 Git 仓库根目录运行：

```sh
"$GUARD_PYTHON" -IB "$PLUGIN/scripts/code_guard.py" doctor --repo . --format json
```

区分解释器、解析器、配置、Git 钩子和 Codex 事件投递。报告失效项及最小修复建议。未启用的可选功能无需修复。检查 preset 和 config_error，按[配置说明](../../references/policy.md)定位层级和冲突。不能将配置通过等同于规则适合项目。外部钩子不代表已接入，stop_setting 只表示项目设置，不能证明 Codex 信任或实际调用。按需核对当前 Codex 钩子列表和最近运行结果。

不要修改项目设置、信任钩子或执行提交。需要接入时参考[接入流程](../onboard/SKILL.md)与[钩子说明](../../references/hooks.md)。

## 经授权补齐解析器

1. 读取 JSON，退出码 2 也可能有完整报告。没有有效报告先排查诊断失败。`missing_parsers` 为空就跳过安装。将缺失项与 `languages` 取交集，区分当前项目需要的解析器和可选项。即使 `healthy` 为 true，也可能有可选项。
2. 用户只要求检查时只报告。首次配置或请求修复时，说明缺失项、当前项目影响、安装目标及联网下载范围。展示已安装插件的 `requirements.txt` 中整组固定版本，说明可能调整已有版本。只有用户已同意该范围才执行，未同意就先询问。不要为其他诊断问题安装依赖。
3. 使用可信的 Python 3.12 和插件自身的依赖清单。若 `CODE_GUARD_PYTHON` 指向其他环境，先说明覆盖关系，未经单独授权不要修改该环境或切换解释器。不要写入系统 Python 或项目虚拟环境。
4. 在 macOS / Linux 上，将 PLUGIN 设为已安装插件的绝对路径，PY312 设为可信 Python 3.12 的绝对路径。在目标仓库外执行以下命令。已有目录异常时保留现场，不覆盖或删除。

```bash
(
  set -eu
  venv="$HOME/.local/share/code-guard/venv"
  test -f "${PLUGIN:?}/requirements.txt"
  if [ ! -e "$venv" ] && [ ! -L "$venv" ]; then
    "${PY312:?}" -I -m venv "$venv"
  fi
  test ! -L "$venv" && test -f "$venv/pyvenv.cfg" || exit 1
  "$venv/bin/python" -I -c 'import sys; sys.exit(sys.prefix == sys.base_prefix or sys.version_info[:2] != (3, 12))'
  "$venv/bin/python" -I -m pip install -r "$PLUGIN/requirements.txt"
)
```

Windows PowerShell 使用同一专用目录 `$HOME\.local\share\code-guard\venv` 和 `Scripts\python.exe`，执行相同检查并逐步确认退出码。创建环境时使用 `py -3.12 -I -m venv` 加目标路径。

5. 安装失败时报告失败步骤，不回退到全局安装。成功后按运行环境规则重新选择 GUARD_PYTHON，回到目标仓库复跑开头的诊断。核实 `python` 路径和 `missing_parsers`，分别报告解析器和其他未解决项。不要仅凭 pip 成功就声明修复完成。
