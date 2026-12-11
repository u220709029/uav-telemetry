from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_recycle=1800,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    """Tum modellerin turedigi taban sinif (Spring'deki @Entity karsiligi)."""


def get_db():
    """FastAPI bagimlilik enjeksiyonu: istek basina bir DB oturumu."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
