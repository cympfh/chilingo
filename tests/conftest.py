import pytest
from fastapi.testclient import TestClient

from chilingo.app import create_app
from chilingo.config import Settings

TOKEN = "test-token"


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path, token=TOKEN, seed_url="", static_dir=tmp_path / "dist")


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


@pytest.fixture
def auth():
    return {"Authorization": f"Bearer {TOKEN}"}
