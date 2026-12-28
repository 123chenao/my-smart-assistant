"""Entry point for the local study assistant."""

from __future__ import annotations

from pathlib import Path

from assistant.app import create_app, load_env

BASE_DIR = Path(__file__).resolve().parent


def main() -> None:
    load_env(BASE_DIR / ".env")
    app = create_app()
    app.run(
        host="127.0.0.1",
        port=int(app.config["PORT"]),
        debug=False,
        use_reloader=False,
    )


if __name__ == "__main__":
    main()
