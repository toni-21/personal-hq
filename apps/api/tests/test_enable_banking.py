import base64
import json
from pathlib import Path
from typing import cast

import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app import enable_banking
from app.finance_bank_sync import transaction_rows


def _decode(value: str) -> dict[str, object]:
    parsed = json.loads(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)))
    return cast(dict[str, object], parsed)


def _configure(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key_path = tmp_path / "enable-banking.pem"
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    session_path = tmp_path / "session.key"
    session_path.write_bytes(Fernet.generate_key())
    monkeypatch.setenv("FINANCE_BANK_SYNC_ENABLED", "true")
    monkeypatch.setenv("ENABLE_BANKING_APP_ID", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
    monkeypatch.setenv("ENABLE_BANKING_PRIVATE_KEY_FILE", str(key_path))
    monkeypatch.setenv("ENABLE_BANKING_REDIRECT_URL", "http://localhost/callback")
    monkeypatch.setenv("FINANCE_SESSION_KEY_FILE", str(session_path))


def test_signed_token_has_the_provider_claims(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _configure(monkeypatch, tmp_path)
    token = enable_banking.token()
    header_part, body_part, signature = token.split(".")
    header = _decode(header_part)
    body = _decode(body_part)
    assert header["alg"] == "RS256"
    assert header["kid"] == "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    assert body["iss"] == "enablebanking.com"
    assert body["aud"] == "api.enablebanking.com"
    assert int(str(body["exp"])) - int(str(body["iat"])) == 3600
    assert signature


def test_session_reference_round_trips(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _configure(monkeypatch, tmp_path)
    reference = enable_banking.encrypt_session("session-id")
    assert reference != "session-id"
    assert enable_banking.decrypt_session(reference) == "session-id"


def test_transactions_are_normalised_for_the_ledger() -> None:
    rows = transaction_rows(
        "account-hash",
        [
            {
                "status": "BOOK",
                "credit_debit_indicator": "DBIT",
                "transaction_amount": {"amount": "12.34", "currency": "GBP"},
                "booking_date": "2026-02-03",
                "value_date": "2026-02-02",
                "entry_reference": "ref-1",
                "creditor": {"name": "Cafe"},
            },
            {
                "status": "PDNG",
                "credit_debit_indicator": "DBIT",
                "transaction_amount": {"amount": "4.50", "currency": "GBP"},
                "value_date": "2026-02-04",
                "remittance_information": ["Pending card"],
            },
            {
                "status": "BOOK",
                "credit_debit_indicator": "CRDT",
                "transaction_amount": {"amount": "9.00", "currency": "GBP"},
                "booking_date": "2026-02-05",
                "entry_reference": "ref-3",
                "debtor": {"name": "Employer"},
                "bank_transaction_code": {"description": "Refund"},
            },
            {
                "status": "BOOK",
                "credit_debit_indicator": "DBIT",
                "transaction_amount": {"amount": "2.00", "currency": "GBP"},
                "booking_date": "2026-02-06",
                "entry_reference": "ref-4",
                "bank_transaction_code": {"description": "Monthly fee"},
            },
            {
                "status": "CNCL",
                "transaction_amount": {"amount": "1.00", "currency": "GBP"},
                "value_date": "2026-02-07",
            },
        ],
    )
    assert len(rows) == 4
    first = rows[0]
    assert first["provider_id"] == "eb-ref-1"
    assert first["kind"] == "purchase"
    assert first["status"] == "booked"
    assert first["value_on"] == "2026-02-02"
    assert first["booked_on"] == "2026-02-03"
    assert first["amount_minor"] == 1234
    assert first["merchant"] == "Cafe"
    assert rows[1]["status"] == "pending"
    assert rows[1]["booked_on"] is None
    assert rows[1]["merchant"] == "Pending card"
    assert rows[2]["kind"] == "refund"
    assert rows[3]["kind"] == "fee"
