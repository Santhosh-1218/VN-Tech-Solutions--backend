from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded securely from environment variables."""

    app_name: str = Field(default="VN Tech Solutions API")
    environment: str = Field(default="development")
    debug: bool = Field(default=False)

    database_url: str = Field(default="sqlite:///./vn_tech.db")
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174,https://vntechsolutions.vercel.app,https://vn-admin-lake.vercel.app"
    )

    rate_limit_enabled: bool = Field(default=True)
    rate_limit_window_seconds: int = Field(default=60)
    rate_limit_max_requests: int = Field(default=60)
    rate_limit_write_max_requests: int = Field(default=12)

    smtp_enabled: bool = Field(default=False)
    smtp_host: str = Field(default="smtp.gmail.com")
    smtp_port: int = Field(default=587)
    smtp_use_tls: bool = Field(default=True)
    smtp_username: str = Field(default="")
    smtp_password: str = Field(default="")
    smtp_from_email: str = Field(default="nareshvaddeboina2@gmail.com")
    smtp_from_name: str = Field(default="VN Tech Solutions")
    owner_notification_email: str = Field(default="nareshvaddeboina2@gmail.com")

    business_name: str = Field(default="VN Tech Solutions")
    business_tagline: str = Field(default="Smart Technology... Smarter Support...")
    business_proprietor: str = Field(default="V. Naresh")
    business_primary_phone: str = Field(default="8106739095")
    business_secondary_phone: str = Field(default="7075839095")
    business_address: str = Field(
        default="6-131, Ajay Nagar Colony Main Road, Near Masjid, Penamaluru Bus Stand, Vijayawada – 521139"
    )

    admin_username: str = Field(default="naresh")
    admin_password: str = Field(default="ChangeMeVNTech!2026")
    admin_secret_key: str = Field(default="dev-only-change-this-secret-key-before-production-use")
    admin_token_expire_minutes: int = Field(default=480)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
