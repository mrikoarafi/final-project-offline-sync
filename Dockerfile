FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY . .

# Gerbang kualitas saat build kontainer: jalankan seluruh unit & integration test
RUN pytest -v

EXPOSE 5000

# Default CMD menjalankan verifikasi end-to-end headless agar kompatibel dengan CI/CD `docker run --rm`
# Untuk menjalankan Web UI via Docker: docker run --rm -p 5000:5000 offline-expense-tracker:latest python main.py --web
CMD ["python", "main.py", "--check"]
