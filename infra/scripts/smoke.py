"""Check the running local stack from the same endpoints a browser uses."""

import json
import os
from pathlib import Path
from urllib.request import urlopen

# Read the same private .env that Compose uses, without overriding the shell.
env = Path(__file__).resolve().parents[2] / ".env"
if env.exists():
    for line in env.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))

api = int(os.getenv("HQ_API_PORT", "8000"))
web = int(os.getenv("HQ_WEB_PORT", "3000"))

for port, path, expected in [
    (api, "/health", {"status": "ok"}),
    (api, "/ready", {"status": "ready"}),
    (web, "/health", {"status": "ok"}),
    (web, "/api/status", {"ready": True}),
]:
    with urlopen(f"http://127.0.0.1:{port}{path}", timeout=10) as response:
        if json.load(response) != expected:
            raise SystemExit(f"Unexpected response from {port}{path}")
    print(f"OK {port}{path}")
