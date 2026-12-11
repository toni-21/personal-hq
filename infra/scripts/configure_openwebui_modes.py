#!/usr/bin/env python3
"""Create the Economy, Balanced and Deep Open WebUI model presets."""

import copy
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODES = {
    "hq-economy": ("google/gemini-3.1-flash-lite", "personal-hq"),
    "hq-balanced": ("deepseek/deepseek-v4.1-flash", "personal-hq"),
    "hq-deep": ("openai/gpt-6-luna-pro", "personal-hq-deep"),
}
NAMES = {
    "hq-economy": "Economy",
    "hq-balanced": "Balanced",
    "hq-deep": "Deep Work",
}
DESCRIPTIONS = {
    "hq-economy": (
        "Cheapest mode. Simple lookups, short drafts and quick questions. "
        "Skip it for planning or multi-step record changes."
    ),
    "hq-balanced": (
        "Daily default. Live tools, focused context and notes for normal planning, "
        "reviews and confirmed changes."
    ),
    "hq-deep": (
        "Highest cost. Complex planning, long research and difficult trade-offs. "
        "Use sparingly and keep the question specific."
    ),
}


def setting(name: str, default: str = "") -> str:
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text().splitlines():
            if line.startswith(f"{name}="):
                return line.split("=", 1)[1].strip().strip("\"'")
    return default


class OpenWebUI:
    def __init__(self, base: str, key: str) -> None:
        self.base = base.rstrip("/")
        self.key = key

    def request(self, method: str, path: str, payload: dict | None = None):
        data = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(
            f"{self.base}{path}",
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self.key}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                body = response.read()
                return json.loads(body) if body else None
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            raise RuntimeError(f"{method} {path} returned HTTP {exc.code}.") from None
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Cannot reach Open WebUI at {self.base}: {exc.reason}"
            ) from None

    def model(self, model_id: str) -> dict | None:
        quoted = urllib.parse.quote(model_id, safe="")
        return self.request("GET", f"/api/v1/models/model?id={quoted}")

    def base_model_ids(self) -> set[str]:
        rows = self.request("GET", "/api/v1/models/base") or []
        return {row.get("id") for row in rows if row.get("id")}

    def create(self, payload: dict) -> None:
        self.request("POST", "/api/v1/models/create", payload)


def preset_payload(
    template: dict, preset_id: str, name: str, base_model_id: str
) -> dict:
    meta = copy.deepcopy(template.get("meta") or {})
    meta["description"] = DESCRIPTIONS.get(preset_id, meta.get("description", ""))
    payload = {
        "id": preset_id,
        "name": name,
        "base_model_id": base_model_id,
        "meta": meta,
        "params": copy.deepcopy(template.get("params") or {}),
        "is_active": True,
    }
    if template.get("access_grants"):
        payload["access_grants"] = copy.deepcopy(template["access_grants"])
    return payload


def sync(client: OpenWebUI, dry_run: bool = False) -> list[str]:
    templates: dict[str, dict] = {}
    for base_model_id, template_id in MODES.values():
        if template_id not in templates:
            template = client.model(template_id)
            if not template:
                raise RuntimeError(f"Template {template_id} is missing.")
            templates[template_id] = template

    wanted_bases = {base_model_id for base_model_id, _ in MODES.values()}
    missing_bases = sorted(wanted_bases - client.base_model_ids())
    if missing_bases:
        raise RuntimeError(
            "Base models are missing from Open WebUI: " + ", ".join(missing_bases)
        )

    missing = [preset for preset in MODES if not client.model(preset)]
    if dry_run:
        return missing

    for preset in missing:
        base_model_id, template_id = MODES[preset]
        client.create(
            preset_payload(
                templates[template_id], preset, NAMES[preset], base_model_id
            )
        )
    return missing


def main() -> int:
    dry_run = "--dry-run" in sys.argv[1:]
    key = setting("OPEN_WEBUI_API_KEY")
    if not key:
        print("OPEN_WEBUI_API_KEY is not set in .env.", file=sys.stderr)
        return 1
    base = setting("OPEN_WEBUI_PUBLIC_URL", "http://127.0.0.1:3000")
    try:
        created = sync(OpenWebUI(base, key), dry_run=dry_run)
    except RuntimeError as exc:
        print(f"Mode presets were not changed: {exc}", file=sys.stderr)
        return 1
    if not created:
        print("All mode presets already exist.")
    elif dry_run:
        print("Would create: " + ", ".join(created))
    else:
        print("Created: " + ", ".join(created))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
