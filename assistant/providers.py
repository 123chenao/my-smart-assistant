"""Model providers.

The rest of the application only depends on ``chat(messages) -> str``. Tests
inject a fake provider; the classroom demo can use the offline provider; real
use goes through an OpenAI-compatible endpoint.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from datetime import date
from typing import Any

from .validation import ProviderError

_DEMO_DATE_RE = re.compile(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})日?")
_DEMO_SEGMENT_RE = re.compile(r"[\n。；;]+")
_DEMO_BULLET_RE = re.compile(r"^\s*(?:[-*•]|\d+[.、)])\s*")


class OpenAICompatibleProvider:
    """Call a /chat/completions endpoint using only the standard library."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: float = 30.0,
    ) -> None:
        if not api_key:
            raise ValueError("api_key 不能为空")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    def chat(self, messages: list[dict[str, str]]) -> str:
        if not messages:
            raise ProviderError("发送给模型的消息不能为空")

        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
            "stream": False,
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                body = response.read(2_000_000)
        except urllib.error.HTTPError as exc:
            detail = _error_detail(exc)
            raise ProviderError(f"模型服务返回 HTTP {exc.code}{detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ProviderError("连接模型服务失败，请检查网络、Base URL 和 API Key 配置") from exc

        try:
            data = json.loads(body.decode("utf-8", errors="replace"))
        except ValueError as exc:
            raise ProviderError("模型服务返回了无法解析的响应") from exc

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("模型响应格式异常，缺少 choices[0].message.content") from exc
        if not isinstance(content, str):
            raise ProviderError("模型响应中的回答不是文本")
        return content


def _error_detail(exc: urllib.error.HTTPError) -> str:
    """Extract a short, safe error message without echoing credentials."""

    try:
        raw = exc.read(1000).decode("utf-8", errors="replace")
        data = json.loads(raw)
        message = data.get("error", {}).get("message")
        if isinstance(message, str) and message.strip():
            return f"：{message.strip()[:300]}"
    except Exception:  # noqa: BLE001 - error reporting must never hide the HTTP error
        pass
    return ""


class DemoProvider:
    """Offline stand-in for classroom demos and smoke tests.

    It is deliberately deterministic and never opens a socket. It is not a
    language model: its job is to let the full UI flow be demonstrated without
    a key or internet access.
    """

    model = "demo-offline"

    def chat(self, messages: list[dict[str, str]]) -> str:
        system = messages[0]["content"] if messages else ""
        user = messages[-1]["content"] if messages else ""

        if "TASK:EXTRACT" in system:
            text = _marked_text(user)
            return json.dumps({"items": _demo_extract(text)}, ensure_ascii=False)

        question = user.strip().replace("\n", " ")[:100]
        note_count = system.count("[笔记 ")
        todo_count = system.count("[待办 ")
        return (
            f"（演示模式）我收到了你的问题：“{question}”。"
            f"当前参考资料包含 {note_count} 条笔记和 {todo_count} 条待办；"
            "这是离线演示回答，没有调用真实模型。配置真实 API 后，我会依据这些资料回答。"
        )


def _marked_text(user_prompt: str) -> str:
    match = re.search(r"<<<TEXT\n(.*?)\nTEXT>>>", user_prompt, flags=re.DOTALL)
    return match.group(1) if match else user_prompt


def _demo_date(segment: str) -> str | None:
    match = _DEMO_DATE_RE.search(segment)
    if not match:
        return None
    year, month, day = (int(part) for part in match.groups())
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def _demo_extract(text: str) -> list[dict[str, Any]]:
    """Extract a few plausible todos from a notice using simple rules."""

    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_segment in _DEMO_SEGMENT_RE.split(text):
        segment = _DEMO_BULLET_RE.sub("", raw_segment).strip()
        segment = re.sub(r"^(?:待办|任务|作业)[:：]\s*", "", segment)
        if not (3 <= len(segment) <= 120):
            continue
        title = segment[:80]
        if title in seen:
            continue
        seen.add(title)
        items.append({"title": title, "due_date": _demo_date(segment)})
        if len(items) == 5:
            break
    return items
