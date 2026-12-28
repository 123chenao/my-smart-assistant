"""Test doubles for the model providers."""

from __future__ import annotations

from typing import Callable


class FakeProvider:
    """Capture every prompt and return a canned answer or a function result."""

    def __init__(
        self,
        reply: str | Callable[[list[dict[str, str]]], str] = "这是来自假模型的回答。",
        *,
        model: str = "fake-model",
    ) -> None:
        self.reply = reply
        self.model = model
        self.calls: list[list[dict[str, str]]] = []

    def chat(self, messages: list[dict[str, str]]) -> str:
        self.calls.append([dict(message) for message in messages])
        if callable(self.reply):
            return self.reply(messages)
        return self.reply
