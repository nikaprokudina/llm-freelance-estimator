import pytest
from unittest.mock import AsyncMock


@pytest.fixture
def client(monkeypatch):
    import api.main as main_module

    monkeypatch.setattr(main_module, "init_db", AsyncMock(return_value=None))
    from fastapi.testclient import TestClient

    with TestClient(main_module.app) as c:
        yield c
