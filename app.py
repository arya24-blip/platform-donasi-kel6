import os
import json
import uuid
import logging
from datetime import datetime, timezone
from flask import Flask, request, jsonify
import pika
import requests

app = Flask(__name__)

# Konfigurasi JSON Structured Logging ke stdout
class JsonFormatter(logging.Formatter):
    def format(self, record):
        log_record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": "platform-donasi-app",
            "message": record.getMessage(),
        }
        if hasattr(record, "extra_data") and isinstance(record.extra_data, dict):
            log_record.update(record.extra_data)
        return json.dumps(log_record)

handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
logger = logging.getLogger("donasi_logger")
logger.setLevel(logging.INFO)
logger.handlers = [handler]
logger.propagate = False

# Konfigurasi dari Environment Variable
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
QUEUE_NAME = os.getenv("QUEUE_NAME", "donasi_queue")
VAULT_ADDR = os.getenv("VAULT_ADDR", "http://vault:8200")
VAULT_TOKEN = os.getenv("VAULT_TOKEN", "")
VAULT_SECRET_PATH = os.getenv("VAULT_SECRET_PATH", "v1/secret/data/donasi")


def get_vault_secret():
    """Membaca API Key Payment Gateway & kunci enkripsi dari HashiCorp Vault."""
    if not VAULT_TOKEN:
        return {"status": "skipped", "reason": "VAULT_TOKEN belum diset"}
    try:
        resp = requests.get(
            f"{VAULT_ADDR}/{VAULT_SECRET_PATH}",
            headers={"X-Vault-Token": VAULT_TOKEN},
            timeout=3,
        )
        if resp.status_code == 200:
            data = resp.json().get("data", {}).get("data", {})
            return {"status": "ok", "has_api_key": bool(data.get("payment_api_key"))}
        return {"status": "error", "code": resp.status_code}
    except Exception as exc:
        return {"status": "unreachable", "error": str(exc)}


def publish_to_rabbitmq(payload):
    """Mengirim tugas verifikasi donasi ke antrean RabbitMQ."""
    connection = pika.BlockingConnection(pika.ConnectionParameters(host=RABBITMQ_HOST))
    channel = connection.channel()
    channel.queue_declare(queue=QUEUE_NAME, durable=True)
    channel.basic_publish(
        exchange="",
        routing_key=QUEUE_NAME,
        body=json.dumps(payload),
        properties=pika.BasicProperties(delivery_mode=2),
    )
    connection.close()


@app.route("/", methods=["GET"])
def health_check():
    return jsonify({
        "service": "Platform Donasi / Penggalangan Dana Sosial - Kelompok 6",
        "status": "running",
        "instance": os.getenv("HOSTNAME", "local"),
    }), 200


@app.route("/donasi", methods=["POST"])
def buat_donasi():
    data = request.get_json(silent=True) or {}
    nama_donatur = str(data.get("nama_donatur", "")).strip()
    program = str(data.get("program", "")).strip()
    nominal = data.get("nominal")

    # Validasi input
    if not nama_donatur or not program or nominal is None:
        logger.warning(
            "Validasi donasi gagal: field wajib tidak lengkap",
            extra={"extra_data": {"event": "donasi_validation_failed", "payload": data}},
        )
        return jsonify({"error": "nama_donatur, nominal, dan program wajib diisi"}), 400

    try:
        nominal = int(nominal)
        if nominal <= 0:
            raise ValueError("Nominal harus lebih dari 0")
    except (ValueError, TypeError):
        logger.warning(
            "Validasi donasi gagal: nominal tidak valid",
            extra={"extra_data": {"event": "donasi_invalid_amount", "nominal": nominal}},
        )
        return jsonify({"error": "nominal harus berupa angka positif"}), 400

    donasi_id = str(uuid.uuid4())
    payload = {
        "donasi_id": donasi_id,
        "nama_donatur": nama_donatur,
        "nominal": nominal,
        "program": program,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    # Cek secret dari Vault (tanpa menampilkan nilainya di log)
    vault_status = get_vault_secret()

    # Kirim ke antrean RabbitMQ untuk diproses oleh worker.py
    queue_status = "queued"
    if not app.config.get("TESTING"):
        try:
            publish_to_rabbitmq(payload)
        except Exception as exc:
            queue_status = "failed"
            logger.error(
                "Gagal mengirim pesan ke RabbitMQ",
                extra={"extra_data": {"event": "rabbitmq_publish_error", "error": str(exc)}},
            )
    else:
        queue_status = "skipped_testing"

    logger.info(
        "Permintaan donasi diterima",
        extra={
            "extra_data": {
                "event": "donasi_received",
                "donasi_id": donasi_id,
                "nama_donatur": nama_donatur,
                "nominal": nominal,
                "program": program,
                "queue_status": queue_status,
                "vault_status": vault_status.get("status"),
            }
        },
    )

    return jsonify({
        "status": "accepted",
        "message": "Donasi sedang diproses secara asinkron",
        "donasi_id": donasi_id,
        "queue_status": queue_status,
    }), 202


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)