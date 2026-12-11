
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert
from app.database import get_db
from app.models import Telemetry
from app.schemas import TelemetryIn, TelemetryOut
import logging
import redis
from app.cache import r
from datetime import datetime

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/telemetry", tags=["telemetry"])


@router.post("", response_model=TelemetryOut, status_code=201)
def create_telemetry(payload: TelemetryIn, response: Response, db: Session = Depends(get_db)):
    """Tek bir telemetri kaydini veritabanina yazar.

    Normal akista veriyi consumer yaziyor; bu uc manuel test ve
    harici istemciler icin duruyor.
    """
    stmt = (
        insert(Telemetry)
        .values(**payload.model_dump())
        .on_conflict_do_nothing(index_elements=["uav_id", "recorded_at"])
        .returning(Telemetry.id)
    )
    yeni_id = db.execute(stmt).scalar_one_or_none()
    db.commit()

    if yeni_id is not None:
        return TelemetryOut(id=yeni_id, **payload.model_dump())

    response.status_code = 200
    return db.execute(
        select(Telemetry).where(
            Telemetry.uav_id == payload.uav_id,
            Telemetry.recorded_at == payload.recorded_at,
        )
    ).scalar_one()


@router.get("/latest", response_model=list[TelemetryOut])
def latest_positions(db: Session = Depends(get_db)):
    """Her IHA'nin son bilinen konumu.

    Once Redis cache'inden okur; cache bos ya da erisilemez durumdaysa
    veritabanina duser."""
    try:
        ids = r.smembers("uav:ids")
        if ids:
            keys = [f"uav:{uav_id}:last" for uav_id in ids]
            values = r.mget(keys)
            sonuc = [TelemetryOut.model_validate_json(v)
                     for v in values if v is not None]
            if sonuc:
                return sonuc
    except redis.RedisError as e:
        logger.warning("Redis okunamadi, veritabanina donuluyor: %s", e)

    return _latest_from_db(db)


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
    limit: int = Query(default=200, ge=1, le=1000),
    before: datetime | None = Query(
        default=None,
        description="Bu zaman damgasından (UTC) daha eski kayıtları getirir.",
    ),
    db: Session = Depends(get_db),
):
    """Bir IHA'nin gecmis rotasi, en yeniden eskiye; sayfalama icin before imleci."""
    stmt = select(Telemetry).where(Telemetry.uav_id == uav_id)

    if before is not None:
        stmt = stmt.where(Telemetry.recorded_at < before)

    stmt = stmt.order_by(Telemetry.recorded_at.desc()).limit(limit)
    rows = db.execute(stmt).scalars().all()

    if not rows and before is None:
        raise HTTPException(status_code=404, detail="Bu IHA icin kayit yok")

    return rows
