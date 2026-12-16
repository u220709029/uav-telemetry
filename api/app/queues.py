"""Telemetri kuyrugu ve gecikmeli tekrar deneme zinciri."""

import pika

RETRY_KUYRUKLARI = [
    ("telemetry.retry.5s", 5_000),
    ("telemetry.retry.25s", 25_000),
    ("telemetry.retry.125s", 125_000),
]

DLQ = "telemetry.dlq"
MAKS_DENEME = 3


def kuyruklari_kur(channel, ana_kuyruk: str) -> None:
    """Ana kuyrugu, uc retry kuyrugunu ve son duragi tanimlar."""
    channel.queue_declare(queue=ana_kuyruk, durable=True)

    for ad, ttl in RETRY_KUYRUKLARI:
        channel.queue_declare(
            queue=ad,
            durable=True,
            arguments={
                "x-message-ttl": ttl,
                "x-dead-letter-exchange": "",
                "x-dead-letter-routing-key": ana_kuyruk,
            },
        )

    channel.queue_declare(queue=DLQ, durable=True)


def kuyruga_yolla(channel, kuyruk: str, body: bytes, deneme: int) -> None:
    """Mesaji kalici olarak hedef kuyruga yazar, deneme sayacini basliga koyar."""
    channel.basic_publish(
        exchange="",
        routing_key=kuyruk,
        body=body,
        properties=pika.BasicProperties(
            delivery_mode=2,
            headers={"deneme": deneme},
        ),
    )

