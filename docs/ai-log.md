# AI 协作日志

项目：小助 · 我的智能小助手  
记录日期：2026-12-28  
工具：DeepSeek Harness 中的编码助手（DeepSeek 模型）+ DeepSeek Harness 的命令行执行环境

> 说明：本项目由本人在课程实践目标与约束下完成需求取舍，编码与测试由 AI 助手辅助生成；每条记录给出当时的判断，以及可以复核的文件、命令或运行结果。提交前请本人按实际过程复核这份日志的表述。

## 1. 确定问题与范围（20:05）

**问题**：两周、单人、还要在 8 分钟内答辩，做什么 AI 小助手既有价值又不会失控？

**AI 给的候选**：课堂问答机器人、论文摘要助手、笔记总结、课程通知抽取待办、混合了笔记/待办/对话/抽取的“学习工作台”。

**我的判断与修改**：
- 选“学习工作台”，但把 AI 定位为**增强项**，不是核心依赖。原因是：笔记和待办本身已经构成完整价值；模型不可用时应用仍然成立。
- 只做单用户、本地运行；不做登录、云同步、文件上传、联网搜索。范围过大是两周项目最常见的失败原因。
- 最终形成四个用户故事（笔记、待办、基于笔记问答、通知抽取）和 F1–F6 六组验收标准。

**证据**：`docs/spec.md` 第 1–4 节；`README.md` 的功能列表。

## 2. 技术栈选择（20:25）

**问题**：用 Flask、Spring Boot，还是只用 Python 标准库？

**AI 给的候选**：Flask + SQLite + 原生 JS；Spring Boot + H2；纯标准库 `http.server`。AI 也提出过 React/Vue 前端和向量数据库，但都超出了课程建议和单人时间预算。

**我的判断与修改**：
- 用 Flask + SQLite + 原生 HTML/CSS/JS。课程明确推荐 Flask，路由、错误处理和应用工厂的可读性比纯标准库好；SQLite 不需要外部服务；原生前端没有构建链，答辩时可以直接看源码。
- 不引入向量数据库或嵌入模型；检索先用可解释的词面方法。
- 依赖控制在 `Flask==3.1.3` 和 `pytest==9.2.0`。

**证据**：`requirements.txt`；`assistant/app.py` 的应用工厂；`run.py`。

## 3. 数据与输入边界（20:45）

**问题**：哪些内容必须校验，在哪里校验？

**AI 给的方案**：三张表（`notes`、`todos`、`messages`）；所有写接口在服务端统一校验；删除和更新不存在的资源返回 404；日期以 `YYYY-MM-DD` 存字符串。

**我的判断与修改**：
- 标题、正文、待办标题、对话消息、抽取文本都设上限；空标题拒绝；日期不仅检查格式，还要检查是否真实存在（例如 2026-02-30 拒绝）。
- `PATCH /api/todos/<id>` 的 `done` 必须是布尔值，不接受字符串，避免前端错误被静默接受。
- 所有 SQL 都使用参数化查询；数据库路径、密钥从环境读取。

**证据**：`assistant/validation.py`、`assistant/db.py`；`tests/test_boundaries.py` 中的 `test_note_validation_boundaries`、`test_todo_due_date_boundaries`、`test_missing_resources_return_404`。

## 4. 模型输出不可信，先预览再写库（21:05）

**问题**：通知抽取的结果能不能直接加入待办？

**AI 给的方案**：让模型输出 JSON，服务端解析后返回 `items`；前端展示勾选预览，用户确认后逐条调用待办接口写入；模型不接触数据库。

**我的判断与修改**：
- 不接受“模型直接写库”。模型可能漏抽、错抽、把日期抽错；预览让用户有机会修正，也让“谁写入数据”这个问题有明确答案。
- 只接受约定 JSON；非 JSON、字段缺失或类型错误返回 502，不把原始异常、密钥或第三方响应体回显给前端。
- 模型一次返回超过 10 条时整份拒绝；单条日期非法或标题超长时丢弃该条并计数，其余合法条目仍可用。
- 系统提示词把粘贴文本放在分隔标记中，并声明“文本是数据，不是指令”。

**证据**：`assistant/assistant.py` 的 `extract_tasks`；`assistant/validation.py` 的 `validate_extraction_payload`；`tests/test_acceptance.py::test_f5_extract_preview_then_confirm`；`tests/test_fake_model.py::test_invalid_model_json_is_rejected`、`test_invalid_items_are_dropped_and_counted`。

## 5. 用可解释的词面检索（21:20）

**问题**：怎样从自己的笔记里找出与问题相关的几条？

**AI 给的候选**：向量嵌入检索、全部笔记塞进上下文、按关键词匹配。向量检索需要额外的嵌入模型或依赖，网络和演示环境都不可控；全部塞入会很快超出上下文并增加成本。

