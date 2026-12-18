import copy

import pytest
from fastapi.testclient import TestClient

from app.main import app, data_loader


@pytest.fixture(autouse=True)
def reset_data():
    data_loader.reset()
    yield
    data_loader.reset()


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
