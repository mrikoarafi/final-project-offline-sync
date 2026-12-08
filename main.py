"""Entrypoint aplikasi Offline-First Expense Tracker.

Mode penggunaan:
- `python main.py --check` : Menjalankan verifikasi headless end-to-end (default di Docker CI/CD).
- `python main.py --web`   : Menjalankan antarmuka web Flask di http://127.0.0.1:5000.
"""

from __future__ import annotations

import argparse
import os
import tempfile

from src.data.cloud_client import CloudApiClient, CloudUploadResult
from src.data.repository import TransactionRepository
from src.services.sync_service import SyncService
from src.ui.app import create_app


class _SimulatedCloudClient(CloudApiClient):
    """Klien cloud deterministik untuk verifikasi smoke-test kontainer tanpa dependensi jaringan luar."""

    def __init__(self) -> None:
        super().__init__(api_url="https://offline-check.local/api")

    def upload_transaction(self, payload):
        return CloudUploadResult(status_code=201, cloud_id=f"cloud-{payload['local_id']}")


def run_headless_check() -> int:
    """Memverifikasi alur offline-first (synced = 0 -> synced = 1) di DB temporer terisolasi."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "smoke_check.db")
        repo = TransactionRepository(db_path=db_path)
        service = SyncService(repository=repo, cloud_client=_SimulatedCloudClient())

        # 1. Simpan saat offline -> wajib tersimpan dengan synced = 0
        service.set_offline_mode(True)
        record, msg_offline = service.create_transaction(
            title="Uji Smoke Kontainer",
            category="Operasional",
            amount=25000,
            notes="Verifikasi otomatis Docker",
        )
        assert record.synced == 0, "Data offline wajib memiliki status synced = 0"
        print(f"[CHECK 1 OK] {msg_offline} (id={record.id}, synced={record.synced})")

        # 2. Online kembali -> sinkronisasi -> wajib berubah menjadi synced = 1
        service.set_offline_mode(False)
        summary = service.sync_pending_transactions()
        updated = repo.get_by_id(record.id)
        assert summary.synced_count == 1 and updated is not None and updated.synced == 1
        print(
            f"[CHECK 2 OK] Sinkronisasi sukses: id={updated.id}, "
            f"synced={updated.synced}, cloud_id={updated.cloud_id}"
        )

    print("[ALL CHECKS PASSED] Aplikasi siap dijalankan sebagai Release Candidate.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline-First Expense Tracker CLI/Web Runner")
    parser.add_argument(
        "--web",
        action="store_true",
        help="Jalankan server antarmuka Web UI Flask.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Jalankan verifikasi smoke-test headless (default untuk Docker/CI).",
    )
    parser.add_argument("--host", default="0.0.0.0", help="Host server web.")
    parser.add_argument("--port", type=int, default=5000, help="Port server web.")
    args = parser.parse_args()

    if args.web:
        app = create_app()
        app.run(host=args.host, port=args.port, debug=False)
        return 0

    return run_headless_check()


if __name__ == "__main__":
    raise SystemExit(main())
