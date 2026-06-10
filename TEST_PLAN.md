# AI码力 Skill Agent - 用户验收测试方案

## 1. 测试概述

| 项目 | 内容 |
|------|------|
| 插件名称 | AI码力 Skill Agent (`aimali_skill_agent`) |
| 版本 | 0.1.0 |
| 测试类型 | 用户验收测试 (UAT) |
| 运行时 | Python 3.12, dify_plugin 0.7.1 |

### 核心功能清单

| # | 功能 | 对应代码 |
|---|------|----------|
| F1 | 内置 Skill 加载 (`skills/*/SKILL.md`) | `skills/loader.py` — `load_directory` |
| F2 | 自定义 Skill YAML 注册 | `skills/loader.py` — `register_yaml` |
| F3 | 触发词匹配与评分 | `skills/base.py` — `match_score` |
| F4 | Skill 过滤 (`enabled_skills`) | `skills/loader.py` — `match` |
| F5 | Skill Prompt 注入 | `skills/loader.py` — `build_prompt` |
| F6 | Agent 迭代循环 (LLM + Tool) | `strategies/skill_agent.py` — `_invoke` |
| F7 | 工具定义构建 | `strategies/skill_agent.py` — `_build_tool_definitions` |
| F8 | 工具调用解析 | `strategies/skill_agent.py` — `_extract_tool_calls` |
| F9 | 调试模式输出 | `strategies/skill_agent.py` — `_invoke` (debug_mode) |
| F10 | 最大迭代限制 | `strategies/skill_agent.py` — `_invoke` (maximum_iterations) |

---

## 2. 测试分层

### 2.1 单元测试 (Unit Tests)

验证各模块的纯逻辑正确性，不依赖 Dify 运行时。

#### 2.1.1 `skills/base.py` — SkillDefinition

| 用例 ID | 场景 | 预期结果 |
|---------|------|----------|
| U-BASE-01 | 创建带完整字段的 SkillDefinition | 所有字段赋值正确，triggers 转小写并去空格 |
| U-BASE-02 | triggers 包含空字符串和前后空格 | `__post_init__` 过滤空项并 strip |
| U-BASE-03 | allowed_tools 包含空字符串 | 过滤后仅保留非空项 |
| U-BASE-04 | `match_score` — 查询命中单个 trigger | 返回 > 0 的分数 |
| U-BASE-05 | `match_score` — 查询命中全部 triggers | 返回接近 1.0 的高分 |
| U-BASE-06 | `match_score` — 查询无命中 | 返回 0.0 |
| U-BASE-07 | `match_score` — 无 triggers 的 Skill | 返回 0.0 |
| U-BASE-08 | `match_score` — trigger 含通配符 `*` | 正则匹配 `.*` 模式 |
| U-BASE-09 | `match_score` — priority 影响加分 | 高 priority (10) > 低 priority (0) |
| U-BASE-10 | `matched_triggers` — 返回命中的 triggers 列表 | 列表长度正确 |
| U-BASE-11 | `format_for_prompt` — 包含标题、描述、类别 | 输出包含关键段 |
| U-BASE-12 | `format_for_prompt` — 含 allowed_tools | 输出含 "Allowed tools hint" |

#### 2.1.2 `skills/base.py` — dict_to_skill

| 用例 ID | 场景 | 预期结果 |
|---------|------|----------|
| U-DICT-01 | 完整 dict 转 SkillDefinition | 字段一一对应 |
| U-DICT-02 | 缺 name 字段 | 抛出 ValueError |
| U-DICT-03 | 缺 instructions 字段 | 抛出 ValueError |
| U-DICT-04 | triggers 为字符串而非列表 | 自动包装成单元素列表 |
| U-DICT-05 | triggers 为非法类型(int) | 抛出 ValueError |
| U-DICT-06 | allowed_tools 为字符串 | 自动包装成列表 |
| U-DICT-07 | 使用 `content` 替代 `instructions` | 正确读取 |

#### 2.1.3 `skills/base.py` — SkillMatch

| 用例 ID | 场景 | 预期结果 |
|---------|------|----------|
| U-MATCH-01 | 排序: 高分排前面 | sorted 后第一项 score 最高 |
| U-MATCH-02 | 同分时高 priority 排前面 | 同 score，priority 高者在前 |

#### 2.1.4 `skills/loader.py` — SkillRegistry

| 用例 ID | 场景 | 预期结果 |
|---------|------|----------|
| U-REG-01 | `load_directory` 加载内置 skills 目录 | 返回 3 (blog-writer, code-reviewer, dify-architect) |
| U-REG-02 | `load_directory` 路径不存在 | 返回 0，不报错 |
| U-REG-03 | `register_yaml` 解析单个 Skill YAML | 返回 (1, None) |
| U-REG-04 | `register_yaml` 解析 Skill 列表 YAML | 返回 (N, None) |
| U-REG-05 | `register_yaml` 非法 YAML | 返回 (0, error_message) |
| U-REG-06 | `register_yaml` 空字符串 | 返回 (0, None) |
| U-REG-07 | `register_yaml` 单个 dict (非列表) | 自动包装，返回 (1, None) |
| U-REG-08 | `match` — 查询匹配到多个 Skill | 按分数排序返回 |
| U-REG-09 | `match` — `enabled_names` 过滤 | 仅返回 enabled 中的 Skill |
| U-REG-10 | `match` — `max_skills` 限制 | 返回不超过 max_skills 个 |
| U-REG-11 | `match` — 无匹配 | 返回空列表 |
| U-REG-12 | `build_prompt` — 有匹配 | 返回包含 "# Active Skills" 的 prompt |
| U-REG-13 | `build_prompt` — 无匹配 | 返回空字符串 |
| U-REG-14 | `_split_frontmatter` — 正常 YAML frontmatter | 正确分离 meta 和 body |
| U-REG-15 | `_split_frontmatter` — 无 frontmatter | meta 为空 dict，body 为全文 |
| U-REG-16 | `names()` — 返回已排序的名称列表 | 按字母序 |

