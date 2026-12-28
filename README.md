# 小助 · 我的智能小助手

一个本地优先的学习助手：保存课程笔记和待办；配置模型后，可以基于自己的笔记提问，也可以把课程通知抽取成待办预览，确认后再写入。

> 当前状态：项目脚手架、规格与开发约定已建立，功能实现与测试正在进行。

## 快速开始

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python run.py
```

打开 <http://127.0.0.1:5000>。

- **无模型**：不填写 `AI_API_KEY`，也不要开启演示模式；笔记与待办可用，对话/抽取会显示未配置提示。
- **离线演示**：在 `.env` 中设置 `AI_DEMO_MODE=1`，无需 API Key。
- **真实模型**：在 `.env` 中填写 `AI_API_KEY`，并按需修改 `AI_BASE_URL`、`AI_MODEL`，保持 `AI_DEMO_MODE=0`。

## 测试

```powershell
python -m pytest -q
```

## 文档

- [功能规格与验收](docs/spec.md)
- [开发约定](AGENTS.md)
- [AI 协作日志](docs/ai-log.md)（待补充）

## 目录

```text
assistant/      Flask 应用、数据层、校验、模型提供者与检索服务
templates/      单页界面
static/         样式与脚本
tests/          验收、边界与假模型测试
docs/           规格、AI 日志、演示脚本
```
