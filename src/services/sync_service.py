"""Layanan bisnis utama: validasi transaksi, penyimpanan offline-first, dan sinkronisasi cloud."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

from src.data.cloud_client import CloudApiClient, CloudSyncError
from src.data.repository import TransactionRecord, TransactionRepository

ALLOWED_CATEGORIES: Tuple[str, ...] = (
    "Operasional",
    "Transportasi",
    "Konsumsi",
    "Perlengkapan",
    "Lainnya",
)


@dataclass(frozen=True)
class SyncSummary:
    """Ringkasan hasil proses sinkronisasi antrean lokal ke cloud."""

    attempted: int
    synced_count: int
    failed_count: int
    errors: List[str]


class SyncService:
    """Mengorkestrasi validasi input, antrean lokal (synced=0), dan sinkronisasi cloud (synced=1)."""

    def __init__(
        self,
        repository: TransactionRepository,
        cloud_client: CloudApiClient,
    ) -> None:
        self.repository = repository
        self.cloud_client = cloud_client
        self.offline_mode: bool = False

    def set_offline_mode(self, is_offline: bool) -> None:
        """Mengatur simulasi mode offline/online untuk demonstrasi dan uji ketahanan."""
        self.offline_mode = bool(is_offline)

    @staticmethod
    def validate_transaction_input(
        title: str,
        category: str,
        amount: float,
        notes: str = "",
    ) -> Tuple[str, str, float, str]:
        """Memvalidasi input transaksi sebelum menyentuh basis data lokal.

        Melempar ValueError dengan pesan yang jelas jika input tidak valid.
        """
        cleaned_title = (title or "").strip()
        if not cleaned_title:
            raise ValueError("Judul transaksi tidak boleh kosong.")
        if len(cleaned_title) > 120:
            raise ValueError("Judul transaksi maksimal 120 karakter.")

        cleaned_category = (category or "").strip()
        if cleaned_category not in ALLOWED_CATEGORIES:
            allowed_str = ", ".join(ALLOWED_CATEGORIES)
            raise ValueError(
                f"Kategori '{cleaned_category}' tidak valid. Pilih salah satu: {allowed_str}."
            )

        try:
            numeric_amount = float(amount)
        except (TypeError, ValueError) as exc:
            raise ValueError("Nominal transaksi harus berupa angka yang valid.") from exc

        if numeric_amount <= 0:
            raise ValueError("Nominal transaksi harus lebih besar dari 0.")

        cleaned_notes = (notes or "").strip()[:300]
        return cleaned_title, cleaned_category, round(numeric_amount, 2), cleaned_notes

    def create_transaction(
        self,
        title: str,
        category: str,
        amount: float,
        notes: str = "",
        auto_sync: bool = True,
    ) -> Tuple[TransactionRecord, str]:
        """Menyimpan data ke SQLite lokal (synced = 0), lalu mencoba sinkronisasi jika online.

        Mengembalikan tuple (record_terbaru, pesan_status_ramah_pengguna).
        """
        clean_title, clean_category, clean_amount, clean_notes = (
            self.validate_transaction_input(title, category, amount, notes)
        )

        # Tahap 1: Selalu simpan lokal terlebih dahulu dengan status synced = 0
        record = self.repository.insert_local(
            title=clean_title,
            category=clean_category,
            amount=clean_amount,
            notes=clean_notes,
        )

        # Tahap 2: Jika mode offline aktif atau auto_sync dimatikan, tetap aman di antrean lokal
        if self.offline_mode or not auto_sync:
            self.repository.record_sync_failure(
                record.id, "Mode offline aktif — menunggu koneksi internet."
            )
            updated = self.repository.get_by_id(record.id) or record
            return (
                updated,
                "Mode Offline: Data aman tersimpan di antrean lokal SQLite (synced = 0).",
            )

        # Tahap 3: Coba kirim ke cloud; jika gagal/timeout, status tetap synced = 0
        synced_ok, message = self._sync_single_record(record)
        updated = self.repository.get_by_id(record.id) or record
        if synced_ok:
            return updated, "Data berhasil disimpan lokal dan tersinkron ke cloud (synced = 1)."
        return (
            updated,
            f"Koneksi bermasalah: Data aman tersimpan di antrean lokal (synced = 0). Detail: {message}",
        )

    def sync_pending_transactions(self) -> SyncSummary:
        """Menyinkronkan seluruh baris dengan status synced = 0 ke layanan cloud."""
        pending_records = self.repository.list_pending()
        if not pending_records:
            return SyncSummary(attempted=0, synced_count=0, failed_count=0, errors=[])

        if self.offline_mode:
            msg = "Sinkronisasi ditunda karena aplikasi sedang dalam Mode Offline."
            return SyncSummary(
                attempted=len(pending_records),
                synced_count=0,
                failed_count=len(pending_records),
                errors=[msg],
            )

        synced_count = 0
        failed_count = 0
        errors: List[str] = []

        for record in pending_records:
            ok, err_msg = self._sync_single_record(record)
            if ok:
                synced_count += 1
            else:
                failed_count += 1
                errors.append(f"ID #{record.id}: {err_msg}")

        return SyncSummary(
            attempted=len(pending_records),
            synced_count=synced_count,
            failed_count=failed_count,
            errors=errors,
        )

    def _sync_single_record(self, record: TransactionRecord) -> Tuple[bool, str]:
        """Mengirim satu baris transaksi ke cloud dan memperbarui status synced."""
        payload = {
            "local_id": record.id,
            "title": record.title,
            "category": record.category,
            "amount": record.amount,
            "notes": record.notes,
            "created_at": record.created_at,
        }
        try:
            result = self.cloud_client.upload_transaction(payload)
        except CloudSyncError as exc:
            error_text = str(exc)
            self.repository.record_sync_failure(record.id, error_text)
            return False, error_text

        # Hanya perbarui ke synced = 1 jika HTTP status 200 atau 201 dikonfirmasi
        if result.status_code in (200, 201):
            self.repository.mark_as_synced(record.id, result.cloud_id)
            return True, ""

        error_text = f"Status HTTP tidak terduga: {result.status_code}"
        self.repository.record_sync_failure(record.id, error_text)
        return False, error_text

    def get_dashboard_metrics(self) -> Dict[str, object]:
        """Menghitung ringkasan data untuk ditampilkan pada lapisan UI."""
        records = self.repository.list_all()
        total_amount = sum(item.amount for item in records)
        pending_count = sum(1 for item in records if item.synced == 0)
        synced_count = sum(1 for item in records if item.synced == 1)
        return {
            "records": records,
            "total_records": len(records),
            "pending_count": pending_count,
            "synced_count": synced_count,
            "total_amount": round(total_amount, 2),
            "offline_mode": self.offline_mode,
        }

    def delete_transaction(self, tx_id: int) -> bool:
        """Menghapus satu transaksi berdasarkan ID."""
        return self.repository.delete_by_id(tx_id)