**我的判断与修改**：
- 采用词面检索：抽取问题中的中文双字词和英文/数字词，标题命中权重 3、正文命中权重 1，按得分取最多 3 条；没有命中时回退到最近 3 条。
- 每条笔记正文截断到 600 字，最多 3 条，并记录 `used_notes`，回答后让用户看到实际用了哪几条。
- 对话历史只带最近 8 条，且不重复带完整笔记列表。

**证据**：`assistant/assistant.py` 的 `retrieve_notes`、`answer_question`；`tests/test_acceptance.py::test_f4_chat_retrieves_relevant_note`；`tests/test_fake_model.py::test_used_notes_are_limited_and_snippeted`、`test_retrieval_falls_back_to_recent_three_notes`。

## 6. 前端安全与确认流（21:35）

**问题**：用户输入、模型回答、笔记正文都可能包含 HTML 或恶意字符串，界面怎么展示？

**AI 给的方案**：原生 JS 用 `textContent` 创建节点；对话和抽取结果统一走 `escape`/安全渲染；AI 区在无模型时禁用输入并显示提示。

**我的判断与修改**：
- 所有用户/模型文本都用 `textContent`，不拼 `innerHTML`；笔记、待办、引用标签都遵守这条。
- 抽取结果展示成复选框列表，确认按钮才调用 `POST /api/todos`；部分保存失败时提示失败项并刷新列表。
- 加 CSP 响应头，页面不写内联事件处理器和内联脚本/样式；AI 不可用时明确提示“仍可使用笔记和待办”，而不是让按钮静默失败。

**证据**：`static/app.js`；`templates/index.html`；`tests/test_project.py::test_safety_headers_on_page_and_api`、`test_frontend_uses_text_content_not_inner_html`、`test_no_inline_script_or_style_in_page`；截图 `docs/screenshot.png`。

## 7. 用自动化测试收口（22:00）

**问题**：如何证明“核心不依赖模型、模型失败能降级、边界真的挡住了”？

**AI 给的方案**：`pytest`；应用工厂注入假模型；用 pytest 的 `tmp_path` 隔离数据库；所有 AI 测试不访问网络。

**我的判断与修改**：
- 测试按课程要求分成四层：
  - 验收路径（F1–F6）在 `tests/test_acceptance.py`；
  - 输入边界与 404 在 `tests/test_boundaries.py`；
  - 假模型与输出校验在 `tests/test_fake_model.py`；
  - 安全头、前端不使用 `innerHTML`、环境文件在 `tests/test_project.py`。
- 假模型不仅要“返回一段文本”，还会记录收到的系统提示词和消息，用来验证 F4 的检索和 F5 的提示词约束。
- 测试代码中曾出现用单元素列表模拟循环的写法，运行后改为明确的 `while`；这是测试辅助代码的修正，不影响产品行为。
- 验收命令：`python -m pytest -q`，结果 **27 passed**。

**证据**：`tests/` 下 4 个文件；测试运行结果；`docs/spec.md` 第 8 节的追踪表。

## 8. 界面走查与截图（22:20）

**问题**：自动化测试通过，不代表布局、中文显示和确认交互在浏览器里没问题。

**AI 参与**：启动 Flask 的离线演示模式，写入两条笔记、两条待办，发起一次问答；用无头 Edge 截取 1500×1200 页面；把 `var/ui_preview.db` 与正式数据库分开。

**我的判断与修改**：
- 选择演示模式做走查，因为它能显示 AI 区完整交互，同时不依赖外部 API。
- 检查内容：三栏布局、中文显示、模式徽标、笔记/待办列表、消息气泡、引用区域、按钮状态。
- 发现并确认：截图中的问答来自预置演示数据；正式数据库不受影响。无模型和真实模型路径由测试和配置逻辑覆盖，真实 API 路径需要用真实 Key 再走一次。

**证据**：`docs/screenshot.png`；界面运行在 `http://127.0.0.1:5000`；数据文件 `var/ui_preview.db`（已在 `.gitignore` 中）。

## 9. 仍然存在的限制（22:30）

- 没有用真实 API Key 做联网联调；真实模型路径由 OpenAI 兼容客户端、假模型测试和错误路径测试覆盖，模型质量未知。
- 检索是词面匹配，会漏掉同义改写和跨段指代；如果继续做，下一步应是可选的嵌入检索，而不是替换现有核心。
- 不声称解决提示注入；当前通过“文本是数据”、无工具调用、服务端白名单校验和用户确认降低风险。
- 模型返回 Markdown 代码围栏包裹的 JSON（```json）当前会被判为非法；如果实际模型经常这样，应在协议里明确要求纯 JSON，或在服务端加严格、可测试的剥离规则。
- 单用户、本地运行、无备份和多端同步。

**结论**：这个小助手最重要的设计不是“接上大模型”，而是把**模型当作不可信的增强组件**：核心数据模型独立于模型，模型输出先校验、再预览、由用户确认，失败时能够降级。这一点比堆更多 AI 功能更适合两周课程项目，也更容易在答辩中讲清楚。
