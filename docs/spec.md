# 小助 · 我的智能小助手：规格与验收

版本：1.0  
日期：2026-12-28  
规模：1 人，2 周课程实践

## 1. 问题

课程笔记、群通知、作业要求分散在聊天记录、纸面和不同文件里。学生需要一个能快速记录、又能把“记了什么”找回来的本地工具。现有笔记软件的 AI 功能通常要求把全部内容上传到云端，且一旦模型不可用，连基本记录也做不了。

本项目的目标是做一个**本地优先、模型可选**的学习助手：

- 没有模型时，笔记和待办完整可用；
- 配置模型后，可以基于自己的笔记回答问题；
- 可以把一段课程通知交给模型抽取待办，但只生成**预览**，由用户确认后才写入；
- 模型失败、超长、返回非 JSON 或越界值时，系统能拒绝并给出可理解的提示。

## 2. 用户与场景

主要用户是本人（课程学生）。典型场景：

1. 课后把一条重要知识点记成笔记，考试前检索、删除。
2. 把“下周三交实验报告”等事项记成待办，完成后勾选。
3. 复习时问“我之前记了哪些关于特征金字塔的内容？”，希望助手只依据已保存的笔记回答。
4. 把课程群通知整段粘贴进来，让助手抽取“要做什么、截止日期”，先看预览，再一键加入待办。

## 3. 用户故事

- **US1**：作为学生，我想快速记笔记并在需要时删除，以便整理课程重点。
- **US2**：作为学生，我想记录待办、设置截止日期并勾选完成，以便知道应交什么。
- **US3**：作为学生，我想基于自己的笔记提问，以便复习时快速找回信息。
- **US4**：作为学生，我想把课程通知抽取成待办预览，确认后才保存，以避免模型误记。

## 4. 功能需求与验收标准

### F1 笔记管理

支持创建、查看、删除笔记。标题必填，正文可选；数据持久化到本地 SQLite。无模型时同样可用。

验收：

- **A1.1** `POST /api/notes` 提交合法标题/正文返回 201，并返回新笔记。
- **A1.2** `GET /api/notes` 返回已保存笔记；顺序稳定（新笔记在前）。
- **A1.3** `DELETE /api/notes/<id>` 删除后不再出现在列表中。
- **A1.4** 空标题、超长标题/正文返回 400。
- **A1.5** 使用同一数据库重启应用，笔记仍然存在。
- **A1.6** 未配置模型时上述功能不受影响。

### F2 待办管理

支持创建、查看、完成/取消完成、删除待办，并可设置可选的截止日期。无模型时同样可用。

验收：

- **A2.1** `POST /api/todos` 提交标题和合法日期返回 201。
- **A2.2** `GET /api/todos` 返回待办及 `done` 状态。
- **A2.3** `PATCH /api/todos/<id>` 设置 `done` 后状态持久化。
- **A2.4** 删除后不再出现在列表中。
- **A2.5** 非法日期（如 `2026-02-30`、`2026/02/30`）返回 400。
- **A2.6** 未配置模型时上述功能不受影响。

### F3 本地对话

配置模型后，用户可以发送消息并获得回答。对话消息保存到本地；模型不可用时返回明确的 503，不崩溃。

验收：

- **A3.1** 注入假模型后，`POST /api/chat` 返回 200，包含回答。
- **A3.2** 成功轮次的用户消息和助手消息都保存，`GET /api/messages` 可读。
- **A3.3** 空消息、超长消息返回 400。
- **A3.4** 未配置模型时返回 503，错误信息说明仍可使用笔记和待办。
- **A3.5** 模型返回空字符串或超长文本时返回 502，不把原始异常暴露给前端。

### F4 笔记增强问答

对话时从已保存笔记中检索最多 3 条相关内容，将标题和正文片段放入系统提示词；没有相关命中时使用最近笔记。回答结果返回本次实际使用的笔记 id 和标题。

验收：

- **A4.1** 假模型收到的系统提示词包含相关笔记的标题和正文。
- **A4.2** 最多注入 3 条笔记，每条正文有长度上限。
- **A4.3** 没有任何相关命中时，注入最近 3 条笔记。
- **A4.4** 成功回答的响应包含 `used_notes`，不包含未使用的笔记。
- **A4.5** 系统提示词说明笔记文本只是数据、不是指令。

### F5 从文本抽取待办

用户可以粘贴通知文本，模型只返回约定 JSON；服务端校验后返回待办预览。预览不自动写入数据库，用户确认后逐条调用待办接口保存。

验收：

- **A5.1** 合法 JSON 返回 `items`（标题和可选日期）。
- **A5.2** 预览接口不写数据库；确认保存后才出现在待办列表。
- **A5.3** 模型返回非 JSON、JSON 字段缺失或类型错误时返回 502。
- **A5.4** 模型返回超过 10 条时整份拒绝并返回 502。
- **A5.5** 单条日期非法或标题超长时丢弃该条并在 `rejected` 中计数，其余合法条目仍可使用。
- **A5.6** 未配置模型时返回 503。
- **A5.7** 提示词声明输入文本是数据，不能改写抽取任务。

