from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Telemetry
from app.schemas import TelemetryIn, TelemetryOut
import logging
import redis
from app.cache import r

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/telemetry", tags=["telemetry"])


@router.post("", response_model=TelemetryOut, status_code=201)
def create_telemetry(payload: TelemetryIn, db: Session = Depends(get_db)):
    """Tek bir telemetri kaydini veritabanina yazar.

    1. gun: simulator dogrudan buraya POST eder.
    3. gun: simulator RabbitMQ'ya yazar, consumer bu mantigi cagirir.
    """
    record = Telemetry(**payload.model_dump())
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("/latest", response_model=list[TelemetryOut])
def latest_positions(db: Session = Depends(get_db)):
    """Her IHA'nin son konumu: once Redis, olmazsa veritabani."""
    try:
        ids = r.smembers("uav:ids")                       # 1
        if ids:
            keys = [f"uav:{uav_id}:last" for uav_id in ids]  # 2
            values = r.mget(keys)                          # 3
            sonuc = [TelemetryOut.model_validate_json(v)   # 4
                     for v in values if v is not None]
            if sonuc:
                return sonuc
    except redis.RedisError as e:
        logger.warning("Redis okunamadi, veritabanina donuluyor: %s", e)

    return _latest_from_db(db)                             # 5


def _latest_from_db(db: Session):
    subq = (
        select(Telemetry.uav_id, Telemetry.recorded_at)
        .distinct(Telemetry.uav_id)
        .order_by(Telemetry.uav_id, Telemetry.recorded_at.desc())
        .subquery()
    )
    stmt = select(Telemetry).join(
        subq,
        (Telemetry.uav_id == subq.c.uav_id)
        & (Telemetry.recorded_at == subq.c.recorded_at),
    )
    return db.execute(stmt).scalars().all()


@router.get("/{uav_id}/history", response_model=list[TelemetryOut])
def history(
    uav_id: str,
    limit: int = Query(default=200, le=1000),
    db: Session = Depends(get_db),
):
    """Bir IHA'nin gecmis rotasi, en yeniden eskiye."""
    stmt = (
        select(Telemetry)
        .where(Telemetry.uav_id == uav_id)
        .order_by(Telemetry.recorded_at.desc())
        .limit(limit)
    )
    rows = db.execute(stmt).scalars().all()
    if not rows:
        raise HTTPException(status_code=404, detail="Bu IHA icin kayit yok")
    return rows
