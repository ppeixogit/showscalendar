"""Local development entrypoint.

Reads ``.env`` (PORT, ADMIN_TOKEN, …) and serves the app on the configured
port with auto-reload:

    python run.py

Equivalent to ``uvicorn app.main:app --reload --port <PORT from .env>``.
"""
from __future__ import annotations

import uvicorn

from app import config

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=config.settings.port,
        reload=True,
    )
