"""Unit & integration test untuk SyncService, AuthService, Repository, dan CloudApiClient.

Seluruh pengujian menggunakan basis data SQLite sementara (fixture `tmp_path`)
agar terisolasi penuh dan tidak merusak basis data utama aplikasi.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from src.data.cloud_client import CloudApiClient, CloudSyncError, CloudUploadResult
from src.data.repository import TransactionRepository
from src.services.auth_service import AuthService
from src.services.sync_service import SyncService


@pytest.fixture()
def isolated_repo(tmp_path) -> TransactionRepository:
    """Membuat repository SQLite terisolasi di direktori temporer."""
    db_file = tmp_path / "test_expenses.db"
    return TransactionRepository(db_path=str(db_file))


def test_save_local_offline_sets_synced_zero(isolated_repo):
    """Penyimpanan saat mode offline wajib menyimpan data lokal dengan synced = 0."""
    cloud_client = MagicMock(spec=CloudApiClient)
    service = SyncService(repository=isolated_repo, cloud_client=cloud_client)
    service.set_offline_mode(True)

    record, message = service.create_transaction(
        title="Beli ATK rapat",
        category="Perlengkapan",
        amount=45000,
        notes="Simpan saat tidak ada sinyal",
    )

    assert record.id > 0
    assert record.synced == 1
    assert "synced = 0" in message
    cloud_client.upload_transaction.assert_not_called()

    pending = isolated_repo.list_pending()
    assert len(pending) == 1
    assert pending[0].id == record.id
    assert pending[0].synced == 0


@pytest.mark.parametrize("invalid_amount", [0, -1, -50000, "bukan-angka"])
def test_reject_negative_or_zero_amount(isolated_repo, invalid_amount):
    """Input nominal <= 0 atau non-numerik wajib ditolak dengan ValueError sebelum masuk DB."""
    cloud_client = MagicMock(spec=CloudApiClient)
    service = SyncService(repository=isolated_repo, cloud_client=cloud_client)

    with pytest.raises(ValueError):
        service.create_transaction(
            title="Biaya Transportasi",
            category="Transportasi",
            amount=invalid_amount,
        )

    # Pastikan tidak ada data korup yang tersimpan di SQLite
    assert isolated_repo.list_all() == []


@pytest.mark.parametrize("empty_title", ["", "   ", "\t\n"])
def test_reject_empty_title(isolated_repo, empty_title):
    """Judul transaksi kosong atau hanya spasi wajib ditolak dengan ValueError."""
    cloud_client = MagicMock(spec=CloudApiClient)
    service = SyncService(repository=isolated_repo, cloud_client=cloud_client)

    with pytest.raises(ValueError, match="Judul transaksi tidak boleh kosong"):
        service.create_transaction(
            title=empty_title,
            category="Operasional",
            amount=15000,
        )

    assert isolated_repo.list_all() == []


def test_reject_invalid_category(isolated_repo):
    """Kategori di luar daftar domain resmi wajib ditolak dengan ValueError."""
    cloud_client = MagicMock(spec=CloudApiClient)
    service = SyncService(repository=isolated_repo, cloud_client=cloud_client)

    with pytest.raises(ValueError, match="tidak valid"):
        service.create_transaction(
            title="Pembelian ilegal",
            category="KategoriAsal",
            amount=20000,
        )


def test_sync_pending_updates_status_to_synced_one(isolated_repo):
    """Saat cloud mengembalikan HTTP 201, status baris wajib diperbarui ke synced = 1."""
    cloud_client = MagicMock(spec=CloudApiClient)
    cloud_client.upload_transaction.return_value = CloudUploadResult(
        status_code=201, cloud_id="cloud-901"
    )
    service = SyncService(repository=isolated_repo, cloud_client=cloud_client)

    # Simpan offline terlebih dahulu (synced = 0)
    service.set_offline_mode(True)
    record, _ = service.create_transaction(
        title="Biaya bensin kurir",
        category="Transportasi",
        amount=75000,
    )
    assert record.synced == 0

    # Kembali online lalu jalankan sinkronisasi
    service.set_offline_mode(False)
    summary = service.sync_pending_transactions()

    assert summary.attempted == 1
    assert summary.synced_count == 1
    assert summary.failed_count == 0

    updated = isolated_repo.get_by_id(record.id)
    assert updated is not None
    assert updated.synced == 1
    assert updated.cloud_id == "cloud-901"
    assert updated.sync_error is None


def test_sync_keeps_zero_on_timeout_error(isolated_repo):
    """Saat API mengalami timeout, status tetap synced = 0 dan pesan error tersimpan."""
    cloud_client = CloudApiClient(api_url="https://example.test/api", timeout_seconds=2.0)
    service = SyncService(repository=isolated_repo, cloud_client=cloud_client)

    with patch("src.data.cloud_client.requests.post") as mock_post:
        mock_post.side_effect = requests.exceptions.Timeout("Read timed out")

        record, msg = service.create_transaction(
            title="Makan siang tim lapangan",
            category="Konsumsi",
            amount=120000,
            auto_sync=True,
        )

    assert record.synced == 0
    assert record.sync_error is not None
    assert "batas waktu" in record.sync_error.lower()
    assert "synced = 0" in msg


def test_sync_keeps_zero_on_http_500_error(isolated_repo):
    """Saat server cloud mengembalikan HTTP 500, baris tidak boleh diubah menjadi synced = 1."""
    cloud_client = CloudApiClient(api_url="https://example.test/api")
    service = SyncService(repository=isolated_repo, cloud_client=cloud_client)

    fake_response = MagicMock()
    fake_response.status_code = 500

    with patch("src.data.cloud_client.requests.post", return_value=fake_response):
        record, _ = service.create_transaction(
            title="Sewa proyektor",
            category="Operasional",
            amount=300000,
            auto_sync=True,
        )

    assert record.synced == 0
    assert record.sync_error is not None
    assert "HTTP 500" in record.sync_error


def test_sync_partial_failure_retains_failed_row(isolated_repo):
    """Jika satu baris gagal dan satu berhasil, hanya baris yang sukses menjadi synced = 1."""
    cloud_client = MagicMock(spec=CloudApiClient)
    cloud_client.upload_transaction.side_effect = [
        CloudUploadResult(status_code=201, cloud_id="cloud-1"),
        CloudSyncError("Koneksi terputus di tengah batch"),
    ]
    service = SyncService(repository=isolated_repo, cloud_client=cloud_client)
    service.set_offline_mode(True)

    rec1, _ = service.create_transaction("Item 1", "Operasional", 10000)
    rec2, _ = service.create_transaction("Item 2", "Operasional", 20000)

    service.set_offline_mode(False)
    summary = service.sync_pending_transactions()

    assert summary.attempted == 2
    assert summary.synced_count == 1
    assert summary.failed_count == 1

    assert isolated_repo.get_by_id(rec1.id).synced == 1
    assert isolated_repo.get_by_id(rec2.id).synced == 0


def test_auth_service_valid_and_invalid_credentials():
    """Memastikan autentikasi menerima kredensial sesuai env dan menolak yang keliru."""
    auth = AuthService("mahasiswa@itbu.ac.id", "rahasia123")

    ok = auth.authenticate("MAHASISWA@itbu.ac.id", "rahasia123")
    assert ok.authenticated is True

    bad_pass = auth.authenticate("mahasiswa@itbu.ac.id", "salah")
    assert bad_pass.authenticated is False

    empty = auth.authenticate("", "")
    assert empty.authenticated is False
