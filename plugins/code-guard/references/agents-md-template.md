# AGENTS.md Template (Repository Engineering & Architecture Guardrails)

Copy and adapt the template below to your repository root `AGENTS.md`. Keep it under one page.

---

```markdown
# 仓库开发与架构约束

## 1. 目录职责与分层边界
- `<src/api 或 routers/>`：只做请求校验、鉴权和结果封装，不承载复杂业务编排。
- `<src/domain 或 services/>`：核心业务逻辑，按业务能力分模块；禁止反向依赖上层路由或 UI。
- `<src/shared 或 common/>`：底层通用工具与类型，禁止导入上层业务模块，防止循环依赖。
- `<frontend/src/>`：单组件尽量控制在 400 行以内；纯数据计算与状态映射抽到独立 `.ts` 文件。

## 2. 每次改动的代码红线（增量生效，老代码走棘轮）
- **新函数红线**：圈复杂度 ≤ 15、认知复杂度 ≤ 25（>15 预警）、嵌套 ≤ 4 层、有效行数 ≤ 80、入参 ≤ 6、单条布尔条件运算符 ≤ 4。
- **单文件行数**：> 800 行预警，> 1500 行红线（存量超大文件禁止净增行数）。
- **老代码棘轮**：修改存量超标函数/文件时，指标只许持平或下降，禁止恶化；严禁新增循环依赖。
- **零容忍项**：禁止空 `catch`/`except` 吞异常、无理由的 `# noqa`/`@ts-ignore`/`any` 逃生舱、明文密钥、调试残留、以及 ≥30 行复制粘贴重复块。

## 3. 正确的拆分方式（反碎片化）
- 优先使用**提前 return（卫语句）**拍平嵌套，用**映射表/策略分发**替代长串 `if-else`。
- 提取子函数必须有清晰业务语义（光看函数名就知道用途），**禁止为了凑行数机械拆成 `step1 / step2 / step3`**。

## 4. 改完必跑验收命令
每次修改代码后，提交或交付前必须通过增量守卫和受影响测试：

\`\`\`bash
python3 <path-to-code-guard>/scripts/code_guard.py check --repo .
# 再运行本仓对应测试命令（例如 pytest / npm test / mvn test）
\`\`\`
```
