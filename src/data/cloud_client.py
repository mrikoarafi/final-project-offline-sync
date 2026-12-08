"""Klien HTTP untuk komunikasi ke Cloud REST API / Firebase dengan penanganan timeout."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

import requests


class CloudSyncError(Exception):
    """Exception khusus saat komunikasi ke layanan cloud gagal atau timeout."""


@dataclass(frozen=True)
class CloudUploadResult:
    """Hasil unggah satu transaksi ke layanan cloud."""

    status_code: int
    cloud_id: str


class CloudApiClient:
    """Mengirim payload transaksi ke REST API cloud secara aman dengan timeout eksplisit."""

    def __init__(
        self,
        api_url: str,
        api_key: str = "",
        timeout_seconds: float = 5.0,
    ) -> None:
        self.api_url = api_url
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds

    def upload_transaction(self, payload: Dict[str, Any]) -> CloudUploadResult:
        """Mengirim transaksi ke endpoint cloud.

        Hanya menganggap berhasil apabila server mengembalikan HTTP 200 atau 201.
        """
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        try:
            response = requests.post(
                self.api_url,
                json=payload,
                headers=headers,
                timeout=self.timeout_seconds,
            )
        except requests.exceptions.Timeout as exc:
            raise CloudSyncError(
                f"Koneksi ke cloud melebihi batas waktu ({self.timeout_seconds}s)."
            ) from exc
        except requests.exceptions.ConnectionError as exc:
            raise CloudSyncError(
                "Tidak ada koneksi internet atau server cloud tidak dapat dijangkau."
            ) from exc
        except requests.exceptions.RequestException as exc:
            raise CloudSyncError(f"Kesalahan jaringan saat sinkronisasi: {exc}") from exc

        if response.status_code not in (200, 201):
            raise CloudSyncError(
                f"Server cloud menolak permintaan (HTTP {response.status_code})."
            )

        cloud_id = self._extract_cloud_id(response)
        return CloudUploadResult(status_code=response.status_code, cloud_id=cloud_id)

    @staticmethod
    def _extract_cloud_id(response: requests.Response) -> str:
        """Mengambil ID record cloud dari body JSON respons jika tersedia."""
        try:
            data: Optional[Dict[str, Any]] = response.json()
        except ValueError:
            data = None

        if isinstance(data, dict):
            for key in ("id", "name", "cloud_id"):
                if key in data and data[key] is not None:
                    return str(data[key])
        return "cloud-confirmed"
