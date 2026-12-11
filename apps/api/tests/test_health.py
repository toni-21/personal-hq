from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, base_url="http://localhost")


def test_health() -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_ready() -> None:
    with patch("app.main.probe", return_value=True):
        assert client.get("/ready").status_code == 200


def test_failure_is_private() -> None:
    from sqlalchemy.exc import OperationalError

    with patch(
        "app.main.probe", side_effect=OperationalError("private", {}, Exception())
    ):
        response = client.get("/ready")
    assert response.status_code == 503
    assert "private" not in response.text
