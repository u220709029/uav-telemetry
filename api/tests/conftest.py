import os
from fastapi.testclient import TestClient

from app.database import get_db
from app.main import app
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Telemetry  # noqa: F401  (tabloyu metadata'ya kaydetmek icin)

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql://telemetry:telemetry@127.0.0.1:5433/telemetry_test",
)


@pytest.fixture(scope="session")
def engine():
    """Test veritabani baglantisi; sema bir kez kurulur, sonunda silinir."""
    motor = create_engine(TEST_DATABASE_URL)
    Base.metadata.create_all(bind=motor)
    yield motor
    Base.metadata.drop_all(bind=motor)
    motor.dispose()


@pytest.fixture
def SessionTest(engine):
    """Her teste taze bir oturum fabrikasi verir."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture(autouse=True)
def temiz_tablo(engine):
    """Her testten once tabloyu bosaltir, testler birbirini etkilemesin."""
    with engine.begin() as baglanti:
        baglanti.execute(text("TRUNCATE telemetry RESTART IDENTITY"))
    yield


@pytest.fixture
def client(SessionTest):
    """Uygulamayi test veritabanina baglayan HTTP istemcisi."""
    def get_db_override():
        with SessionTest() as session:
            yield session

    app.dependency_overrides[get_db] = get_db_override
    yield TestClient(app)
    app.dependency_overrides.clear()