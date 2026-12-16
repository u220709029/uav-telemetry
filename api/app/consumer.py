"""RabbitMQ tuketicisi.

Kuyruktan gelen telemetri mesajlarini dogrular, PostgreSQL'e yazar ve
son konumu Redis'e cache'ler. Spring tarafindaki @RabbitListener'in
ayni mantigi.
"""


import logging
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
import time
from app.database import SessionLocal
from app.models import Telemetry
from app.schemas import TelemetryIn, TelemetryOut
import pika
from app.config import settings
import redis
from sqlalchemy.dialects.postgresql import insert
from app.cache import r
from pika.exceptions import AMQPConnectionError, AMQPChannelError
from app.queues import RETRY_KUYRUKLARI, DLQ, MAKS_DENEME, kuyruklari_kur, kuyruga_yolla

logging.basicConfig(level=logging.INFO, force=True)
logger = logging.getLogger(__name__)


def handle_message(body):
    veri = TelemetryIn.model_validate_json(body)

    with SessionLocal() as db:
        stmt = (
            insert(Telemetry)
            .values(**veri.model_dump())
            .on_conflict_do_nothing(index_elements=["uav_id", "recorded_at"])
            .returning(Telemetry.id)
        )
        yeni_id = db.execute(stmt).scalar_one_or_none()
        db.commit()

        if yeni_id is None:
            logger.info(
                "Yinelenen mesaj atlandi: uav_id=%s recorded_at=%s",
                veri.uav_id, veri.recorded_at,
            )
            return
        try:
            veri_json = TelemetryOut(id=yeni_id, **veri.model_dump()).model_dump_json()
            pipe = r.pipeline()
            pipe.set(f"uav:{veri.uav_id}:last", veri_json)
            pipe.sadd("uav:ids", veri.uav_id)
            pipe.publish("uav:updates", veri_json)
            pipe.execute()
        except redis.RedisError as e:
            logger.warning(f"redis hatasi : (uav_id={veri.uav_id}, last={veri_json}, error={e})")

def on_message(ch, method, properties, body):
    basliklar = properties.headers or {}
    deneme = basliklar.get("deneme", 0)

    try:
        handle_message(body)
        ch.basic_ack(delivery_tag=method.delivery_tag)

    except ValidationError as e:
        logger.warning(f"Gecersiz mesaj, DLQ'ya gonderiliyor: {e}")
        kuyruga_yolla(ch, DLQ, body, deneme)
        ch.basic_ack(delivery_tag=method.delivery_tag)

    except SQLAlchemyError as e:
        logger.warning(f"Veritabani hatasi, {deneme + 1}. deneme: {e}")
        if deneme < MAKS_DENEME:
            siradaki_kuyruk = RETRY_KUYRUKLARI[deneme][0]
            kuyruga_yolla(ch, siradaki_kuyruk, body, deneme + 1)
        else:
            kuyruga_yolla(ch, DLQ, body, deneme)

        ch.basic_ack(delivery_tag=method.delivery_tag)

    except Exception as e:
        logger.exception(f"Beklenmeyen hata, DLQ'ya gonderiliyor: {e}")
        kuyruga_yolla(ch, DLQ, body, deneme)
        ch.basic_ack(delivery_tag=method.delivery_tag)

ILK_GECIKME = 2
MAKS_GECIKME = 32
BAGLANTI_MAKS_DENEME = 6

def main() -> None:
    gecikme = ILK_GECIKME
    deneme = 0

    while True:
        try:
            connection = pika.BlockingConnection(pika.URLParameters(settings.rabbitmq_url))
            channel = connection.channel()
            kuyruklari_kur(channel, settings.telemetry_queue)
            channel.basic_qos(prefetch_count=10)
            channel.basic_consume(queue=settings.telemetry_queue, on_message_callback=on_message)
            logger.info("Consumer hazir, kuyruk: %s", settings.telemetry_queue)

            gecikme = ILK_GECIKME
            deneme = 0

            channel.start_consuming()


        except (AMQPConnectionError, AMQPChannelError, OSError) as e:
            deneme += 1
            if deneme > BAGLANTI_MAKS_DENEME:
                logger.error("RabbitMQ'ya %s denemede baglanilamadi, surec sonlandiriliyor", deneme)
                raise
            logger.warning(
                "RabbitMQ baglantisi koptu (%s), %s sn sonra tekrar denenecek (%s/%s)",
                repr(e), gecikme, deneme, BAGLANTI_MAKS_DENEME,
            )
            time.sleep(gecikme)
            gecikme = min(gecikme * 2, MAKS_GECIKME)

if __name__ == "__main__":
    main()
