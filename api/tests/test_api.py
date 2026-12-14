import json
from unittest.mock import MagicMock
import redis
from app.routers import telemetry as telemetry_router


def test_ayni_kayit_ikinci_kez_post_edilirse_200_doner(client):
    govde = {
        "uav_id": "UAV-01",
        "recorded_at": "2026-12-14T10:00:00+00:00",
        "latitude": 37.21,
        "longitude": 28.36,
        "altitude_m": 800.0,
        "speed_kmh": 120.0,
        "battery_pct": 90.0,
        "signal_dbm": -70.0,
        "state": "ucus",
    }

    ilk = client.post("/telemetry", json=govde)
    ikinci = client.post("/telemetry", json=govde)

    assert ilk.status_code == 201
    assert ikinci.status_code == 200
    assert ilk.json()["id"] == ikinci.json()["id"]


def govde_uret(recorded_at, uav_id="UAV-01"):
    return {
        "uav_id": uav_id,
        "recorded_at": recorded_at,
        "latitude": 37.21,
        "longitude": 28.36,
        "altitude_m": 800.0,
        "speed_kmh": 120.0,
        "battery_pct": 90.0,
        "signal_dbm": -70.0,
        "state": "ucus",
    }

def test_history_sayfalama_limit_ve_before_ile_calisir(client):


    client.post("/telemetry", json=govde_uret("2026-12-14T10:00:00+00:00"))
    client.post("/telemetry", json=govde_uret("2026-12-14T10:01:00+00:00"))
    client.post("/telemetry", json=govde_uret("2026-12-14T10:02:00+00:00"))

    ilk=client.get("/telemetry/UAV-01/history", params={"limit": 2})
    ilk_veri = ilk.json()

    assert len(ilk_veri) == 2
    assert "10:02:00" in ilk_veri[0]["recorded_at"]
    assert "10:01:00" in ilk_veri[1]["recorded_at"]

    ikinci = client.get(
        "/telemetry/UAV-01/history",
        params={"limit": 2, "before": ilk_veri[1]["recorded_at"]},
    )
    ikinci_veri = ikinci.json()

    assert len(ikinci_veri) == 1
    assert "10:00:00" in ikinci_veri[0]["recorded_at"]


def test_latest_cacheten_okur(client, monkeypatch):
    kayit = govde_uret("2026-12-14T10:00:00+00:00") | {"id": 1}

    sahte_redis = MagicMock()
    sahte_redis.smembers.return_value = {"UAV-01"}
    sahte_redis.mget.return_value = [json.dumps(kayit)]
    monkeypatch.setattr(telemetry_router, "r", sahte_redis)

    cevap = client.get("/telemetry/latest")

    assert cevap.status_code == 200
    assert len(cevap.json()) == 1
    assert cevap.json()[0]["uav_id"] == "UAV-01"




def test_latest_redis_yokken_veritabanina_duser(client, monkeypatch):

    client.post("/telemetry", json=govde_uret("2026-12-14T10:02:00+00:00"))

    sahte_redis = MagicMock()
    sahte_redis.smembers.side_effect = redis.RedisError("baglanti yok")
    monkeypatch.setattr(telemetry_router, "r", sahte_redis)

    cevap = client.get("/telemetry/latest")

    assert cevap.status_code == 200
    assert len(cevap.json()) == 1
    assert cevap.json()[0]["uav_id"] == "UAV-01"
    assert "10:02:00" in cevap.json()[0]["recorded_at"]

