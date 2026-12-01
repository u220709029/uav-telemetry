"""RabbitMQ tuketicisi.

3. gun burayi dolduracaksin:
  - pika ile baglan, settings.telemetry_queue kuyrugunu dinle
  - gelen JSON'u TelemetryIn ile dogrula
  - veritabanina yaz, Redis'teki son konumu guncelle
  - basarili islemde mesaji ack'le, hatali mesajda nack + loglama

Spring tarafinda @RabbitListener ile yaptigin isin ayni mantigi.
"""

import json
import logging

import pika

from app.config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def handle_message(body: bytes) -> None:
    payload = json.loads(body)
    logger.info("Mesaj alindi: %s", payload)
    # TODO: TelemetryIn ile dogrula ve veritabanina yaz


def main() -> None:
    connection = pika.BlockingConnection(pika.URLParameters(settings.rabbitmq_url))
    channel = connection.channel()
    channel.queue_declare(queue=settings.telemetry_queue, durable=True)
    # TODO: basic_consume ile dinlemeye basla
    logger.info("Consumer hazir, kuyruk: %s", settings.telemetry_queue)


if __name__ == "__main__":
    main()
