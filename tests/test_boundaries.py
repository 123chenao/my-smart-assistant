"""Boundary tests for inputs and resource errors."""

from __future__ import annotations

import json

from tests.fakes import FakeProvider


def _extraction_reply(count: int) -> str:
    return json.dumps(
        {
            "items": [
                {"title": f"模型任务{i}", "due_date": None} for i in range(count)
            ]
        },
        ensure_ascii=False,
    )


def test_note_validation_boundaries(app_factory):
    client = app_factory().test_client()

    assert client.post("/api/notes", json={"title": " "}).status_code == 400
    assert client.post("/api/notes", json={"title": "t" * 81}).status_code == 400
    assert client.post(
        "/api/notes", json={"title": "标题", "body": "b" * 2001}
    ).status_code == 400

    assert client.post("/api/notes", json={"title": "t" * 80}).status_code == 201
    assert client.post(
        "/api/notes", json={"title": "标题", "body": "b" * 2000}
    ).status_code == 201
    assert len(client.get("/api/notes").get_json()["notes"]) == 2


def test_todo_due_date_boundaries(app_factory):
    client = app_factory().test_client()

    for due_date in [
        "1999-12-31",
        "2101-01-01",
        "2025-02-30",
        "2025/01/01",
        "2025-1-1",
        "not-a-date",
    ]:
        response = client.post(
            "/api/todos", json={"title": "日期测试", "due_date": due_date}
        )
        assert response.status_code == 400, due_date

    for due_date in ["2000-01-01", "2026-02-28", "2028-02-29", "2100-12-31"]:
        response = client.post(
            "/api/todos", json={"title": "日期测试", "due_date": due_date}
        )
        assert response.status_code == 201, due_date
        assert response.get_json()["todo"]["due_date"] == due_date

    response = client.post("/api/todos", json={"title": "无日期", "due_date": ""})
    assert response.status_code == 201
    assert response.get_json()["todo"]["due_date"] is None


def test_todo_done_must_be_boolean(app_factory):
    client = app_factory().test_client()
    todo = client.post("/api/todos", json={"title": "完成状态"}).get_json()["todo"]

    for payload in [{}, {"done": "yes"}, {"done": 1}, {"done": None}]:
        response = client.patch(f"/api/todos/{todo['id']}", json=payload)
        assert response.status_code == 400, payload


def test_chat_input_boundaries(app_factory):
    provider = FakeProvider("收到。")
    client = app_factory(provider=provider).test_client()

    for message in ["", "   ", "x" * 2001]:
        response = client.post("/api/chat", json={"message": message})
        assert response.status_code == 400, len(message or "")
    assert provider.calls == []

    response = client.post("/api/chat", json={"message": "x" * 2000})
    assert response.status_code == 200
    assert len(provider.calls) == 1


def test_extract_item_count_and_text_boundaries(app_factory):
    eleven = FakeProvider(_extraction_reply(11))
    client = app_factory(provider=eleven).test_client()

    response = client.post("/api/extract", json={"text": "x" * 3001})
    assert response.status_code == 400
    assert eleven.calls == []

    response = client.post("/api/extract", json={"text": "x" * 3000})
    assert response.status_code == 502
    assert len(eleven.calls) == 1

    ten = FakeProvider(_extraction_reply(10))
    client = app_factory(provider=ten).test_client()
    response = client.post("/api/extract", json={"text": "x" * 3000})
    assert response.status_code == 200
    payload = response.get_json()
    assert len(payload["items"]) == 10
    assert payload["rejected"] == 0


def test_extract_empty_text_is_rejected_without_calling_model(app_factory):
    provider = FakeProvider(_extraction_reply(1))
    client = app_factory(provider=provider).test_client()

    for text in ["", "   "]:
        response = client.post("/api/extract", json={"text": text})
        assert response.status_code == 400
    assert provider.calls == []


def test_missing_resources_return_404(app_factory):
    client = app_factory().test_client()
    todo = client.post("/api/todos", json={"title": "临时待办"}).get_json()["todo"]

    for method, path, payload in [
        ("DELETE", "/api/notes/999999", None),
        ("DELETE", "/api/todos/999999", None),
        ("PATCH", "/api/todos/999999", {"done": True}),
    ]:
        response = client.open(path, method=method, json=payload)
        assert response.status_code == 404, (method, path)

    response = client.patch(f"/api/todos/{todo['id']}", json={"done": True})
    assert response.status_code == 200
    assert response.get_json()["todo"]["done"] == 1
