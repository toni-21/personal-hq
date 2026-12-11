from pathlib import Path

import pytest


def test_password_template_is_blank() -> None:
    template = Path(__file__).resolve().parents[3] / ".env.example"
    settings = dict(
        line.split("=", 1)
        for line in template.read_text().splitlines()
        if line and not line.startswith("#")
    )
    for key in ("HQ_APP", "HQ_MIGRATOR", "N8N_DB", "POSTGRES"):
        assert settings[f"{key}_PASSWORD"] == ""


def test_public_origin_is_trusted_and_secure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from starlette.requests import Request

    from app import auth

    monkeypatch.setenv("HQ_WEB_ORIGIN", "https://hq.example.com")
    monkeypatch.setenv("HQ_WEB_PORT", "3100")
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "scheme": "https",
            "server": ("hq.example.com", 443),
            "path": "/api/state",
            "headers": [(b"origin", b"https://hq.example.com")],
        }
    )
    assert auth.trusted(request)
    assert auth.secure(request)
