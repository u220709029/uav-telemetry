"""Sahte IHA telemetrisi ureten simulator.

2. gun: asagidaki hali calisir durumda, veriyi dogrudan API'ye POST eder.
3. gun: send_to_api yerine RabbitMQ'ya yayin yapacak sekilde degistireceksin.
"""

import math
import os
import random
import time
from datetime import datetime, timezone
import json
import pika


RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@rabbitmq:5672/")
TELEMETRY_QUEUE = os.getenv("TELEMETRY_QUEUE", "telemetry")
UAV_COUNT = int(os.getenv("UAV_COUNT", "3"))
INTERVAL_SEC = float(os.getenv("INTERVAL_SEC", "1"))

# Dairesel rota merkezi (Mugla civari)
CENTER_LAT, CENTER_LON = 37.21, 28.36
RADIUS_DEG = 0.05

RTH_BATTERY_THRESHOLD = 25.0
DISCHARGE_RATE = 0.047
CHARGE_RATE = 0.033
DESCENT_RATE_STAGE_1 = 3.5
DESCENT_RATE_STAGE_2 = 1.5
DESCENT_RATE_STAGE_3 = 0.5
DESCENT_ALTITUDE_THRESHOLD_1 = 100
DESCENT_ALTITUDE_THRESHOLD_2 = 15

STATE_UCUS = "ucus"
STATE_INIS =  "inis"
STATE_SARJ = "sarj"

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
        if self.state == STATE_UCUS:
            self.angle = (self.angle + self.angular_speed) % (2 * math.pi)
            self.battery = max(0.0, self.battery - DISCHARGE_RATE)

            if self.battery <= RTH_BATTERY_THRESHOLD:
                print(f"{self.uav_id}: {self.state} -> {STATE_INIS}")
                self.state = STATE_INIS

        elif self.state == STATE_INIS:
            self.angle = (self.angle + self.angular_speed) % (2 * math.pi)
            if self.altitude > DESCENT_ALTITUDE_THRESHOLD_1:
                descent_rate = DESCENT_RATE_STAGE_1

            elif self.altitude > DESCENT_ALTITUDE_THRESHOLD_2:
                descent_rate = DESCENT_RATE_STAGE_2
            else:
                descent_rate = DESCENT_RATE_STAGE_3

            self.altitude = max(0, self.altitude - descent_rate)
            self.battery = max(0, self.battery - DISCHARGE_RATE)

            if self.altitude == 0:
                self.speed = 0
                print(f"{self.uav_id}: {self.state} -> {STATE_SARJ}")
                self.state = STATE_SARJ

        elif self.state == STATE_SARJ:

            self.battery = min(self.battery + CHARGE_RATE, 100)
            self.altitude = 0
            self.speed = 0
            if self.battery == 100:
                print(f"{self.uav_id}: {self.state} -> {STATE_UCUS}")
                self.state = STATE_UCUS
                self.altitude = 800.0
                self.speed = 120.0


        lat = CENTER_LAT + RADIUS_DEG * math.sin(self.angle)
        lon = CENTER_LON + RADIUS_DEG * math.cos(self.angle)


        # Merkezden ve irtifadan uzaklastikca sinyal zayiflasin; haberlesme bozulmasi temasi
        distance = math.hypot(lat - CENTER_LAT, lon - CENTER_LON)
        signal = -50 - (distance * 600) - (self.altitude * 0.025) + random.uniform(-3, 3)


        return {
            "uav_id": self.uav_id,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "latitude": round(lat, 6),
            "longitude": round(lon, 6),
            "altitude_m": round(self.altitude, 1),
            "speed_kmh": round(self.speed, 1),
            "battery_pct": round(self.battery, 2),
            "signal_dbm": round(signal, 1),
            "state": self.state,
        }


def publish(channel, payload):
    channel.basic_publish(
        exchange="",
        routing_key=TELEMETRY_QUEUE,
        body=json.dumps(payload).encode(),
        properties=pika.BasicProperties(
            delivery_mode=2,
            content_type="application/json"
        )
    )


def main() -> None:
    fleet = [Uav(i + 1) for i in range(UAV_COUNT)]
    connection = pika.BlockingConnection(pika.URLParameters(RABBITMQ_URL))
    channel = connection.channel()
    channel.queue_declare(queue=TELEMETRY_QUEUE, durable=True)
    while True:
        for uav in fleet:
            payload = uav.step()
            try:
                publish(channel, payload)
            except Exception as exc:  # noqa: BLE001
                print(f"Gonderim hatasi: {exc}")
        time.sleep(INTERVAL_SEC)


if __name__ == "__main__":
    main()
