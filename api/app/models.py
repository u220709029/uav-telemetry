from datetime import datetime
from sqlalchemy import DateTime, Float, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class Telemetry(Base):
    """Bir IHA'dan gelen tek bir telemetri kaydi."""

    __tablename__ = "telemetry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    uav_id: Mapped[str] = mapped_column(String(32), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    altitude_m: Mapped[float] = mapped_column(Float, nullable=False)
    speed_kmh: Mapped[float] = mapped_column(Float, nullable=False)
    battery_pct: Mapped[float] = mapped_column(Float, nullable=False)
    signal_dbm: Mapped[float] = mapped_column(Float, nullable=False)
    state: Mapped[str | None] = mapped_column(String(8), nullable=True)

    # Gecmis rota sorgusu her zaman (uav_id, zaman) uzerinden geliyor.
    # unique: ayni mesaj iki kez islenirse ikinci satir olusmasin (idempotency).
    __table_args__ = (
        Index("ix_telemetry_uav_time", "uav_id", "recorded_at", unique=True),
    )
