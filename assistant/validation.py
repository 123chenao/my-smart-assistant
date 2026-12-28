"""Input and model-output validation.

Keeping validation in one module makes the limits visible in one place and makes
the same rules usable by the API, the assistant service and the tests.
"""

from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

NOTE_TITLE_MAX = 80
NOTE_BODY_MAX = 2000
TODO_TITLE_MAX = 80
MESSAGE_MAX = 2000
EXTRACT_TEXT_MAX = 3000
MAX_EXTRACTION_ITEMS = 10
ANSWER_MAX = 4000
MIN_YEAR = 2000
MAX_YEAR = 2100

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class AppError(Exception):
    """Base error carrying an HTTP status and a stable public code."""

    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, status_code: int | None = None, code: str | None = None):
        super().__init__(message)
        if status_code is not None:
            self.status_code = status_code
        if code is not None:
            self.code = code


class ValidationError(AppError):
    status_code = 400
    code = "validation_error"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class AIUnavailableError(AppError):
    status_code = 503
    code = "ai_unavailable"


class ModelOutputError(AppError):
    status_code = 502
    code = "bad_model_output"


class ProviderError(AppError):
    status_code = 502
    code = "provider_error"


def _normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _strip_control(text: str) -> str:
    return _CONTROL_RE.sub("", text)


def clean_text(
    value: Any,
    field: str,
    *,
    max_length: int,
    required: bool = True,
) -> str:
    """Normalize and bound a user-supplied text field."""

    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ValidationError(f"{field}必须是字符串")
    text = _strip_control(_normalize_newlines(value)).strip()
    if required and not text:
        raise ValidationError(f"{field}不能为空")
    if len(text) > max_length:
        raise ValidationError(f"{field}不能超过 {max_length} 个字符")
    return text


def parse_due_date(value: Any) -> str | None:
    """Accept only an ISO calendar date in a sensible year range."""

    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValidationError("截止日期必须是 YYYY-MM-DD 字符串")
    value = value.strip()
    if not _DATE_RE.match(value):
        raise ValidationError("截止日期必须使用 YYYY-MM-DD 格式")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError("截止日期不是真实存在的日期") from exc
    if not (MIN_YEAR <= parsed.year <= MAX_YEAR):
        raise ValidationError("截止日期超出支持范围")
    return parsed.isoformat()


def parse_done(value: Any) -> bool:
    if not isinstance(value, bool):
        raise ValidationError("done 必须是布尔值")
    return value


def parse_model_json(raw: Any) -> dict[str, Any]:
    """Parse a JSON object from a chat completion, rejecting prose and arrays."""

    if not isinstance(raw, str):
        raise ModelOutputError("模型返回内容不是文本")
    text = raw.strip()
    if not text:
        raise ModelOutputError("模型返回了空内容")

    # Models sometimes wrap JSON in a markdown code fence. We accept only that
    # one presentation wrapper; arbitrary prose is still rejected.
    if text.startswith("```"):
        if not text.endswith("```"):
            raise ModelOutputError("模型返回的 JSON 代码块不完整")
        first_newline = text.find("\n")
        if first_newline == -1:
            raise ModelOutputError("模型返回的 JSON 代码块不完整")
        text = text[first_newline + 1 : -3].strip()
        if not text:
            raise ModelOutputError("模型返回了空 JSON")

    try:
        payload = json.loads(text)
    except (TypeError, ValueError) as exc:
        raise ModelOutputError("模型没有返回合法 JSON") from exc
    if not isinstance(payload, dict):
        raise ModelOutputError("模型返回的 JSON 顶层必须是对象")
    return payload


def validate_extraction_payload(raw: Any) -> tuple[list[dict[str, Any]], int]:
    """Return (valid items, number of rejected items).

    The model is untrusted. A bad individual item is dropped and counted rather
    than silently repairing it; an invalid envelope or more than ten items is
    rejected as a whole.
    """

    payload = parse_model_json(raw)
    items = payload.get("items")
    if not isinstance(items, list):
        raise ModelOutputError("模型返回的 JSON 缺少 items 数组")
    if len(items) > MAX_EXTRACTION_ITEMS:
        raise ModelOutputError("模型返回超过 10 条待办，已拒绝")

    valid: list[dict[str, Any]] = []
    rejected = 0
    for item in items:
        if not isinstance(item, dict):
            rejected += 1
            continue
        try:
            title = clean_text(item.get("title"), "待办标题", max_length=TODO_TITLE_MAX)
            due_date = parse_due_date(item.get("due_date"))
        except ValidationError:
            rejected += 1
            continue
        valid.append({"title": title, "due_date": due_date})
    return valid, rejected


def validate_answer(raw: Any) -> str:
    """Normalize and bound a chat answer, rejecting empty or huge output."""

    if not isinstance(raw, str):
        raise ModelOutputError("模型返回内容不是文本")
    text = _strip_control(_normalize_newlines(raw)).strip()
    if not text:
        raise ModelOutputError("模型返回了空回答")
    if len(text) > ANSWER_MAX:
        raise ModelOutputError(f"模型回答超过 {ANSWER_MAX} 个字符，已拒绝")
    return text
