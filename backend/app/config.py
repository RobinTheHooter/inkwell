"""Runtime configuration, read from environment variables with dev-friendly defaults."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DATABASE_URL = os.environ.get("DATABASE_URL", f"sqlite:///{BASE_DIR / 'data' / 'ajaia.db'}")

# Used to sign login tokens. Always set a real value in production (Render generates one).
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-insecure-secret")

# Shared password for the seeded demo accounts.
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "demo1234")

TOKEN_MAX_AGE_SECONDS = 60 * 60 * 24 * 7

# Built React app, served by FastAPI in production.
FRONTEND_DIST = Path(os.environ.get("FRONTEND_DIST", BASE_DIR.parent / "frontend" / "dist"))

MAX_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_CONTENT_CHARS = 1_000_000  # ~1 MB of HTML per document
MAX_TITLE_CHARS = 200
