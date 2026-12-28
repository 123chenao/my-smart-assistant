"""Acceptance tests mapped to docs/spec.md (F1-F6)."""

from __future__ import annotations

import json

from tests.fakes import FakeProvider


def add_note(client, title: str, body: str = "") -> dict:
    response = client.post("/api/notes", json={"title": title, "body": body})
    assert response.status_code == 201, response.get_data(as_text=True)
    return response.get_json()["note"]


def test_f1_notes_crud_without_model(app_factory):
    client = app_factory().test_client()

    assert client.get("/api/health").get_json()["ai"]["mode"] == "none"
    first = add_note(client, "特征金字塔", "自顶向下融合多尺度特征。")
    second = add_note(client, "考试安排", "下周三期中测验。")

    response = client.get("/api/notes")
    assert response.status_code == 200
    notes = response.get_json()["notes"]
    assert [note["title"] for note in notes] == ["考试安排", "特征金字塔"]
    assert notes[0]["id"] == second["id"]
    assert notes[1]["body"] == "自顶向下融合多尺度特征。"

    response = client.delete(f"/api/notes/{first['id']}")
    assert response.status_code == 200
    assert response.get_json()["deleted"] == first["id"]
    remaining = client.get("/api/notes").get_json()["notes"]
    assert [note["title"] for note in remaining] == ["考试安排"]


def test_f2_todos_crud_and_toggle_without_model(app_factory):
    client = app_factory().test_client()
    response = client.post(
        "/api/todos", json={"title": "提交实验报告", "due_date": "2026-12-31"}
    )
    assert response.status_code == 201
    todo = response.get_json()["todo"]
    assert todo["done"] == 0
    assert todo["due_date"] == "2026-12-31"

    listed = client.get("/api/todos").get_json()["todos"]
    assert [(item["title"], item["done"]) for item in listed] == [("提交实验报告", 0)]

    response = client.patch(f"/api/todos/{todo['id']}", json={"done": True})
    assert response.status_code == 200
    assert response.get_json()["todo"]["done"] == 1
    assert client.get("/api/todos").get_json()["todos"][0]["done"] == 1

    response = client.patch(f"/api/todos/{todo['id']}", json={"done": False})
    assert response.status_code == 200
    assert response.get_json()["todo"]["done"] == 0

    response = client.delete(f"/api/todos/{todo['id']}")
    assert response.status_code == 200
    assert client.get("/api/todos").get_json()["todos"] == []


def test_f3_chat_with_model_persists_history(app_factory):
    provider = FakeProvider("根据笔记，特征金字塔用于融合多尺度特征。")
    client = app_factory(provider=provider).test_client()
    add_note(client, "特征金字塔", "通过横向连接把高层语义传给浅层。")

    response = client.post("/api/chat", json={"message": "特征金字塔是做什么的？"})
    assert response.status_code == 200
    payload = response.get_json()
    assert "多尺度" in payload["answer"]
    assert payload["used_notes"][0]["title"] == "特征金字塔"

    history = client.get("/api/messages").get_json()["messages"]
    assert [(item["role"], item["content"]) for item in history] == [
        ("user", "特征金字塔是做什么的？"),
        ("assistant", "根据笔记，特征金字塔用于融合多尺度特征。"),
    ]
    assert len(provider.calls) == 1


def test_f4_chat_retrieves_relevant_note(app_factory):
    provider = FakeProvider("笔记中提到，特征金字塔通过多尺度融合帮助小目标检测。")
    client = app_factory(provider=provider).test_client()
    add_note(client, "特征金字塔的原理", "通过自顶向下路径和横向连接融合多尺度特征。")
    add_note(client, "考试安排", "下周三进行期中测验，请带计算器。")
    add_note(client, "论文阅读", "注意力机制可以重新标定通道响应。")
    add_note(client, "实验一", "在 COCO 子集上比较数据增强策略。")

    response = client.post("/api/chat", json={"message": "特征金字塔有什么作用？"})
    assert response.status_code == 200
    payload = response.get_json()
    assert [note["title"] for note in payload["used_notes"]] == ["特征金字塔的原理"]
    system_prompt = provider.calls[0][0]["content"]
    assert "特征金字塔的原理" in system_prompt
    assert "通过自顶向下路径和横向连接融合多尺度特征。" in system_prompt
    assert "考试安排" not in system_prompt


def test_f5_extract_preview_then_confirm(app_factory):
    provider = FakeProvider(
        json.dumps(
            {
                "items": [
                    {"title": "提交实验报告", "due_date": "2026-12-31"},
                    {"title": "复习期中测验", "due_date": None},
                ]
            },
            ensure_ascii=False,
        )
    )
    client = app_factory(provider=provider).test_client()

    response = client.post(
        "/api/extract", json={"text": "本周五前提交实验报告；下周三复习期中测验。"}
    )
    assert response.status_code == 200
    payload = response.get_json()
    assert [item["title"] for item in payload["items"]] == ["提交实验报告", "复习期中测验"]
    assert payload["rejected"] == 0
    # The preview is not persisted until the user confirms.
    assert client.get("/api/todos").get_json()["todos"] == []

    for item in payload["items"]:
        response = client.post("/api/todos", json=item)
        assert response.status_code == 201
    todos = client.get("/api/todos").get_json()["todos"]
    assert {todo["title"] for todo in todos} == {"提交实验报告", "复习期中测验"}


def test_f6_health_modes_and_no_secrets(app_factory):
    secret = "sk-test-should-never-leak"
    none_client = app_factory().test_client()
    demo_client = app_factory(
        config={"AI_DEMO_MODE": True, "AI_API_KEY": secret}
    ).test_client()
    model_client = app_factory(
        provider=FakeProvider("ok"),
        config={"AI_API_KEY": secret},
    ).test_client()

    expected = [(none_client, "none"), (demo_client, "demo"), (model_client, "model")]
    for client, mode in expected:
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.get_json()
        assert data["ai"]["mode"] == mode
        assert data["ai"]["available"] is (mode != "none")
        assert secret not in response.get_data(as_text=True)


def test_note_persists_across_app_restart(app_factory, tmp_path):
    database = str(tmp_path / "persist.db")
    first_app = app_factory(database=database)
    first_client = first_app.test_client()
    created = add_note(first_client, "持久化笔记", "重启后仍应存在。")
    first_client.delete(f"/api/notes/{created['id']}")  # exercise the delete path too
    kept = add_note(first_client, "保留笔记", "这条要留到重启之后。")

    second_client = app_factory(database=database).test_client()
    notes = second_client.get("/api/notes").get_json()["notes"]
    assert [(note["title"], note["body"]) for note in notes] == [
        ("保留笔记", "这条要留到重启之后。")
    ]
    assert notes[0]["id"] == kept["id"]


def test_no_model_core_works_but_ai_returns_503(app_factory):
    client = app_factory().test_client()
    assert client.post("/api/notes", json={"title": "无模型笔记"}).status_code == 201
    assert client.post("/api/todos", json={"title": "无模型待办"}).status_code == 201

    chat = client.post("/api/chat", json={"message": "你好"})
    assert chat.status_code == 503
    assert "笔记" in chat.get_json()["error"]
    extract = client.post("/api/extract", json={"text": "待办：周日前提交报告"})
    assert extract.status_code == 503
    assert "模型" in extract.get_json()["error"]
