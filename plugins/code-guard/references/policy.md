# 规则配置与例外

不需要初始化文件即可使用。若需覆盖默认值，仓库根目录只保留一个 .code-guard.yml、.code-guard.yaml 或 .code-guard.json。普通 check 和 audit 可用 --config 显式选择文件。提交检查从 Git 索引读取配置。Stop 使用工作区配置。

## 配置层级

按内置值、项目预设、项目覆盖、语言覆盖依次合并。下面是一份可选示例，阈值需要结合项目证据确定。

```yaml
preset: performance
rules:
  rust-unwrap: warning
  rust-dbg: error
thresholds:
  cyclomatic_max: 15
languages:
  rust:
    thresholds:
      func_ncss_max: 100
    rules:
      rust-expect: warning
```

| 预设 | 内置默认值之外的改动 |
|---|---|
| default | 无 |
| performance | rust-dbg 设为 error |
| desktop | swift-force-cast 设为 error |
| userscript | js-eval 设为 error |
| backend | 兼容名称，与 default 相同。大改动仅提醒 |

项目或语言显式设为 error 或 warning 时，在扫描范围内覆盖默认的测试调用、调试输出、安全注释、空异常处理和已核实类型等上下文豁免。预设只改变已有命中的级别。文件排除、check_tests、历史棘轮与有效的局部豁免仍然生效。off 的规则不会被计入局部豁免。

预设不自动识别，也不提高复杂度上限。语言键为 rust、swift、javascript、typescript、python、java。规则值仅支持 error、warning、off。显式级别作用于规则的全部命中，包括原有的预警和棘轮变体。配置使用[基础规则名](rules-reference.md)，如 param-count、layer-boundary。跨文件重复块与整个差异的规则和阈值只支持项目级设置。audit 反映实际结构指标，按语言阈值统计，关闭告警或局部豁免不会改变原始指标。

使用缩进式 YAML 子集或 JSON。行内集合使用 JSON 写法，推荐字符串加引号。各平台统一使用内置解析器，不依赖可选 YAML 包。阈值为正整数，预警值不得大于对应红线。未知键、重复键、错误级别或冲突设置会使 CLI 返回 2。doctor 的 config_error 指出配置问题。Stop 遇到配置异常时提醒，不能视为检查通过。

## 局部例外

仅当用户或项目明确授权时才可添加。例外不能用来消除门禁报错或掩盖重构不足。优先解释触发点、验证风险和合理替代方案。

```rust
// code-guard: allow param-count
// reason: 参数顺序和数量由外部接口定义
fn adapter(a: u8, b: u8, c: u8, d: u8, e: u8, f: u8, g: u8) {}
```

Python 使用 #，其余语言用 //。两行必须是独立注释，紧邻下一行的函数声明或语句。只豁免报告位置落在该行的一次指定规则命中，不向函数体、其他语句或整个文件传播。多行语句以报告行号为准。语法错误、部分解析、文件长度、依赖环、重复块和差异大小不支持局部例外。语法错误的指令会触发 invalid-waiver，未命中的指令不计入 stats.waived。拒绝纯标点、数字和 TODO、待补充等常见占位理由。文本与 JSON 的 stats.waivers 展示命中位置、规则及理由摘要，最多 240 字符。匹配内置敏感模式时隐藏理由，仍请勿填写敏感信息。理由的真实性需要人工核实。

## 上下文与验证

- 测试文件默认排除，check_tests 可启用。测试和 allow_debug_globs 指定的工具路径允许部分日志。生成文件使用 exclude_globs 追加排除，默认含 *.generated.*、*.g.swift、Generated 和 generated 目录。
- Rust 的测试文件、#[test]、#[tokio::test]、#[cfg(test)] 内跳过 unwrap 和 expect 提醒。unsafe 前紧邻带说明的 // SAFETY: 注释表示已记录依据，不代表验证了安全性。仅含常量、标识符或路径返回值且无守卫的 match 按一次选择计算，含调用或守卫的分支逐臂计数。
- 对直接返回或赋值的 AXUIElement 强转，前一条 guard 的最后一个条件须对同一变量进行 CFGetTypeID 与 AXUIElementGetTypeID 比较，才跳过默认提醒。JavaScript 仅在将拒绝处理后的分支赋给另一个变量、紧接着返回原 Promise 时忽略空 catch 回调。
- Swift 区分后缀解包、前缀逻辑非与 IBOutlet 类型声明。特定 C 函数类型仍需 swiftc 复核。JS 支持 .user.js 和含注释的 Promise 回调。TypeScript 与 Java 依赖词法分析，类型别名、泛型及重载仍需编译器复核。
- check --explain RULE 会返回解释、所选预设、项目级别、语言覆盖和局部例外资格。builtin 表示沿用规则本身的级别。只读分析不可自动写入配置。调整配置后用正反例及同一基线复验。
