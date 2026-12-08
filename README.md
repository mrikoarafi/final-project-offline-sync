# OfflineSync Expense Tracker — Proyek Akhir (Release Candidate)

## 1. Judul, Deskripsi Singkat & Fitur Utama

**OfflineSync Expense Tracker** adalah aplikasi pencatatan transaksi/pengeluaran operasional harian dengan arsitektur **offline-first** berbasis SQLite dan sinkronisasi **Cloud REST API**. Aplikasi ini menyelesaikan masalah kehilangan data saat pengguna lapangan atau operasional mencatat pengeluaran ketika koneksi internet tidak stabil atau terputus.

### Fitur Utama
- **Penyimpanan Lokal Offline-First (`synced = 0`)**: Setiap transaksi yang lolos validasi langsung disimpan ke basis data lokal SQLite (`transactions`) dengan status awal `synced = 0`, sehingga data tetap aman meski tanpa internet.
- **Sinkronisasi Cloud & Pembaruan Status (`synced = 1`)**: Pengiriman data ke endpoint REST API menggunakan `timeout` eksplisit. Status baris hanya diperbarui ke `synced = 1` jika cloud mengembalikan HTTP `200` atau `201`; jika gagal/timeout, status tetap `0` disertai catatan `sync_error` untuk dicoba ulang.
- **Validasi Input & Ketahanan Error**: Menolak judul kosong, kategori di luar daftar domain, serta nominal `<= 0` atau non-numerik dengan `ValueError` dan umpan balik ramah pengguna tanpa membuat aplikasi crash.
- **Indikator Status Online/Offline & Simulasi Demo**: Panel UI menampilkan status koneksi, jumlah antrean `synced = 0`, tombol simulasi mode offline, serta tombol sinkronisasi manual.
- **Autentikasi Berbasis Environment**: Kredensial dibaca dari variabel lingkungan (`.env`) dan dibandingkan secara aman (`hmac.compare_digest`), tanpa *hardcoded credentials*.

---

## 2. Arsitektur & Teknologi yang Digunakan

Proyek menerapkan **Layered Architecture** (*separation of concerns*) agar mudah diuji otomatis dan dipelihara:

| Lapisan | Lokasi Berkas | Tanggung Jawab Utama |
| :--- | :--- | :--- |
| **Presentation / UI Layer** | `src/ui/app.py`, `src/ui/templates/` | Menampilkan data, indikator status online/offline, menangkap input form, dan memicu layanan (tanpa kueri SQL mentah atau panggilan HTTP langsung). |
| **Service / Business Logic Layer** | `src/services/sync_service.py`, `src/services/auth_service.py` | Validasi input (`ValueError`), orkestrasi alur `synced = 0 -> 1`, penanganan exception jaringan & autentikasi. |
| **Data / Persistence Layer** | `src/data/database.py`, `src/data/repository.py`, `src/data/cloud_client.py` | Skema tabel SQLite `transactions`, operasi CRUD/status `synced`, serta klien HTTP REST API dengan timeout eksplisit. |

### Struktur Direktori
```text
final-project-offline-sync/
├── .github/
│   └── workflows/
│       └── ci_cd_pipeline.yml    # Pipeline CI/CD GitHub Actions (pytest + Docker)
├── src/
│   ├── config.py                 # Pemuatan konfigurasi dari environment variables
│   ├── data/
│   │   ├── database.py           # Inisialisasi skema tabel SQLite `transactions`
│   │   ├── repository.py         # TransactionRepository (SQLite CRUD & status synced)
│   │   └── cloud_client.py       # CloudApiClient (HTTP POST + timeout & error handling)
│   ├── services/
│   │   ├── auth_service.py       # Validasi autentikasi berbasis env
│   │   └── sync_service.py       # Validasi bisnis & orkestrasi offline-first sync
│   └── ui/
│       ├── app.py                # Flask Presentation Layer
│       └── templates/            # Antarmuka Login & Dashboard
├── tests/
│   ├── test_sync_service.py      # Unit & integration test (DB SQLite terisolasi)
│   └── test_ui_routes.py         # Integration test alur UI end-to-end
├── main.py                       # Entrypoint (--check untuk CI/Docker, --web untuk UI)
├── Dockerfile                    # Kontainerisasi Python 3.11 + verifikasi pytest
├── pytest.ini                    # Konfigurasi runner pytest
├── requirements.txt              # Daftar dependensi dengan versi terkunci
├── .env.example                  # Template variabel lingkungan (aman di-commit)
├── .gitignore                    # Mengabaikan venv/, __pycache__/, *.db, .env
└── README.md                     # Dokumentasi proyek akhir
```

### Teknologi
- **Bahasa & Web UI**: Python 3.11 (kompatibel 3.9+), Flask 3.0.3
- **Basis Data Lokal**: SQLite (`sqlite3` standard library)
- **Integrasi Cloud**: REST API via `requests` 2.32.3
- **Pengujian Otomatis**: `pytest` 8.3.3 (`tmp_path` untuk isolasi basis data uji)
- **Kontainerisasi & CI/CD**: Docker (`python:3.11-slim`) & GitHub Actions

---

