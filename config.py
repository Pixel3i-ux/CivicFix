"""Central settings. Secrets come from a local .env file, never from the code."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_env_file():
    env = BASE_DIR / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


_load_env_file()


IS_PRODUCTION = bool(os.getenv("RENDER"))  # Render sets this variable automatically
if IS_PRODUCTION and not os.getenv("SECRET_KEY"):
    raise RuntimeError("SECRET_KEY must be set in the hosting dashboard before the site can start.")


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = IS_PRODUCTION  # cookies only over HTTPS when live
    DB_PATH = BASE_DIR / "database" / "civicfix.db"
    UPLOAD_DIR = BASE_DIR / "uploads"
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024  # 8 MB upload limit
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
    MAP_CENTER = (18.5204, 73.8567)  # default map view; change for your city
    DUPLICATE_RADIUS_M = 200
