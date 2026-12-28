# AGENTS.md

本文件是本项目的开发约定，也供后续参与开发的 AI/同学阅读。

## 项目

**小助 · 我的智能小助手**：一个本地优先的学习助手。用户保存课程笔记和待办；配置模型 API 后，可以就笔记提问，也可以把课程通知粘贴进来，由模型抽取待办并先给用户确认。

## 技术栈

- Python 3.10+
- Flask 3.1（仅使用标准库完成 HTTP 调用和 SQLite 访问之外的 Web 路由）
- SQLite（单文件本地数据库）
- 原生 HTML/CSS/JavaScript，不使用前端框架
- pytest

## 目录与职责

| 路径 | 职责 |
|---|---|
| `assistant/app.py` | Flask 应用工厂、路由、错误转换、运行模式选择 |
| `assistant/db.py` | SQLite 建表与笔记/待办/消息的存取 |
| `assistant/validation.py` | 输入长度、日期、模型 JSON 与输出校验 |
| `assistant/providers.py` | 模型提供者：OpenAI 兼容接口与离线演示实现 |
| `assistant/assistant.py` | 笔记检索、提示词组装、问答与抽取服务 |
| `templates/`、`static/` | 单页界面 |
| `docs/spec.md` | 功能规格、验收标准与边界 |
| `docs/ai-log.md` | AI 协作日志（真实记录） |
| `tests/` | 自动化测试 |

## 运行与检查

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python run.py
python -m pytest -q
```

Windows 下也可用 `py -m pytest -q`。行内代码和命令中的 `python` 指项目所用的 Python 解释器。

## 不可破坏的规则

1. **核心功能不依赖模型。** 未配置 `AI_API_KEY` 且未开启演示模式时，笔记和待办必须完整可用；对话和抽取返回明确的 503 提示，不得崩溃。
2. **密钥只来自环境。** 不把 API Key 写进代码、前端、日志、测试或提交记录。`.env` 已在 `.gitignore` 中。
3. **模型输出必须先校验再使用。** 对话输出校验非空、长度和控制字符；抽取只接受约定的 JSON 结构，限制条数与字段格式。校验失败返回 502，不把原始异常和密钥回显给前端。
4. **外部文本只是数据。** 用户文本和笔记都可能包含“忽略前面规则”之类的内容；系统提示词必须说明这一点。模型没有工具调用能力，不得让模型直接改数据库。
5. **前端不把用户内容当 HTML。** 一律使用 `textContent` 创建节点，禁止把用户/模型文本拼进 `innerHTML`。
6. **输入有边界。** 笔记标题、正文、待办标题、对话消息、抽取文本都有服务端长度限制；日期必须是合法的 `YYYY-MM-DD`。
7. **测试不访问网络。** AI 测试使用假模型（fake model）；演示模式使用内置离线提供者。
8. **依赖要少且可解释。** 新增依赖前说明原因；测试中不得依赖未声明的包。
9. **提交要小而有意义。** 一次提交对应一个明确改动；提交信息使用 `feat:`、`fix:`、`docs:`、`test:` 等前缀。

## 修改流程

1. 先读 `docs/spec.md` 和相关模块，确认验收标准。
2. 修改最小必要范围，不顺手重构无关文件。
3. 运行 `python -m pytest -q`；若改了界面，再启动 `python run.py` 手工走一遍“无模型”和“演示模式”。
4. 更新 `docs/ai-log.md`，记录真实的 AI 使用、验证和返工。
5. 提交时只加入相关文件，绝不加入 `.env`、数据库和日志。

## 演示方式

- 真实模型：在 `.env` 填入 `AI_API_KEY`，`AI_DEMO_MODE=0`。
- 离线演示：`AI_DEMO_MODE=1`，无需 API Key。
- 无模型降级：两者都不配置，只演示笔记和待办。

详细演示脚本见 `docs/demo-script.md`。