## 3. Prasyarat & Instalasi Lokal

### Prasyarat
- Python 3.9 atau lebih baru (disarankan Python 3.11)
- Git
- Docker Desktop *(opsional untuk verifikasi lokal; tetap diverifikasi penuh oleh GitHub Actions)*

### Langkah Instalasi
```bash
# 1. Masuk ke direktori proyek
cd final-project-offline-sync

# 2. Buat dan aktifkan virtual environment
python3 -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows

# 3. Pasang seluruh dependensi
pip install -r requirements.txt

# 4. Salin template environment (JANGAN commit file .env)
cp .env.example .env
```

Ubah nilai variabel di `.env` sesuai kebutuhan lokal (`CLOUD_API_URL`, `CLOUD_API_KEY`, `DEMO_USER_EMAIL`, `DEMO_USER_PASSWORD`, `FLASK_SECRET_KEY`).

---

## 4. Cara Menjalankan Aplikasi & Pengujian (`pytest`)

### Menjalankan Aplikasi Web UI (Mode Demo Interaktif)
```bash
python main.py --web
```
Buka browser ke `http://127.0.0.1:5000`, lalu masuk menggunakan kredensial pada `.env` (default: `mahasiswa@itbu.ac.id` / `itbu-demo-pass`).

### Menjalankan Verifikasi End-to-End Headless
```bash
python main.py --check
```

### Menjalankan Pengujian Otomatis (`pytest`)
```bash
pytest -v
```
Pengujian menggunakan basis data SQLite temporer (`tmp_path`) sehingga tidak menyentuh file basis data utama aplikasi.

---

## 5. Alur CI/CD & Kontainerisasi (`Dockerfile` / GitHub Actions)

### Tahapan Pipeline (`.github/workflows/ci_cd_pipeline.yml`)
Pipeline otomatis berjalan pada setiap `push` dan `pull_request` ke branch `main`:
1. **Checkout Kode & Setup Python 3.11**: Mengambil repositori dan menyiapkan runtime Python 3.11 pada runner `ubuntu-latest`.
2. **Install Dependensi**: Memasang paket dari `requirements.txt`.
3. **Jalankan Pytest**: Menjalankan `pytest -v` untuk memverifikasi seluruh unit test & integration test. Jika ada satu tes gagal, pipeline otomatis berhenti dengan status **Failure**.
4. **Build & Jalankan Docker Container**:
   - `docker build -t offline-expense-tracker:latest .` (di dalam `Dockerfile` juga menjalankan `RUN pytest -v`).
   - `docker run --rm offline-expense-tracker:latest` (menjalankan smoke-check end-to-end `python main.py --check`).

### Menjalankan via Docker Secara Lokal (Opsional)
```bash
# Build image sekaligus menjalankan pytest di dalam build stage
docker build -t offline-expense-tracker:latest .

# Jalankan smoke check headless (sama seperti di GitHub Actions)
docker run --rm offline-expense-tracker:latest

# Atau jalankan antarmuka Web UI di port 5000
docker run --rm -p 5000:5000 offline-expense-tracker:latest python main.py --web
```

### Cara Memantau Status Build
Buka repositori GitHub Anda → klik tab **Actions** → pilih workflow **CI/CD Pipeline - Pertemuan 14** → klik job `build-and-test` untuk memeriksa log setiap langkah.

---

## 6. Panduan Skenario Demo & Identitas Pengembang

### Skenario Demo Presentasi (3–5 Menit)
1. **Login & Tinjauan Arsitektur**: Jalankan `python main.py --web`, login, dan tunjukkan indikator `STATUS: ONLINE`.
2. **Simulasi Mode Offline (`synced = 0`)**: Klik tombol **Simulasi Offline**, lalu isi formulir transaksi (contoh: *"Transportasi survei"*, `Rp 50.000`) dan klik **Simpan**. Tunjukkan bahwa aplikasi tidak crash, muncul banner peringatan, dan baris tampil dengan badge kuning **`Antrean Lokal (synced = 0)`**.
3. **Uji Ketahanan Input Tidak Valid**: Coba masukkan nominal `-10000` atau `0`, lalu klik **Simpan**. Tunjukkan pesan validasi merah yang ramah pengguna tanpa aplikasi crash dan tanpa data korup masuk ke SQLite.
4. **Sinkronisasi Cloud (`synced = 1`)**: Klik **Aktifkan Mode Online**, lalu tekan tombol **Sinkronisasi Cloud**. Tunjukkan badge baris berubah menjadi hijau **`Tersinkron (synced = 1)`** beserta `Cloud ID`.
5. **Bukti Pengujian & CI/CD**: Jalankan `pytest -v` di terminal dan tunjukkan tab **Actions** di GitHub berstatus **Success** (serta riwayat simulasi **Failure** → perbaikan **Success**).

### Identitas Pengembang
- **Nama**: Muhamad Riko Arafi
- **NIM**: 23271065702
- **Institusi**: Institut Teknologi Budi Utomo (ITBU)
- **Mata Kuliah**: Pemrograman Berbasis Platform — Pertemuan 14
- **Dosen Pengampu**: Budi Wibowo, S.T., M.T.
