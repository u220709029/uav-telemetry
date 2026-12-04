from fastapi import FastAPI

from app.database import Base, engine
from app.routers import telemetry

# Ilk gun icin yeterli. Ileride Alembic ile migrasyona gecilebilir
# Gelistirme icin yeterli; ileride Alembic ile migrasyona gecilecek.
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="IHA Telemetri Takip Servisi",
    description="Gercek zamanli telemetri toplama, saklama ve yayinlama servisi.",
    version="0.1.0",
)

app.include_router(telemetry.router)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "version": "0.1.0"}


# TODO (4. hafta): WebSocket ucu
# @app.websocket("/ws/telemetry")
# async def telemetry_stream(websocket: WebSocket): ...
