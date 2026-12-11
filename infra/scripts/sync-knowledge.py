#!/usr/bin/env python3
"""Sync the Markdown knowledge export into the Open WebUI knowledge base.

Files are matched by filename, updated in place with their existing Open WebUI
file id, and removed from the knowledge base when the local file disappears.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
HQ = ROOT / "knowledge" / "hq"
BASE = os.getenv("OPEN_WEBUI_PUBLIC_URL", "http://127.0.0.1:3000").rstrip("/")
NAME = "Personal HQ"


def setting(name: str, default: str = "") -> str:
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith(name + "="):
            return line.split("=", 1)[1].strip()
    return default


def local_files() -> dict[str, Path]:
    files: dict[str, Path] = {}
    for folder in (HQ, HQ / "weeks"):
        if not folder.exists():
            continue
        for path in sorted(folder.glob("*.md")):
            files[path.name] = path

    vault = Path(
        setting("HQ_NOTES_DIR", str(Path.home() / "Documents" / "PersonalHQNotes"))
    ).expanduser()
    if vault.is_dir():
        for path in sorted(vault.rglob("*.md")):
            relative = path.relative_to(vault)
            if any(part.startswith(".") for part in relative.parts):
                continue
            files["note-" + relative.as_posix().replace("/", "__")] = path
    return files


def main() -> int:
    key = setting("OPEN_WEBUI_API_KEY")
    if not key:
        print("OPEN_WEBUI_API_KEY is not set.", file=sys.stderr)
        return 1
    headers = {"Authorization": f"Bearer {key}"}
    files = local_files()
    if not files:
        print("No knowledge files to sync.")
        return 0

    listing = requests.get(f"{BASE}/api/v1/knowledge/", headers=headers, timeout=20)
    listing.raise_for_status()
    found = next(
        (item for item in listing.json().get("items", []) if item.get("name") == NAME),
        None,
    )
    if found:
        knowledge_id = found["id"]
    else:
        created = requests.post(
            f"{BASE}/api/v1/knowledge/create",
            headers={**headers, "Content-Type": "application/json"},
            json={
                "name": NAME,
                "description": "Endeavour summaries, tasks, commitments and reviews.",
                "access_grants": [],
            },
            timeout=30,
        )
        created.raise_for_status()
        knowledge_id = created.json()["id"]

    attached = requests.get(
        f"{BASE}/api/v1/knowledge/{knowledge_id}/files",
        headers=headers,
        timeout=20,
    )
    attached.raise_for_status()
    existing = {
        item["filename"]: item["id"]
        for item in attached.json().get("items", [])
        if item.get("filename")
    }

    failed = 0
    for name, path in files.items():
        content = path.read_text()
        file_id = existing.get(name)
        try:
            if file_id:
                response = requests.post(
                    f"{BASE}/api/v1/files/{file_id}/data/content/update",
                    headers={**headers, "Content-Type": "application/json"},
                    json={"content": content},
                    timeout=120,
                )
                if response.status_code == 404:
                    file_id = None
                else:
                    response.raise_for_status()
                    continue
            uploaded = requests.post(
                f"{BASE}/api/v1/files/",
                headers=headers,
                files={"file": (name, content.encode(), "text/markdown")},
                timeout=120,
            )
            uploaded.raise_for_status()
            file_id = uploaded.json()["id"]
            linked = requests.post(
                f"{BASE}/api/v1/knowledge/{knowledge_id}/file/add",
                headers={**headers, "Content-Type": "application/json"},
                json={"file_id": file_id},
                timeout=120,
            )
            linked.raise_for_status()
            existing[name] = file_id
        except requests.RequestException as error:
            failed += 1
            print(f"Failed {name}: {error}", file=sys.stderr)

    for name, file_id in list(existing.items()):
        if name in files:
            continue
        try:
            requests.post(
                f"{BASE}/api/v1/knowledge/{knowledge_id}/file/remove",
                headers={**headers, "Content-Type": "application/json"},
                json={"file_id": file_id},
                timeout=30,
            )
            requests.delete(f"{BASE}/api/v1/files/{file_id}", headers=headers, timeout=30)
            print(f"Removed stale {name}")
        except requests.RequestException as error:
            failed += 1
            print(f"Failed to remove {name}: {error}", file=sys.stderr)

    print(f"Synced {len(files)} files into {NAME} ({knowledge_id})")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
