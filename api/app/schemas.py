from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TelemetryIn(BaseModel):
    """Disaridan gelen telemetri mesaji (Spring'deki request DTO)."""

    uav_id: str = Field(min_length=1, max_length=32)
    recorded_at: datetime
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    altitude_m: float = Field(ge=0)
    speed_kmh: float = Field(ge=0)
    battery_pct: float = Field(ge=0, le=100)
    signal_dbm: float
    state: str | None = None


class TelemetryOut(TelemetryIn):
    id: int
    model_config = ConfigDict(from_attributes=True)
