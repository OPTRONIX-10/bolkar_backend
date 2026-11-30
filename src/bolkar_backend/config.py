"""Settings from the environment. Every external key is optional; see `.env.example`."""

import os
from dataclasses import dataclass
from pathlib import Path

PACKAGE_DIR = Path(__file__).parent
PROJECT_DIR = PACKAGE_DIR.parents[1]


@dataclass(frozen=True)
class Settings:
    database: str
    official_code: str
    cors_origins: list[str]
    sarvam_key: str
    claude_model: str
    claude_enabled: bool


def load_settings() -> Settings:
    from dotenv import load_dotenv

    load_dotenv(PROJECT_DIR / ".env")
    env = os.environ.get
    return Settings(
        database=env("BOLKAR_DB", str(PROJECT_DIR / "bolkar.db")),
        official_code=env("BOLKAR_OFFICIAL_CODE", "block-office-demo"),
        cors_origins=env("BOLKAR_CORS_ORIGINS", "http://localhost:5173,http://localhost:5180").split(","),
        sarvam_key=env("SARVAM_API_KEY", ""),
        claude_model=env("BOLKAR_CLAUDE_MODEL", "claude-opus-5-5"),
        claude_enabled=bool(env("ANTHROPIC_API_KEY") or env("ANTHROPIC_AUTH_TOKEN")),
    )
