"""Layanan autentikasi pengguna berbasis konfigurasi environment."""

from __future__ import annotations

import hmac
from dataclasses import dataclass


@dataclass(frozen=True)
class AuthResult:
    """Hasil proses autentikasi pengguna."""

    authenticated: bool
    email: str
    message: str


class AuthService:
    """Memvalidasi kredensial pengguna tanpa menyimpan rahasia secara hardcoded."""

    def __init__(self, expected_email: str, expected_password: str) -> None:
        self._expected_email = expected_email.strip().lower()
        self._expected_password = expected_password

    def authenticate(self, email: str, password: str) -> AuthResult:
        """Memverifikasi pasangan email dan kata sandi menggunakan constant-time compare."""
        normalized_email = (email or "").strip().lower()
        if not normalized_email or not password:
            return AuthResult(
                authenticated=False,
                email=normalized_email,
                message="Email dan kata sandi wajib diisi.",
            )

        email_match = hmac.compare_digest(normalized_email, self._expected_email)
        password_match = hmac.compare_digest(password, self._expected_password)

        if email_match and password_match:
            return AuthResult(
                authenticated=True,
                email=normalized_email,
                message="Autentikasi berhasil.",
            )

        return AuthResult(
            authenticated=False,
            email=normalized_email,
            message="Email atau kata sandi tidak sesuai.",
        )
