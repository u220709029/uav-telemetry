import logging

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    """Bagli WebSocket istemcilerini tutar ve hepsine yayin yapar."""

    def __init__(self):
        self.baglantilar: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.baglantilar.add(websocket)
        logger.info("Istemci baglandi, toplam: %d", len(self.baglantilar))

    def disconnect(self, websocket: WebSocket):
        self.baglantilar.discard(websocket)
        logger.info("Istemci ayrildi, toplam: %d", len(self.baglantilar))

    async def broadcast(self, mesaj: str):
        for ws in list(self.baglantilar):
            try:
                await ws.send_text(mesaj)
            except Exception:
                self.disconnect(ws)


manager = ConnectionManager()