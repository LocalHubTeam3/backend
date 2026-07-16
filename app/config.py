from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    database_url: str = "sqlite:///./localhub.db"
    frontend_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    frontend_origin_regex: str = r"^http://[^/]+:517[3-9]$"
    data_dir: str = "data"
    openai_api_key: str = ""
    openai_model: str = "gpt-4.1-mini"
    kma_service_key: str = ""
    kma_short_service_key: str = ""
    kma_mid_service_key: str = ""
    external_api_timeout: float = 15.0
    seoul_api_key: str = ""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def data_path(self) -> Path:
        path = Path(self.data_dir)
        if not path.is_absolute():
            path = BACKEND_DIR / path
        return path.resolve()

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]


settings = Settings()
