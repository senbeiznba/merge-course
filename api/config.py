"""Все параметры приложения - переменные окружения (DEP-04, приложение А).

Без обязательной переменной процесс завершается с понятным сообщением, а не трассировкой.
"""

import sys
from typing import Literal

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    secret_key: str = Field(min_length=32)
    access_token_minutes: int = Field(default=15, ge=1, le=24 * 60)
    env: Literal["development", "production"] = "development"
    frontend_origin: str = "http://localhost:3000"
    graphql_introspection: bool = True
    sql_echo: bool = False

    admin_email: str | None = None
    admin_password: str | None = None

    ai_mode: Literal["mock", "live"] = "mock"
    openai_api_key: str = ""
    openai_base_url: str | None = None
    openai_model: str = "gpt-4o-mini"
    # для Gemini 2.5 Flash: "none" выключает «размышления», иначе они съедают лимит токенов ответа
    openai_reasoning_effort: str | None = None
    openai_embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = Field(default=1536, ge=16, le=3072)
    search_min_score: float = Field(default=0.22, ge=0.0, le=1.0)

    video_dir: str = "/data/videos"
    max_video_mb: int = Field(default=50, ge=1, le=2048)

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def max_video_bytes(self) -> int:
        return self.max_video_mb * 1024 * 1024

    @property
    def introspection_enabled(self) -> bool:
        return self.graphql_introspection and not self.is_production

    @property
    def sqlalchemy_url(self) -> str:
        # Драйвер psycopg 3: postgresql:// -> postgresql+psycopg://
        url = self.database_url
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        return url


def _load() -> Settings:
    try:
        return Settings()  # type: ignore[call-arg]
    except ValidationError as exc:
        lines = []
        for err in exc.errors():
            name = ".".join(str(p) for p in err["loc"]).upper()
            if err["type"] == "missing":
                lines.append(f"  {name}: переменная окружения не задана")
            else:
                lines.append(f"  {name}: {err['msg']}")
        print("Ошибка конфигурации, API не запущен:\n" + "\n".join(lines), file=sys.stderr)
        print("Скопируйте .env.example в .env и заполните значения.", file=sys.stderr)
        raise SystemExit(1) from None


settings = _load()
