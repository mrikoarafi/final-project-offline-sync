"""Presentation / UI Layer berbasis Flask.

Lapisan ini HANYA menampilkan data, menangkap input, menampilkan status online/offline,
dan memicu aksi ke Service Layer (tanpa kueri SQL mentah atau panggilan HTTP langsung).
"""

from __future__ import annotations

from typing import Optional

from flask import Flask, flash, redirect, render_template, request, session, url_for

from src.config import AppConfig, load_config
from src.data.cloud_client import CloudApiClient
from src.data.repository import TransactionRepository
from src.services.auth_service import AuthService
from src.services.sync_service import ALLOWED_CATEGORIES, SyncService


def create_app(
    config: Optional[AppConfig] = None,
    sync_service: Optional[SyncService] = None,
    auth_service: Optional[AuthService] = None,
) -> Flask:
    """Factory function Flask untuk memudahkan dependency injection saat testing."""
    cfg = config or load_config()
    app = Flask(__name__, template_folder="templates")
    app.secret_key = cfg.flask_secret_key

    if sync_service is None:
        repository = TransactionRepository(db_path=cfg.db_path)
        cloud_client = CloudApiClient(
            api_url=cfg.cloud_api_url,
            api_key=cfg.cloud_api_key,
            timeout_seconds=cfg.cloud_timeout_seconds,
        )
        sync_service = SyncService(repository=repository, cloud_client=cloud_client)

    if auth_service is None:
        auth_service = AuthService(
            expected_email=cfg.demo_user_email,
            expected_password=cfg.demo_user_password,
        )

    app.config["SYNC_SERVICE"] = sync_service
    app.config["AUTH_SERVICE"] = auth_service

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form.get("email", "")
            password = request.form.get("password", "")
            result = auth_service.authenticate(email, password)
            if result.authenticated:
                session["user_email"] = result.email
                flash(result.message, "success")
                return redirect(url_for("index"))
            flash(result.message, "danger")
        return render_template("login.html", demo_email=cfg.demo_user_email)

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        flash("Anda telah keluar dari sesi.", "info")
        return redirect(url_for("login"))

    @app.route("/", methods=["GET"])
    def index():
        if "user_email" not in session:
            return redirect(url_for("login"))
        metrics = sync_service.get_dashboard_metrics()
        return render_template(
            "index.html",
            user_email=session["user_email"],
            categories=ALLOWED_CATEGORIES,
            **metrics,
        )

    @app.route("/transactions", methods=["POST"])
    def create_transaction():
        if "user_email" not in session:
            return redirect(url_for("login"))

        title = request.form.get("title", "")
        category = request.form.get("category", "")
        amount_raw = request.form.get("amount", "")
        notes = request.form.get("notes", "")

        try:
            record, status_message = sync_service.create_transaction(
                title=title,
                category=category,
                amount=amount_raw,  # divalidasi di SyncService
                notes=notes,
                auto_sync=True,
            )
            level = "success" if record.synced == 1 else "warning"
            flash(status_message, level)
        except ValueError as exc:
            flash(f"Validasi gagal: {exc}", "danger")

        return redirect(url_for("index"))

    @app.route("/sync", methods=["POST"])
    def trigger_sync():
        if "user_email" not in session:
            return redirect(url_for("login"))

        summary = sync_service.sync_pending_transactions()
        if summary.attempted == 0:
            flash("Semua data sudah tersinkron ke cloud (tidak ada antrean synced = 0).", "info")
        elif summary.failed_count == 0:
            flash(
                f"Sinkronisasi berhasil: {summary.synced_count} transaksi diperbarui ke synced = 1.",
                "success",
            )
        else:
            detail = "; ".join(summary.errors[:2])
            flash(
                f"Sinkronisasi selesai sebagian/gagal ({summary.synced_count} sukses, "
                f"{summary.failed_count} tetap di antrean lokal synced = 0). {detail}",
                "warning",
            )
        return redirect(url_for("index"))

    @app.route("/network/toggle", methods=["POST"])
    def toggle_network():
        if "user_email" not in session:
            return redirect(url_for("login"))

        next_offline = not sync_service.offline_mode
        sync_service.set_offline_mode(next_offline)
        if next_offline:
            flash(
                "Simulasi Mode Offline diaktifkan. Transaksi baru akan disimpan di antrean lokal (synced = 0).",
                "warning",
            )
        else:
            flash(
                "Mode Online aktif kembali. Tekan 'Sinkronisasi Cloud' untuk mengirim antrean lokal.",
                "success",
            )
        return redirect(url_for("index"))

    @app.route("/transactions/<int:tx_id>/delete", methods=["POST"])
    def delete_transaction(tx_id: int):
        if "user_email" not in session:
            return redirect(url_for("login"))

        if sync_service.delete_transaction(tx_id):
            flash(f"Transaksi #{tx_id} berhasil dihapus.", "info")
        else:
            flash(f"Transaksi #{tx_id} tidak ditemukan.", "danger")
        return redirect(url_for("index"))

    return app
