"""Manajemen koneksi dan inisialisasi skema basis data lokal SQLite."""

from __future__ import annotations

import sqlite3
from pathlib import Path

CREATE_TRANSACTIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    amount REAL NOT NULL CHECK (amount > 0),
    notes TEXT DEFAULT '',
    synced INTEGER NOT NULL DEFAULT 0 CHECK (synced IN (0, 1)),
    cloud_id TEXT DEFAULT NULL,
    sync_error TEXT DEFAULT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def get_connection(db_path: str) -> sqlite3.Connection:
    """Membuka koneksi SQLite dengan row_factory agar hasil kueri berupa dict-like."""
    path = Path(db_path)
    if path.parent != Path("."):
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str) -> None:
    """Membuat tabel SQLite yang dibutuhkan jika belum tersedia."""
    with get_connection(db_path) as conn:
        conn.execute(CREATE_TRANSACTIONS_TABLE_SQL)
        conn.commit()
