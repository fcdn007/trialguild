"""后端运行时配置：与仓库根目录 .env 共用一套变量。"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> 仓库根
ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "MedAgent API"
    host: str = "127.0.0.1"
    port: int = 8000

    # 前端 dev server 允许的来源
    cors_origins: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ]

    # 流水线产物目录（PNG / final_criteria.txt / results.json / last_run.json）
    artifacts_dir: Path = ROOT / "outputs"

    # SSE 心跳间隔（秒）
    sse_heartbeat_seconds: float = 15.0

    @property
    def root(self) -> Path:
        return ROOT


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