#### 2.1.5 `strategies/skill_agent.py` — 静态方法

| 用例 ID | 场景 | 预期结果 |
|---------|------|----------|
| U-STRAT-01 | `_parse_enabled_skills("all")` | 返回 None |
| U-STRAT-02 | `_parse_enabled_skills("blog-writer,code-reviewer")` | 返回 ["blog-writer", "code-reviewer"] |
| U-STRAT-03 | `_parse_enabled_skills("")` | 返回 None |
| U-STRAT-04 | `_extract_tool_calls` — 空列表 | 返回 [] |
| U-STRAT-05 | `_extract_tool_calls` — 含有效 tool_calls 属性 | 解析出 name, id, arguments |
| U-STRAT-06 | `_extract_tool_calls` — arguments 为 JSON 字符串 | 自动解析为 dict |
| U-STRAT-07 | `_extract_tool_calls` — arguments 为非法 JSON | 包装为 {"input": ...} |
| U-STRAT-08 | `_stringify_tool_result` — 有 message 属性 | 返回 str(message) |
| U-STRAT-09 | `_stringify_tool_result` — 基础类型 | 返回 str 化结果 |
| U-STRAT-10 | `_stringify_tool_result` — dict 类型 | 返回 JSON 序列化结果 |

### 2.2 集成测试 (Integration Tests)

验证组件间协作的完整流水线。

| 用例 ID | 场景 | 预期结果 |
|---------|------|----------|
| I-01 | 内置 Skill 加载 → 匹配 "写一篇博客" → prompt 注入 | prompt 中包含 blog-writer 的 instructions |
| I-02 | 内置 + 自定义 Skill → 匹配自定义 Skill | 自定义 Skill 出现在 active_skills |
| I-03 | enabled_skills 限制 → 仅指定 Skill 被匹配 | 未指定的 Skill 不在结果中 |
| I-04 | 自定义 Skill 覆盖同名内置 Skill | 自定义 Skill 的 instructions 生效 |
| I-05 | max_active_skills=1 → 仅最匹配的 1 个 | 返回列表长度 = 1 |

### 2.3 端到端场景测试 (E2E Scenarios)

> 需要 Dify 插件运行时。以下为手动验收用例。

| 用例 ID | 操作步骤 | 预期结果 |
|---------|----------|----------|
| E2E-01 | 安装插件 → 创建 Agent → 选择策略 → 发送 "写一篇关于 RAG 的博客" | 回复遵循 blog-writer 的方法论结构 |
| E2E-02 | 发送 "review this code: def f(x): return x+1" | 回复遵循 code-reviewer 审查流程 |
| E2E-03 | 发送 "设计一个 Dify workflow 来处理客服问题" | 回复遵循 dify-architect 方法论 |
| E2E-04 | 粘贴自定义 Skill YAML → 发送匹配查询 | 自定义 Skill 被激活并引导回复 |
| E2E-05 | 设置 enabled_skills="blog-writer" → 发送 "review code" | 不应激活 code-reviewer |
| E2E-06 | 开启 debug_mode → 发送任意查询 | 回复前显示 loaded/active/tools 信息 |
| E2E-07 | 添加 Dify 内置工具 → 发送需要工具的查询 | Agent 调用工具并整合结果 |
| E2E-08 | 设置 maximum_iterations=1 → 发送需要多轮的查询 | 显示达到最大迭代的提示 |
| E2E-09 | 发送不匹配任何 Skill 的查询 | Agent 正常回复，无 Skill 注入 |
| E2E-10 | 粘贴非法 YAML → 发送查询 | 显示 YAML 解析错误提示，不崩溃 |

---

## 3. 边界与异常

| 用例 ID | 场景 | 预期结果 |
|---------|------|----------|
| EDGE-01 | SKILL.md 无 frontmatter (纯文本) | 加载失败但不影响其他 Skill |
| EDGE-02 | SKILL.md frontmatter 缺 name | 加载报错，记录到 errors |
| EDGE-03 | custom_skills YAML 是纯数字 | 返回解析错误 |
| EDGE-04 | max_active_skills = 8, 但仅 3 个 Skill 可用 | 返回 3 个 |
| EDGE-05 | query 为空字符串 | match_score 全返回 0.0 |
| EDGE-06 | triggers 含正则特殊字符 (如 `c++`) | re.escape 处理后正常匹配 |
| EDGE-07 | priority 超出 0-10 范围 | 被 clamp 到 [0, 10] |

---

## 4. 测试执行

```bash
# 安装测试依赖
pip install pytest pytest-cov

# 运行全部测试
pytest tests/ -v --tb=short

# 查看覆盖率
pytest tests/ --cov=skills --cov=strategies --cov-report=term-missing
```

## 5. 通过标准

| 标准 | 要求 |
|------|------|
| 单元测试通过率 | 100% |
| 集成测试通过率 | 100% |
| 代码覆盖率 | >= 80% |
| E2E 手动用例 | 全部通过 |
| 无 CRITICAL/HIGH 缺陷 | 是 |
