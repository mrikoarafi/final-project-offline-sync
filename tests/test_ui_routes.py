"""Integration test untuk Presentation / UI Layer (Flask)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.config import AppConfig
from src.data.cloud_client import CloudApiClient, CloudUploadResult
from src.data.repository import TransactionRepository
from src.services.auth_service import AuthService
from src.services.sync_service import SyncService
from src.ui.app import create_app


@pytest.fixture()
def test_client(tmp_path):
    """Menyiapkan Flask test client dengan SQLite terisolasi dan mock CloudApiClient."""
    repo = TransactionRepository(db_path=str(tmp_path / "ui_test.db"))
    cloud_client = MagicMock(spec=CloudApiClient)
    cloud_client.upload_transaction.return_value = CloudUploadResult(
        status_code=201, cloud_id="cloud-ui-1"
    )
    sync_service = SyncService(repository=repo, cloud_client=cloud_client)
    auth_service = AuthService("mahasiswa@itbu.ac.id", "itbu-demo-pass")

    cfg = AppConfig(
        app_env="testing",
        db_path=str(tmp_path / "ui_test.db"),
        cloud_api_url="https://example.test/api",
        cloud_api_key="",
        cloud_timeout_seconds=3.0,
        demo_user_email="mahasiswa@itbu.ac.id",
        demo_user_password="itbu-demo-pass",
        flask_secret_key="test-secret-key",
    )

    app = create_app(config=cfg, sync_service=sync_service, auth_service=auth_service)
    app.config["TESTING"] = True
    return app.test_client()


def test_ui_end_to_end_offline_then_sync(test_client):
    """Menguji alur UI lengkap: login -> offline save (synced=0) -> invalid input -> online sync (synced=1)."""
    # 1. Login
    resp_login = test_client.post(
        "/login",
        data={"email": "mahasiswa@itbu.ac.id", "password": "itbu-demo-pass"},
        follow_redirects=True,
    )
    assert resp_login.status_code == 200
    assert "STATUS: ONLINE" in resp_login.get_data(as_text=True)

    # 2. Aktifkan mode offline
    resp_off = test_client.post("/network/toggle", follow_redirects=True)
    assert "STATUS: OFFLINE" in resp_off.get_data(as_text=True)

    # 3. Simpan transaksi saat offline -> tampil badge synced = 0
    resp_create = test_client.post(
        "/transactions",
        data={
            "title": "Parkir kunjungan klien",
            "category": "Transportasi",
            "amount": "15000",
            "notes": "Offline test",
        },
        follow_redirects=True,
    )
    html_after_create = resp_create.get_data(as_text=True)
    assert "Parkir kunjungan klien" in html_after_create
    assert "Antrean Lokal (synced = 0)" in html_after_create

    # 4. Kirim input tidak valid (nominal negatif) -> UI menampilkan pesan error tanpa crash
    resp_invalid = test_client.post(
        "/transactions",
        data={
            "title": "Nominal Negatif",
            "category": "Operasional",
            "amount": "-5000",
        },
        follow_redirects=True,
    )
    assert resp_invalid.status_code == 200
    assert "Validasi gagal" in resp_invalid.get_data(as_text=True)

    # 5. Kembali online dan klik tombol Sinkronisasi Cloud -> badge berubah ke synced = 1
    test_client.post("/network/toggle", follow_redirects=True)
    resp_sync = test_client.post("/sync", follow_redirects=True)
    html_after_sync = resp_sync.get_data(as_text=True)
    assert "Tersinkron (synced = 1)" in html_after_sync
    assert "cloud-ui-1" in html_after_sync
