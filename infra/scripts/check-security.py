"""Check local exposure and known password leakage without printing secrets."""

import json
import subprocess
from pathlib import Path


def run(*args: str) -> bytes:
    return subprocess.check_output(args)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


env = Path(".env")
require(env.stat().st_mode & 0o077 == 0, "Restrict .env to its owner")
passwords = [
    line.split(b"=", 1)[1]
    for line in env.read_bytes().splitlines()
    if b"_PASSWORD=" in line and not line.startswith(b"#")
]
require(len(set(passwords)) >= 4 and all(passwords), "Check password configuration")
paths = run("git", "ls-files", "-z", "--cached", "--others", "--exclude-standard")
for name in paths.decode().split("\0"):
    if not name:
        continue
    require(name != ".env" and not name.startswith("backups/"), "Private file in Git")
    path = Path(name)
    if not path.exists():
        continue
    data = path.read_bytes()
    require(not any(secret in data for secret in passwords), f"Credential in {name}")

dc = ["docker", "compose", "--env-file", ".env", "-f", "infra/docker-compose.yml"]
for service in ("db", "api", "web"):
    container = run(*dc, "ps", "-q", service).decode().strip()
    ports = json.loads(
        run(
            "docker",
            "inspect",
            "--format",
            "{{json .NetworkSettings.Ports}}",
            container,
        )
    )
    bindings = [item for group in (ports or {}).values() for item in (group or [])]
    if service == "db":
        require(not bindings, "Database port published")
    else:
        require(
            bool(bindings) and all(item["HostIp"] == "127.0.0.1" for item in bindings),
            "Unexpected host binding",
        )
    if service == "web":
        values = run("docker", "inspect", "--format", "{{json .Config.Env}}", container)
        require(
            not any(secret in values for secret in passwords),
            "Credential in web environment",
        )
logs = run(*dc, "logs", "--no-color", "--tail", "500")
require(not any(secret in logs for secret in passwords), "Credential in recent logs")
print("Local bindings, file permissions and known-password checks passed.")
