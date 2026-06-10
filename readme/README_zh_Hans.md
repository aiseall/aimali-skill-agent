# AI码力 Skill Agent

这是一个 Dify Agent Strategy 插件，用于让 Agent 按 Skill 方法论执行任务。

Skill 不是普通工具，而是一套可复用的任务手册，包括触发词、优先级、执行步骤和输出规范。Agent 会根据用户问题自动匹配相关 Skill，再把 Skill 注入模型上下文。

插件作者/出品人：AI码力

## 推荐场景

- 公众号和技术博客写作
- Dify 应用和插件方案设计
- 代码审查、排障和研发流程沉淀
- 企业内部 SOP 转成 AI 可执行能力

## 参数说明

- `Model`：用于推理和工具调用的模型。
- `External Tools`：可选的外部工具。
- `Query`：用户问题。
- `Enabled Skills`：可用 Skill 名称，默认 `all`。
- `Custom Skills YAML`：自定义 Skill 配置。
- `Max Active Skills`：单次最多激活几个 Skill。
- `Maximum Iterations`：工具调用循环最大次数。
- `Debug Mode`：显示 Skill 加载和匹配信息。
