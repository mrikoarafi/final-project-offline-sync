"""Repository untuk operasi CRUD dan status sinkronisasi tabel `transactions`."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

from src.data.database import get_connection, init_db


@dataclass
class TransactionRecord:
    """Representasi satu baris data pada tabel SQLite `transactions`."""

    id: int
    title: str
    category: str
    amount: float
    notes: str
    synced: int
    cloud_id: Optional[str]
    sync_error: Optional[str]
    created_at: str
    updated_at: str


class TransactionRepository:
    """Mengelola akses data lokal SQLite tanpa logika tampilan atau jaringan."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        init_db(self.db_path)

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    @staticmethod
    def _row_to_record(row) -> TransactionRecord:
        return TransactionRecord(
            id=int(row["id"]),
            title=str(row["title"]),
            category=str(row["category"]),
            amount=float(row["amount"]),
            notes=str(row["notes"] or ""),
            synced=int(row["synced"]),
            cloud_id=row["cloud_id"],
            sync_error=row["sync_error"],
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def insert_local(
        self,
        title: str,
        category: str,
        amount: float,
        notes: str = "",
    ) -> TransactionRecord:
        """Menyimpan transaksi baru secara lokal dengan status default synced = 0."""
        now = self._now_iso()
        with get_connection(self.db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO transactions
                    (title, category, amount, notes, synced, cloud_id, sync_error, created_at, updated_at)
                VALUES (?, ?, ?, ?, 0, NULL, NULL, ?, ?)
                """,
                (title, category, amount, notes, now, now),
            )
            conn.commit()
            tx_id = int(cursor.lastrowid)
        record = self.get_by_id(tx_id)
        if record is None:
            raise RuntimeError("Gagal membaca kembali data transaksi yang baru disimpan.")
        return record

    def get_by_id(self, tx_id: int) -> Optional[TransactionRecord]:
        """Mengambil satu transaksi berdasarkan ID."""
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM transactions WHERE id = ?", (tx_id,)
            ).fetchone()
        return self._row_to_record(row) if row else None

    def list_all(self) -> List[TransactionRecord]:
        """Mengambil seluruh transaksi terbaru lebih dulu."""
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM transactions ORDER BY id DESC"
            ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def list_pending(self) -> List[TransactionRecord]:
        """Mengambil seluruh antrean lokal yang belum tersinkron (synced = 0)."""
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM transactions WHERE synced = 0 ORDER BY id ASC"
            ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def mark_as_synced(self, tx_id: int, cloud_id: str) -> None:
        """Memperbarui status baris menjadi synced = 1 setelah konfirmasi cloud."""
        now = self._now_iso()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE transactions
                SET synced = 1, cloud_id = ?, sync_error = NULL, updated_at = ?
                WHERE id = ?
                """,
                (cloud_id, now, tx_id),
            )
            conn.commit()

    def record_sync_failure(self, tx_id: int, error_message: str) -> None:
        """Mempertahankan status synced = 0 dan mencatat pesan kegagalan untuk retry."""
        now = self._now_iso()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE transactions
                SET synced = 0, sync_error = ?, updated_at = ?
                WHERE id = ?
                """,
                (error_message[:250], now, tx_id),
            )
            conn.commit()

    def delete_by_id(self, tx_id: int) -> bool:
        """Menghapus transaksi berdasarkan ID."""
        with get_connection(self.db_path) as conn:
            cursor = conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
            conn.commit()
            return cursor.rowcount > 0
