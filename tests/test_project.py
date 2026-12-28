"""Project-level safety and hygiene checks."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_safety_headers_on_page_and_api(app_factory):
    client = app_factory().test_client()

    page = client.get("/")
    assert page.status_code == 200
    assert page.headers["X-Content-Type-Options"] == "nosniff"
    assert page.headers["X-Frame-Options"] == "DENY"
    csp = page.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp

    api = client.get("/api/health")
    assert api.status_code == 200
    assert api.headers["Cache-Control"] == "no-store"


def test_frontend_uses_text_content_not_inner_html():
    script = (ROOT / "static" / "app.js").read_text(encoding="utf-8")
    for unsafe in ("innerHTML", "insertAdjacentHTML", "document.write"):
        assert unsafe not in script
    assert "textContent" in script

    page = (ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    assert "onclick=" not in page
    assert "onerror=" not in page.lower()


def test_example_env_has_no_secret_and_env_is_ignored():
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "AI_API_KEY=" in example
    assert "sk-" not in example

    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in ignored
    assert "!.env.example" in ignored


def test_no_inline_script_or_style_in_page():
    page = (ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    assert '<script src="/static/app.js"' in page
    assert "<script>" not in page
    assert "style=" not in page
