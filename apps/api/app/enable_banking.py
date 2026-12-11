"""Server-only Enable Banking AIS client.

The private key never leaves the API container. Every request is signed with a
short-lived RS256 JWT; session ids are stored encrypted by the caller.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

BASE_URL = "https://api.enablebanking.com"


class EnableBankingError(RuntimeError):
    """A safe, user-facing provider error."""

    def __init__(self, detail: str, status: int | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class Settings:
    app_id: str
    private_key_file: str
    redirect_url: str
    session_key_file: str
    enabled: bool
    interval_hours: int
    base_url: str = BASE_URL


def settings() -> Settings:
    try:
        interval = max(1, int(os.getenv("FINANCE_SYNC_INTERVAL_HOURS", "12")))
    except ValueError:
        interval = 12
    return Settings(
        app_id=os.getenv("ENABLE_BANKING_APP_ID", "").strip(),
        private_key_file=os.getenv("ENABLE_BANKING_PRIVATE_KEY_FILE", "").strip(),
        redirect_url=os.getenv("ENABLE_BANKING_REDIRECT_URL", "").strip(),
        session_key_file=os.getenv("FINANCE_SESSION_KEY_FILE", "").strip(),
        enabled=os.getenv("FINANCE_BANK_SYNC_ENABLED", "").lower()
        in {"1", "true", "yes"},
        interval_hours=interval,
    )


def configured(config: Settings | None = None) -> bool:
    value = config or settings()
    return bool(
        value.enabled
        and value.app_id
        and value.redirect_url
        and Path(value.private_key_file).is_file()
        and Path(value.session_key_file).is_file()
    )


def require_configured(config: Settings | None = None) -> Settings:
    value = config or settings()
    if not value.enabled:
        raise EnableBankingError("Bank sync is not enabled.")
    if not value.app_id or not value.redirect_url:
        raise EnableBankingError("Enable Banking is not configured.")
    if not Path(value.private_key_file).is_file():
        raise EnableBankingError("The Enable Banking key is missing.")
    if not Path(value.session_key_file).is_file():
        raise EnableBankingError("The finance session key is missing.")
    return value


def state() -> str:
    return secrets.token_urlsafe(32)


def state_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def token(config: Settings | None = None) -> str:
    value = require_configured(config)
    raw = Path(value.private_key_file).read_bytes()
    try:
        key = serialization.load_pem_private_key(raw, password=None)
    except (ValueError, TypeError) as error:
        raise EnableBankingError("The Enable Banking key could not be read.") from error
    if not isinstance(key, rsa.RSAPrivateKey):
        raise EnableBankingError("The Enable Banking key is not an RSA key.")

    now = int(time.time())
    header = {"typ": "JWT", "alg": "RS256", "kid": value.app_id}
    body = {
        "iss": "enablebanking.com",
        "aud": "api.enablebanking.com",
        "iat": now,
        "exp": now + 3600,
    }
    signing_input = (
        _b64(json.dumps(header, separators=(",", ":")).encode("utf-8"))
        + "."
        + _b64(json.dumps(body, separators=(",", ":")).encode("utf-8"))
    )
    signature = key.sign(
        signing_input.encode("ascii"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return f"{signing_input}.{_b64(signature)}"


def _request(
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    config: Settings | None = None,
) -> Any:
    value = require_configured(config)
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        f"{value.base_url.rstrip('/')}{path}",
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token(value)}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        raw = error.read().decode("utf-8", "replace")
        detail = ""
        try:
            parsed = json.loads(raw)
            detail = str(
                parsed.get("message")
                or parsed.get("error_description")
                or parsed.get("error")
                or ""
            )
        except json.JSONDecodeError:
            detail = raw[:300]
        raise EnableBankingError(
            detail or f"Enable Banking returned {error.code}.",
            error.code,
        ) from None
    except urllib.error.URLError as error:
        raise EnableBankingError("Enable Banking is unavailable.") from error


def application(config: Settings | None = None) -> dict[str, Any]:
    result = _request("GET", "/application", config=config)
    return result if isinstance(result, dict) else {}


def aspsps(country: str, config: Settings | None = None) -> list[dict[str, Any]]:
    query = urllib.parse.urlencode({"country": country.upper()})
    result = _request("GET", f"/aspsps?{query}", config=config)
    rows = result.get("aspsps", []) if isinstance(result, dict) else []
    return [row for row in rows if isinstance(row, dict)]


def start_authorization(
    *,
    bank_name: str,
    country: str,
    state_value: str,
    valid_until: datetime | None = None,
    config: Settings | None = None,
) -> dict[str, Any]:
    value = require_configured(config)
    expiry = valid_until or (datetime.now(UTC) + timedelta(days=90))
    result = _request(
        "POST",
        "/auth",
        {
            "access": {"valid_until": expiry.astimezone(UTC).isoformat()},
            "aspsp": {"name": bank_name, "country": country.upper()},
            "state": state_value,
            "redirect_url": value.redirect_url,
            "psu_type": "personal",
        },
        config=value,
    )
    return result if isinstance(result, dict) else {}


def authorize_session(code: str, config: Settings | None = None) -> dict[str, Any]:
    result = _request("POST", "/sessions", {"code": code}, config=config)
    return result if isinstance(result, dict) else {}


def get_session(session_id: str, config: Settings | None = None) -> dict[str, Any]:
    result = _request("GET", f"/sessions/{session_id}", config=config)
    return result if isinstance(result, dict) else {}


def delete_session(session_id: str, config: Settings | None = None) -> None:
    _request("DELETE", f"/sessions/{session_id}", config=config)


def account_balances(
    account_uid: str, config: Settings | None = None
) -> list[dict[str, Any]]:
    result = _request("GET", f"/accounts/{account_uid}/balances", config=config)
    rows = result.get("balances", []) if isinstance(result, dict) else []
    return [row for row in rows if isinstance(row, dict)]


def account_transactions(
    account_uid: str,
    *,
    date_from: str,
    date_to: str,
    continuation_key: str | None = None,
    strategy: str | None = None,
    config: Settings | None = None,
) -> dict[str, Any]:
    query: dict[str, str] = {"date_from": date_from, "date_to": date_to}
    if continuation_key:
        query["continuation_key"] = continuation_key
    if strategy:
        query["strategy"] = strategy
    result = _request(
        "GET",
        f"/accounts/{account_uid}/transactions?{urllib.parse.urlencode(query)}",
        config=config,
    )
    return result if isinstance(result, dict) else {}


def _fernet(config: Settings | None = None) -> Fernet:
    value = require_configured(config)
    raw = Path(value.session_key_file).read_bytes().strip()
    try:
        return Fernet(raw)
    except (ValueError, TypeError) as error:
        raise EnableBankingError("The finance session key is invalid.") from error


def encrypt_session(session_id: str, config: Settings | None = None) -> str:
    return _fernet(config).encrypt(session_id.encode("utf-8")).decode("ascii")


def decrypt_session(reference: str, config: Settings | None = None) -> str:
    try:
        return _fernet(config).decrypt(reference.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError) as error:
        raise EnableBankingError(
            "The stored bank session could not be read."
        ) from error
