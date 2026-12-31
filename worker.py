import os
import json
import time
import logging
from datetime import datetime, timezone
import pika

# Konfigurasi JSON Structured Logging ke stdout
class JsonFormatter(logging.Formatter):
    def format(self, record):
        log_record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": "platform-donasi-worker",
            "message": record.getMessage(),
        }
        if hasattr(record, "extra_data") and isinstance(record.extra_data, dict):
            log_record.update(record.extra_data)
        return json.dumps(log_record)

handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
logger = logging.getLogger("donasi_worker_logger")
logger.setLevel(logging.INFO)
logger.handlers = [handler]
logger.propagate = False

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
QUEUE_NAME = os.getenv("QUEUE_NAME", "donasi_queue")


def proses_donasi(ch, method, properties, body):
    try:
        payload = json.loads(body.decode("utf-8"))
        donasi_id = payload.get("donasi_id")
        nama_donatur = payload.get("nama_donatur")
        nominal = payload.get("nominal")
        program = payload.get("program")

        # Simulasi verifikasi pembayaran & update saldo program
        time.sleep(1.5)

        logger.info(
            "Donasi berhasil diverifikasi dan kuitansi dikirim",
            extra={
                "extra_data": {
                    "event": "donasi_processed",
                    "donasi_id": donasi_id,
                    "nama_donatur": nama_donatur,
                    "nominal": nominal,
                    "program": program,
                    "status": "verified",
                }
            },
        )
        ch.basic_ack(delivery_tag=method.delivery_tag)
    except Exception as exc:
        logger.error(
            "Gagal memproses pesan donasi",
            extra={"extra_data": {"event": "donasi_process_error", "error": str(exc)}},
        )
        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)


def main():
    while True:
        try:
            connection = pika.BlockingConnection(
                pika.ConnectionParameters(host=RABBITMQ_HOST)
            )
            channel = connection.channel()
            channel.queue_declare(queue=QUEUE_NAME, durable=True)
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(queue=QUEUE_NAME, on_message_callback=proses_donasi)

            logger.info(
                "Worker terhubung ke RabbitMQ dan menunggu antrean donasi",
                extra={"extra_data": {"queue": QUEUE_NAME, "host": RABBITMQ_HOST}},
            )
            channel.start_consuming()
        except pika.exceptions.AMQPConnectionError:
            logger.warning("RabbitMQ belum siap, mencoba ulang dalam 5 detik...")
            time.sleep(5)
        except KeyboardInterrupt:
            logger.info("Worker dihentikan.")
            break


if __name__ == "__main__":
    main()