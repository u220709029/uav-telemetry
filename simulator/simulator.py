"""Sahte IHA telemetrisi ureten simulator.

2. gun: asagidaki hali calisir durumda, veriyi dogrudan API'ye POST eder.
3. gun: send_to_api yerine RabbitMQ'ya yayin yapacak sekilde degistireceksin.
"""

import math
import os
import random
import time
from datetime import datetime, timezone

import httpx

API_URL = os.getenv("API_URL", "http://api:8000/telemetry")
UAV_COUNT = int(os.getenv("UAV_COUNT", "3"))
INTERVAL_SEC = float(os.getenv("INTERVAL_SEC", "1"))

# Dairesel rota merkezi (Mugla civari)
CENTER_LAT, CENTER_LON = 37.21, 28.36
RADIUS_DEG = 0.05

RTH_BATTERY_THRESHOLD = 25.0
DISCHARGE_RATE = 0.047
CHARGE_RATE = 0.033 #gecici olarak test icin 3.3
DESCENT_RATE_STAGE_1 = 3.5
DESCENT_RATE_STAGE_2 = 1.5
DESCENT_RATE_STAGE_3 = 0.5
DESCENT_ALTITUDE_THRESHOLD_1 = 100
DESCENT_ALTITUDE_THRESHOLD_2 = 15

STATE_UCUS = "ucus"
STATE_UCUS =  "inis"
STATE_UCUS = "sarj"

class Uav:
    def __init__(self, index: int) -> None:
        self.uav_id = f"UAV-{index:02d}"
        self.angle = random.uniform(0, 2 * math.pi)
        self.battery = 100.0
        self.state = STATE_UCUS
        self.altitude = 800.0
        self.speed = 120.0

        # Her IHA farkli hizda donsun
        self.angular_speed = random.uniform(0.01, 0.03)

    def step(self) -> dict:
        if self.state == "ucus":
            self.angle = (self.angle + self.angular_speed) % (2 * math.pi)
            self.battery = max(0.0, self.battery - DISCHARGE_RATE)

            if self.battery <= RTH_BATTERY_THRESHOLD:
                self.state = "inis"


        elif self.state == "inis":
            self.angle = (self.angle + self.angular_speed) % (2 * math.pi)
            if self.altitude > DESCENT_ALTITUDE_THRESHOLD_1:
                descent_rate = DESCENT_RATE_STAGE_1

            elif self.altitude > DESCENT_ALTITUDE_THRESHOLD_2:
                descent_rate = DESCENT_RATE_STAGE_2
            else:
                descent_rate = DESCENT_RATE_STAGE_3

            self.altitude = max(0, self.altitude - self.speed)
            self.battery = max(0, self.battery - DISCHARGE_RATE)

            if self.altitude == 0:
                self.speed = 0
                self.state = "sarj"

        elif self.state == "sarj":

            self.battery = min(self.battery + CHARGE_RATE, 100)
            self.altitude = 0
            self.speed = 0
            if self.battery == 100:
                self.state = "ucus"
                self.altitude = 800.0
                self.speed = 120.0
                self.angle = random.uniform(0, 2 * math.pi)



        lat = CENTER_LAT + RADIUS_DEG * math.sin(self.angle)
        lon = CENTER_LON + RADIUS_DEG * math.cos(self.angle)

        # Merkezden uzaklastikca sinyal zayiflasin; haberlesme bozulmasi temasi
        distance = math.hypot(lat - CENTER_LAT, lon - CENTER_LON)
        signal = -50 - distance * 600 + random.uniform(-3, 3)

        return {
            "uav_id": self.uav_id,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "latitude": round(lat, 6),
            "longitude": round(lon, 6),
            "altitude_m": round(self.altitude, 1),
            "speed_kmh": round(self.speed, 1),
            "battery_pct": round(self.battery, 2),
            "signal_dbm": round(signal, 1),
        }


def send_to_api(client: httpx.Client, payload: dict) -> None:
    response = client.post(API_URL, json=payload, timeout=5)
    response.raise_for_status()


def main() -> None:
    fleet = [Uav(i + 1) for i in range(UAV_COUNT)]
    with httpx.Client() as client:
        while True:
            for uav in fleet:
                payload = uav.step()
                try:
                    send_to_api(client, payload)
                except Exception as exc:  # noqa: BLE001
                    print(f"Gonderim hatasi: {exc}")
            time.sleep(INTERVAL_SEC)


if __name__ == "__main__":
    main()
