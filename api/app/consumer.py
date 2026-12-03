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
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
import time
from app.database import SessionLocal
from app.models import Telemetry
from app.schemas import TelemetryIn
import pika
from app.schemas import TelemetryOut
from app.config import settings
import redis

from app.cache import r

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def handle_message(body):
    veri = TelemetryIn.model_validate_json(body)

    with SessionLocal() as db:
        kayit = Telemetry(**veri.model_dump())
        db.add(kayit)
        db.commit()
        db.refresh(kayit)
        try:
            veri_json = TelemetryOut.model_validate(kayit).model_dump_json()
            pipe = r.pipeline()
            pipe.set(f"uav:{kayit.uav_id}:last", veri_json)
            pipe.sadd("uav:ids", kayit.uav_id)
            pipe.execute()
        except redis.RedisError as e:
            logger.warning(f"redis hatasi : (uav_id={kayit.uav_id}, last={veri_json}, error={e})")


def on_message(ch, method, properties, body):

    try:
        handle_message(body)
        ch.basic_ack(delivery_tag=method.delivery_tag)
    except ValidationError as e:
        print(f"Geçersiz mesaj, kuyruktan atılıyor: {e}")
        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
    except SQLAlchemyError as e:
        logger.warning(f"Veritabanı hatası, mesaj kuyruğa geri bırakılıyor: {e}")
        time.sleep(2)
        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)

    except Exception as e:
        logger.exception(f"hata : {e}")
        nack(requeue=False)

def main() -> None:
    connection = pika.BlockingConnection(pika.URLParameters(settings.rabbitmq_url))
    channel = connection.channel()
    channel.queue_declare(queue=settings.telemetry_queue, durable=True)
    # TODO: basic_consume ile dinlemeye basla
    channel.basic_qos(prefetch_count=10)
    channel.basic_consume(queue=settings.telemetry_queue, on_message_callback=on_message)
    logger.info("Consumer hazir, kuyruk: %s", settings.telemetry_queue)
    channel.start_consuming()


if __name__ == "__main__":
    main()
