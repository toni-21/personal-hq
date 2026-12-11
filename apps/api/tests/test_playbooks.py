import secrets
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

TOKEN = secrets.token_urlsafe(24)
HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Origin": "http://localhost:3000",
    "X-HQ-Request": "1",
}


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def test_index_and_read(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HQ_AI_TOKEN", TOKEN)
    monkeypatch.setenv("HQ_PLAYBOOKS_DIR", str(tmp_path))
    write(
        tmp_path / "daily-review.md",
        "---\ntitle: Daily review\ndescription: Plan the day.\n---\n# Daily review\n\nCall due_tasks.\n",
    )
    write(tmp_path / "README.md", "# ignored\n")
    write(tmp_path / "unsafe name.md", "# ignored\n")
    client = TestClient(app, base_url="http://localhost")

    index = client.get("/api/ai/playbooks", headers=HEADERS)
    assert index.status_code == 200
    assert index.json() == [
        {
            "name": "daily-review",
            "title": "Daily review",
            "description": "Plan the day.",
        }
    ]

    detail = client.get("/api/ai/playbooks/daily-review", headers=HEADERS)
    assert detail.status_code == 200
    assert detail.json()["content"].startswith("# Daily review")
    assert "Call due_tasks." in detail.json()["content"]


def test_missing_and_unsafe_names(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("HQ_AI_TOKEN", TOKEN)
    monkeypatch.setenv("HQ_PLAYBOOKS_DIR", str(tmp_path))
    client = TestClient(app, base_url="http://localhost")

    assert client.get("/api/ai/playbooks", headers=HEADERS).json() == []
    for name in ("missing", "../daily-review", "Daily-Review"):
        assert (
            client.get(f"/api/ai/playbooks/{name}", headers=HEADERS).status_code == 404
        )


def test_index_requires_the_ai_token(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("HQ_AI_TOKEN", TOKEN)
    monkeypatch.setenv("HQ_PLAYBOOKS_DIR", str(tmp_path))
    client = TestClient(app, base_url="http://localhost")

    response = client.get(
        "/api/ai/playbooks",
        headers={"Origin": "http://localhost:3000"},
    )
    assert response.status_code == 401
