"""Flask application factory and HTTP routes."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from flask import Flask, g, jsonify, render_template, request

from . import db
from .assistant import answer_question, extract_tasks
from .providers import DemoProvider, OpenAICompatibleProvider
from .validation import (
    AIUnavailableError,
    AppError,
    NotFoundError,
    ValidationError,
    NOTE_BODY_MAX,
    NOTE_TITLE_MAX,
    TODO_TITLE_MAX,
    MESSAGE_MAX,
    EXTRACT_TEXT_MAX,
    clean_text,
    parse_done,
    parse_due_date,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_env(path: str | Path) -> None:
    """Load a simple KEY=VALUE .env file without overwriting real environment values."""

    env_path = Path(path)
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _as_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _env_defaults() -> dict[str, Any]:
    return {
        "DATABASE": os.environ.get("DATABASE", "var/assistant.db"),
        "AI_API_KEY": os.environ.get("AI_API_KEY", ""),
        "AI_BASE_URL": os.environ.get("AI_BASE_URL", "https://api.deepseek.com/v1"),
        "AI_MODEL": os.environ.get("AI_MODEL", "deepseek-chat"),
        "AI_TIMEOUT_SECONDS": _as_float(os.environ.get("AI_TIMEOUT_SECONDS", "30"), 30.0),
        "AI_DEMO_MODE": _as_bool(os.environ.get("AI_DEMO_MODE", "0")),
        "PORT": _as_int(os.environ.get("PORT", "5000"), 5000),
    }


def create_app(
    config: dict[str, Any] | None = None, *, provider: Any | None = None
) -> Flask:
    """Create the web app.

    ``provider`` is an injection point for tests and demos. In normal use it is
    omitted and selected from the environment.
    """

    app = Flask(
        __name__,
        template_folder=str(PROJECT_ROOT / "templates"),
        static_folder=str(PROJECT_ROOT / "static"),
    )
    app.config.from_mapping(_env_defaults())
    if config:
        app.config.update(config)
    app.json.ensure_ascii = False

    database = str(app.config["DATABASE"])
    if database != ":memory:":
        db_path = Path(database).expanduser()
        if not db_path.is_absolute():
            db_path = PROJECT_ROOT / db_path
        app.config["DATABASE"] = str(db_path)

    conn = db.connect(app.config["DATABASE"])
    db.init_schema(conn)
    conn.close()

    ai_key = str(app.config.get("AI_API_KEY") or "").strip()
    if provider is not None:
        selected_provider = provider
    elif _as_bool(app.config.get("AI_DEMO_MODE")):
        selected_provider = DemoProvider()
    elif ai_key:
        selected_provider = OpenAICompatibleProvider(
            api_key=ai_key,
            base_url=str(app.config.get("AI_BASE_URL") or "https://api.deepseek.com/v1"),
            model=str(app.config.get("AI_MODEL") or "deepseek-chat"),
            timeout_seconds=_as_float(app.config.get("AI_TIMEOUT_SECONDS"), 30.0),
        )
    else:
        selected_provider = None

    if selected_provider is None:
        mode = "none"
    elif _as_bool(app.config.get("AI_DEMO_MODE")):
        mode = "demo"
    else:
        mode = "model"

    app.extensions["ai_provider"] = selected_provider
    app.extensions["ai_mode"] = mode

    def get_db() -> Any:
        if "db" not in g:
            g.db = db.connect(app.config["DATABASE"])
        return g.db

    def get_provider() -> Any | None:
        return app.extensions.get("ai_provider")

    @app.teardown_appcontext
    def close_db(_exc: BaseException | None) -> None:
        conn_in_g = g.pop("db", None)
        if conn_in_g is not None:
            conn_in_g.close()

    def json_body() -> dict[str, Any]:
        payload = request.get_json(silent=True)
        return payload if isinstance(payload, dict) else {}

    @app.errorhandler(AppError)
    def handle_app_error(exc: AppError):
        return jsonify({"error": str(exc), "code": exc.code}), exc.status_code

    @app.errorhandler(413)
    def handle_too_large(_exc: Any):
        return jsonify({"error": "请求体过大", "code": "payload_too_large"}), 413

    @app.after_request
    def add_safety_headers(response: Any):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:"
        )
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/health")
    def health():
        active_provider = get_provider()
        return jsonify(
            {
                "ok": True,
                "ai": {
                    "available": active_provider is not None,
                    "mode": app.extensions.get("ai_mode", "none"),
                    "model": getattr(active_provider, "model", None) if active_provider else None,
                },
                "counts": db.counts(get_db()),
            }
        )

    # ------------------------------------------------------------------
    # Notes
    # ------------------------------------------------------------------
    @app.get("/api/notes")
    def list_notes():
        return jsonify({"notes": db.list_notes(get_db())})

    @app.post("/api/notes")
    def create_note():
        payload = json_body()
        title = clean_text(payload.get("title"), "笔记标题", max_length=NOTE_TITLE_MAX)
        body = clean_text(
            payload.get("body", ""), "笔记正文", max_length=NOTE_BODY_MAX, required=False
        )
        return jsonify({"note": db.create_note(get_db(), title, body)}), 201

    @app.delete("/api/notes/<int:note_id>")
    def delete_note(note_id: int):
        if not db.delete_note(get_db(), note_id):
            raise NotFoundError("笔记不存在")
        return jsonify({"deleted": note_id})

    # ------------------------------------------------------------------
    # Todos
    # ------------------------------------------------------------------
    @app.get("/api/todos")
    def list_todos():
        return jsonify({"todos": db.list_todos(get_db())})

    @app.post("/api/todos")
    def create_todo():
        payload = json_body()
        title = clean_text(payload.get("title"), "待办标题", max_length=TODO_TITLE_MAX)
        due_date = parse_due_date(payload.get("due_date"))
        return jsonify({"todo": db.create_todo(get_db(), title, due_date)}), 201

    @app.patch("/api/todos/<int:todo_id>")
    def update_todo(todo_id: int):
        payload = json_body()
        if "done" not in payload:
            raise ValidationError("缺少 done 字段")
        todo = db.set_todo_done(get_db(), todo_id, parse_done(payload.get("done")))
        if todo is None:
            raise NotFoundError("待办不存在")
        return jsonify({"todo": todo})

    @app.delete("/api/todos/<int:todo_id>")
    def delete_todo(todo_id: int):
        if not db.delete_todo(get_db(), todo_id):
            raise NotFoundError("待办不存在")
        return jsonify({"deleted": todo_id})

    # ------------------------------------------------------------------
    # Chat
    # ------------------------------------------------------------------
    @app.get("/api/messages")
    def list_messages():
        return jsonify({"messages": db.list_messages(get_db(), limit=50)})

    @app.delete("/api/messages")
    def clear_messages():
        return jsonify({"deleted": db.clear_messages(get_db())})

    @app.post("/api/chat")
    def chat():
        active_provider = get_provider()
        if active_provider is None:
            raise AIUnavailableError(
                "未配置模型：笔记与待办仍可使用；对话需要配置 API Key 或开启演示模式"
            )
        payload = json_body()
        message = clean_text(payload.get("message"), "消息", max_length=MESSAGE_MAX)
        conn = get_db()
        answer, used_notes = answer_question(conn, active_provider, message)
        db.add_message(conn, "user", message)
        db.add_message(conn, "assistant", answer)
        return jsonify({"answer": answer, "used_notes": used_notes})

    # ------------------------------------------------------------------
    # Extraction
    # ------------------------------------------------------------------
    @app.post("/api/extract")
    def extract():
        active_provider = get_provider()
        if active_provider is None:
            raise AIUnavailableError(
                "未配置模型：笔记与待办仍可使用；抽取需要配置 API Key 或开启演示模式"
            )
        payload = json_body()
        text = clean_text(payload.get("text"), "待抽取文本", max_length=EXTRACT_TEXT_MAX)
        items, rejected = extract_tasks(active_provider, text)
        return jsonify({"items": items, "rejected": rejected})

    return app
