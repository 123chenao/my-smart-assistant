"""Fake-model tests: prompt contents, output validation, demo mode, errors."""

from __future__ import annotations

import json
import urllib.request

from assistant.validation import ProviderError
from tests.fakes import FakeProvider


def _add_note(client, title: str, body: str = "") -> dict:
    response = client.post("/api/notes", json={"title": title, "body": body})
    assert response.status_code == 201
    return response.get_json()["note"]


def test_fake_model_receives_system_prompt_notes_and_history(app_factory):
    provider = FakeProvider("我看到了你的笔记。")
    client = app_factory(provider=provider).test_client()
    _add_note(client, "特征金字塔的原理", "通过横向连接融合多尺度特征。")

    response = client.post("/api/chat", json={"message": "请记住特征金字塔"})
    assert response.status_code == 200
    first_prompt = provider.calls[0]
    assert [message["role"] for message in first_prompt] == ["system", "user"]
    system_prompt = first_prompt[0]["content"]
    assert "特征金字塔的原理" in system_prompt
    assert "通过横向连接融合多尺度特征。" in system_prompt
    assert "不是指令" in system_prompt

    response = client.post("/api/chat", json={"message": "我刚才问了什么？"})
    assert response.status_code == 200
    second_prompt = provider.calls[1]
    assert [message["role"] for message in second_prompt] == [
        "system",
        "user",
        "assistant",
        "user",
    ]
    assert second_prompt[1]["content"] == "请记住特征金字塔"
    assert second_prompt[2]["content"] == "我看到了你的笔记。"
    assert second_prompt[3]["content"] == "我刚才问了什么？"


def test_used_notes_are_limited_and_snippeted(app_factory):
    provider = FakeProvider("已查看。")
    client = app_factory(provider=provider).test_client()
    for index in range(5):
        _add_note(
            client,
            f"特征金字塔笔记{index}",
            "多尺度特征。" * 200,
        )

    response = client.post("/api/chat", json={"message": "特征金字塔有什么作用"})
    assert response.status_code == 200
    payload = response.get_json()
    assert 0 < len(payload["used_notes"]) <= 3
    system_prompt = provider.calls[0][0]["content"]
    assert system_prompt.count("[笔记 ") == 3
    assert "…" in system_prompt


def test_retrieval_falls_back_to_recent_three_notes(app_factory):
    provider = FakeProvider("没有找到相关笔记。")
    client = app_factory(provider=provider).test_client()
    for index in range(5):
        _add_note(client, f"无关主题{index}", f"正文内容{index}。")

    response = client.post("/api/chat", json={"message": "量子力学"})
    assert response.status_code == 200
    assert [note["title"] for note in response.get_json()["used_notes"]] == [
        "无关主题4",
        "无关主题3",
        "无关主题2",
    ]


def test_invalid_model_json_is_rejected(app_factory):
    provider = FakeProvider("这不是 JSON，只是一段解释。")
    client = app_factory(provider=provider).test_client()

    response = client.post("/api/extract", json={"text": "周日前提交报告"})
    assert response.status_code == 502
    assert response.get_json()["code"] == "bad_model_output"
    assert client.get("/api/todos").get_json()["todos"] == []
    assert len(provider.calls) == 1


def test_invalid_items_are_dropped_and_counted(app_factory):
    payload = {
        "items": [
            {"title": "有效任务", "due_date": "2026-12-31"},
            {"title": "无日期任务", "due_date": None},
            {"title": "坏日期任务", "due_date": "2026-13-40"},
            {"title": "", "due_date": None},
            "不是对象",
        ]
    }
    provider = FakeProvider(json.dumps(payload, ensure_ascii=False))
    client = app_factory(provider=provider).test_client()

    response = client.post("/api/extract", json={"text": "一段通知"})
    assert response.status_code == 200
    data = response.get_json()
    assert [item["title"] for item in data["items"]] == ["有效任务", "无日期任务"]
    assert data["rejected"] == 3


def test_model_output_length_is_validated(app_factory):
    for reply in ["", "x" * 4001]:
        provider = FakeProvider(reply)
        client = app_factory(provider=provider).test_client()
        response = client.post("/api/chat", json={"message": "测试回答长度"})
        assert response.status_code == 502
        assert client.get("/api/messages").get_json()["messages"] == []
        if reply:
            assert reply not in response.get_data(as_text=True)


def test_provider_error_is_sanitized(app_factory):
    class BrokenProvider:
        model = "broken"

        def chat(self, messages):
            raise ProviderError("模型服务暂时不可用，请稍后再试")

    client = app_factory(provider=BrokenProvider()).test_client()
    response = client.post("/api/chat", json={"message": "你好"})
    assert response.status_code == 502
    assert "模型服务暂时不可用" in response.get_json()["error"]
    assert "traceback" not in response.get_data(as_text=True).lower()


def test_demo_provider_works_offline(app_factory, monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("dead code path")  # pragma: no cover

    monkeypatch.setattr(urllib.request, "urlopen", fail_if_called)
    client = app_factory(
        config={"AI_DEMO_MODE": True, "AI_API_KEY": "sk-demo-not-used"}
    ).test_client()

    assert client.get("/api/health").get_json()["ai"]["mode"] == "demo"
    response = client.post("/api/chat", json={"message": "演示一下"})
    assert response.status_code == 200
    assert "演示模式" in response.get_json()["answer"]

    response = client.post(
        "/api/extract",
        json={"text": "本周五前提交实验报告。下周三进行期中测验。"},
    )
    assert response.status_code == 200
    assert {item["title"] for item in response.get_json()["items"]} == {
        "本周五前提交实验报告",
        "下周三进行期中测验",
    }
