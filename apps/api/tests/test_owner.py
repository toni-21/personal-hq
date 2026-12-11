import secrets
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, update
from sqlalchemy.pool import StaticPool

from app import database, owner
from app.main import app

path = "/api/auth/"
headers = {"Origin": "http://localhost:3000", "X-HQ-Request": "1"}


@patch.dict("os.environ", HQ_WEB_PORT="3000")
def test_guards() -> None:
    c = TestClient(app, base_url="http://localhost")
    for extra in (
        {},
        {"Origin": headers["Origin"]},
        dict(headers, Origin="https://evil.invalid"),
    ):
        assert c.post(path + "login", headers=extra, json={}).status_code == 403
    assert c.post(path + "logout", headers=headers, content="{}").status_code == 403
    assert c.get(path + "state", headers={"host": "evil.invalid"}).status_code == 400
    secret = secrets.token_urlsafe()
    r = c.post(path + "login", headers=headers, json={"password": secret})
    assert r.status_code == 422 and secret not in r.text


def test_lifecycle() -> None:
    db = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    owner.metadata.create_all(db)
    with db.begin() as conn:
        conn.execute(owner.access.insert().values(id=1, failures=0))
    with (
        patch.object(database, "engine", return_value=db),
        patch.dict("os.environ", HQ_WEB_PORT="3000"),
    ):
        c = TestClient(app, base_url="http://localhost", headers=headers)
        assert c.get(path + "state").json() == {"setup": True, "profile": None}
        assert c.post(path + "activity", json={}).status_code == 401
        password = " " + secrets.token_urlsafe() + " "
        credentials = {"username": "test", "password": password}
        data = dict(credentials, theme="dark", code=owner.setup_code())
        with db.begin() as conn:
            conn.execute(
                update(owner.access).values(
                    setup_expires_at=datetime.now(UTC) - timedelta(seconds=1)
                )
            )
        assert c.post(path + "setup", json=data).status_code == 401
        code = owner.setup_code()
        for _ in range(5):
            assert c.post(path + "setup", json=data).status_code in (401, 429)
        data["code"] = code
        assert c.post(path + "setup", json=data).status_code == 429
        with db.begin() as conn:
            conn.execute(
                update(owner.access).values(
                    blocked_until=datetime.now(UTC) - timedelta(seconds=1)
                )
            )
        r = c.post(path + "setup", json=data)
        assert r.json()["profile"]["timezone"] == "Europe/London"
        assert r.headers["cache-control"] == "no-store"
        assert "HttpOnly" in r.headers["set-cookie"]
        assert c.post(path + "setup", json=data).status_code == 409
        changed = c.post(path + "profile", json={"theme": "light"})
        assert changed.status_code == 200
        assert changed.json()["profile"]["timezone"] == "Europe/London"
        profile = {
            "display_name": "Test",
            "timezone": "Invalid",
            "locale": "en-US",
            "theme": "light",
        }
        assert c.post(path + "profile", json=profile).status_code == 422
        profile["timezone"] = "America/New_York"
        assert (
            c.post(path + "profile", json=profile).json()["profile"]["theme"] == "light"
        )
        old = c.cookies["hq_session"]
        assert (
            c.post(
                path + "login", json=dict(credentials, password=password.strip())
            ).status_code
            == 401
        )
        assert (
            c.post(path + "login", json=dict(credentials, username="TEST")).status_code
            == 200
        )
        assert c.post(path + "login", json=credentials).status_code == 200
        assert c.cookies["hq_session"] != old
        with db.begin() as conn:
            assert len(conn.execute(select(owner.sessions)).all()) == 1
            conn.execute(
                update(owner.sessions).values(
                    expires_at=datetime.now(UTC) + timedelta(days=2)
                )
            )
        assert "set-cookie" not in c.get(path + "state").headers
        assert "set-cookie" in c.post(path + "activity", json={}).headers
        assert "set-cookie" not in c.post(path + "activity", json={}).headers
        with db.begin() as conn:
            conn.execute(
                update(owner.sessions).values(
                    expires_at=datetime.now(UTC) - timedelta(seconds=1)
                )
            )
        assert c.post(path + "activity", json={}).status_code == 401
        assert c.get(path + "state").json() == {"setup": False, "profile": None}
        c.post(path + "login", json=credentials)
        replacement = "short"
        owner.reset_password(replacement)
        assert c.post(path + "profile", json=profile).status_code == 401
        assert c.post(path + "login", json=credentials).status_code == 401
        credentials["password"] = replacement
        tls = TestClient(
            app,
            base_url="https://localhost",
            headers=dict(headers, Origin="https://localhost:3000"),
        )
        login = tls.post(path + "login", json=credentials)
        assert login.status_code == 200 and "Secure" in login.headers["set-cookie"]
        token = tls.cookies["hq_session"]
        assert tls.post(path + "logout", json={}).status_code == 200
        assert "hq_session" not in tls.cookies
        assert (
            tls.post(
                path + "activity", json={}, headers={"Cookie": "hq_session=" + token}
            ).status_code
            == 401
        )