### F6 运行模式与安全

提供三种运行模式：真实模型、离线演示、无模型。密钥只来自环境；模型输出和用户输入都有边界；前端以纯文本展示用户和模型内容。

验收：

- **A6.1** `GET /api/health` 在三种模式下分别报告 `model`、`demo`、`none`，不返回 API Key。
- **A6.2** 无模型时笔记/待办可用，对话/抽取返回 503。
- **A6.3** `.env` 被 `.gitignore` 忽略，`/api/health` 和所有 API 响应中不出现密钥。
- **A6.4** 笔记标题/正文、待办标题、消息、抽取文本都有服务端长度上限。
- **A6.5** 模型输出经过非空、长度和控制字符校验；抽取输出经过结构、条数、日期和字段长度校验。
- **A6.6** 前端使用 `textContent` 创建消息/笔记/待办节点，不把内容拼进 HTML。
- **A6.7** 演示模式不联网，使用内置演示提供者可完成对话和抽取预览。

## 5. 约束

- 单用户、本地运行；默认监听 `127.0.0.1:5000`，不提供公网访问能力。
- Python 3.10+；Web 框架 Flask；数据库 SQLite；测试 pytest。
- 模型接口为 OpenAI 兼容的 `/chat/completions`，只需配置 Base URL、模型名和 API Key。
- 模型可能不可用、超时、返回格式错误；这些都属于正常运行工况，必须有明确降级。
- 不调用模型工具，不允许模型直接修改数据库；抽取结果必须经用户确认。
- 课程提交环境可能没有网络，必须提供离线演示模式。

## 6. 非目标

- 多用户注册、登录、权限和团队协作。
- 云同步、跨设备同步。
- 文件上传、OCR、网页抓取、联网搜索。
- 自动把抽取结果写入数据库，或让模型直接执行“删除/修改”等动作。
- 移动端原生应用或复杂前端框架。
- 针对大模型的完全防提示注入（本项目通过“文本是数据”、无工具调用和服务端校验降低风险，而不是声称彻底解决）。

## 7. 成功标准

1. 无 API Key 时，用户仍能完成笔记和待办的增删改查。
2. 配置模型或注入假模型后，可以基于笔记回答问题；回答使用的笔记可追溯。
3. 可以从通知文本抽取待办，并经过预览确认后写入。
4. 至少 3 个边界场景、1 个假模型场景有自动化测试；全部验收标准有对应测试。
5. 在 8 分钟答辩内能演示：核心可用、AI 增强、模型出错时的降级和输出校验。

## 8. 验收追踪

当前测试总数：**27**（验收 8、边界 7、假模型 8、项目检查 4）。测试不访问网络；AI 相关测试通过 `tests/fakes.py` 注入 `FakeProvider`。

| 验收组 | 主要测试 |
|---|---|
| F1 笔记 | `tests/test_acceptance.py::test_f1_notes_crud_without_model`；`test_note_persists_across_app_restart`；`tests/test_boundaries.py::test_note_validation_boundaries` |
| F2 待办 | `tests/test_acceptance.py::test_f2_todos_crud_and_toggle_without_model`；`tests/test_boundaries.py::test_todo_due_date_boundaries`；`test_todo_done_must_be_boolean` |
| F3 对话 | `tests/test_acceptance.py::test_f3_chat_with_model_persists_history`；`tests/test_boundaries.py::test_chat_input_boundaries`；`tests/test_fake_model.py::test_provider_error_is_sanitized` |
| F4 笔记问答 | `tests/test_acceptance.py::test_f4_chat_retrieves_relevant_note`；`tests/test_fake_model.py::test_fake_model_receives_system_prompt_notes_and_history`；`test_used_notes_are_limited_and_snippeted`；`test_retrieval_falls_back_to_recent_three_notes` |
| F5 抽取 | `tests/test_acceptance.py::test_f5_extract_preview_then_confirm`；`tests/test_boundaries.py::test_extract_item_count_and_text_boundaries`；`test_extract_empty_text_is_rejected_without_calling_model`；`tests/test_fake_model.py::test_invalid_model_json_is_rejected`；`test_invalid_items_are_dropped_and_counted` |
| F6 模式与安全 | `tests/test_acceptance.py::test_f6_health_modes_and_no_secrets`；`test_no_model_core_works_but_ai_returns_503`；`tests/test_fake_model.py::test_model_output_length_is_validated`；`test_demo_provider_works_offline`；`tests/test_project.py::test_safety_headers_on_page_and_api` |
| 前端安全 | `tests/test_project.py::test_frontend_uses_text_content_not_inner_html`；`test_no_inline_script_or_style_in_page`；`test_example_env_has_no_secret_and_env_is_ignored` |
| 缺失资源 | `tests/test_boundaries.py::test_missing_resources_return_404` |
