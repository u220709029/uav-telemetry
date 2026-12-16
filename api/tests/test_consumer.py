import json
from unittest.mock import MagicMock
from sqlalchemy.exc import SQLAlchemyError
from app.queues import DLQ, MAKS_DENEME
from sqlalchemy import select

from app import consumer
from app.models import Telemetry


def mesaj_uret(uav_id="UAV-01", recorded_at="2026-12-13T12:00:00+00:00"):
    return json.dumps({
        "uav_id": uav_id,
        "recorded_at": recorded_at,
        "latitude": 37.21,
        "longitude": 28.36,
        "altitude_m": 800.0,
        "speed_kmh": 120.0,
        "battery_pct": 90.0,
        "signal_dbm": -70.0,
        "state": "ucus",
    }).encode()


def test_ayni_mesaj_iki_kez_islenirse_tek_satir_olusur(SessionTest, monkeypatch):
    sahte_redis = MagicMock()
    monkeypatch.setattr(consumer, "SessionLocal", SessionTest)
    monkeypatch.setattr(consumer, "r", sahte_redis)

    mesaj = mesaj_uret()

    consumer.handle_message(mesaj)
    consumer.handle_message(mesaj)

    with SessionTest() as db:
        satirlar = db.execute(select(Telemetry)).scalars().all()

    assert len(satirlar) == 1
    assert sahte_redis.pipeline.call_count == 1


def test_gecerli_mesaj_veritabanina_yazilir(SessionTest, monkeypatch):
    sahte_redis = MagicMock()
    monkeypatch.setattr(consumer, "SessionLocal", SessionTest)
    monkeypatch.setattr(consumer, "r", sahte_redis)

    mesaj = mesaj_uret()

    consumer.handle_message(mesaj)

    with SessionTest() as db:
        satirlar = db.execute(select(Telemetry)).scalars().all()

    assert satirlar[0].uav_id == "UAV-01"
    assert satirlar[0].battery_pct == 90.0
    assert satirlar[0].signal_dbm == -70.0
    assert satirlar[0].altitude_m == 800.0
    assert satirlar[0].speed_kmh == 120.0
    assert satirlar[0].state == "ucus"
    assert sahte_redis.pipeline.call_count == 1



def test_db_hatasinda_mesaj_retry_kuyruguna_gider(monkeypatch):
    # SessionLocal cagrilinca DB hatasi firlatsin
    monkeypatch.setattr(
        consumer, "SessionLocal", MagicMock(side_effect=SQLAlchemyError("baglanti yok"))
    )

    sahte_kanal = MagicMock()
    sahte_method = MagicMock(delivery_tag=1)
    sahte_props = MagicMock(headers=None)

    consumer.on_message(sahte_kanal, sahte_method, sahte_props, mesaj_uret())

    cagri = sahte_kanal.basic_publish.call_args.kwargs

    assert cagri["routing_key"] == "telemetry.retry.5s"
    assert cagri["properties"].headers["deneme"] == 1
    assert sahte_kanal.basic_ack.call_count == 1


def test_son_denemeden_sonra_dlqya_gider(monkeypatch):
    # SessionLocal cagrilinca DB hatasi firlatsin
    monkeypatch.setattr(
        consumer, "SessionLocal", MagicMock(side_effect=SQLAlchemyError("baglanti yok"))
    )
    sahte_kanal = MagicMock()
    sahte_method = MagicMock(delivery_tag=1)
    sahte_props = MagicMock(headers={"deneme": MAKS_DENEME})
    consumer.on_message(sahte_kanal, sahte_method, sahte_props, mesaj_uret())

    cagri = sahte_kanal.basic_publish.call_args.kwargs

    # TODO: yukaridaki testi buraya uyarla

    # TODO: cagri["routing_key"] DLQ mu?
    assert cagri["routing_key"] == DLQ