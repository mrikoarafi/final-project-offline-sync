"""Konfigurasi aplikasi berbasis variabel lingkungan (environment variables).

Menghindari hardcoded credentials sesuai standar Clean Code Modul 14.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class AppConfig:
    """Menyimpan konfigurasi runtime aplikasi."""

    app_env: str
    db_path: str
    cloud_api_url: str
    cloud_api_key: str
    cloud_timeout_seconds: float
    demo_user_email: str
    demo_user_password: str
    flask_secret_key: str


def load_config() -> AppConfig:
    """Memuat konfigurasi dari environment variables dengan nilai default aman."""
    return AppConfig(
        app_env=os.getenv("APP_ENV", "development"),
        db_path=os.getenv("DB_PATH", "offline_expenses.db"),
        cloud_api_url=os.getenv(
            "CLOUD_API_URL", "https://jsonplaceholder.typicode.com/posts"
        ),
        cloud_api_key=os.getenv("CLOUD_API_KEY", ""),
        cloud_timeout_seconds=float(os.getenv("CLOUD_TIMEOUT_SECONDS", "5")),
        demo_user_email=os.getenv("DEMO_USER_EMAIL", "mahasiswa@itbu.ac.id"),
        demo_user_password=os.getenv("DEMO_USER_PASSWORD", "itbu-demo-pass"),
        flask_secret_key=os.getenv("FLASK_SECRET_KEY", "dev-only-change-in-env"),
    )
