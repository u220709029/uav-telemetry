import asyncio
import logging
from contextlib import asynccontextmanager


from app.cache import async_r, son_konumlar
from app.database import Base, engine
from app.routers import telemetry
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from app.ws import manager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

Base.metadata.create_all(bind=engine)


async def telemetri_dinle():
    """uav:updates kanalini dinler, gelen her mesaji isler."""
    try:
        pubsub = async_r.pubsub()
        await pubsub.subscribe("uav:updates")
        logger.info("Kanal dinleniyor: uav:updates")

        async for mesaj in pubsub.listen():
            if mesaj["type"] != "message":
                continue
            await manager.broadcast(mesaj["data"])
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Dinleyici durdu")


@asynccontextmanager
async def lifespan(app: FastAPI):
    gorev = asyncio.create_task(telemetri_dinle())
    yield
    gorev.cancel()


app = FastAPI(
    title="IHA Telemetri Takip Servisi",
    description="Gercek zamanli telemetri toplama, saklama ve yayinlama servisi.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(telemetry.router)

# Gelistirme icin yeterli; ileride Alembic ile migrasyona gecilecek.




@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "version": "0.1.0"}

@app.websocket("/ws/telemetry")
async def telemetry_stream(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        for konum in await son_konumlar():
            await websocket.send_text(konum)

        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)

