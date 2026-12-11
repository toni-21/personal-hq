#!/bin/sh
set -eu

# Finder launches apps with a minimal PATH; add the usual tool locations before
# resolving docker, make or anything else.
PATH="${PATH:+$PATH:}/usr/local/bin:/opt/homebrew/bin:/Applications/Docker.app/Contents/Resources/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export PATH

# Resolve the bundle that contains this script.
bundle=$(cd "$(dirname "$0")/.." && pwd)
repo=$(cat "$bundle/Resources/repo.path")
log_dir="$HOME/Library/Logs/PersonalHQ"
mkdir -p "$log_dir"
log="$log_dir/launcher.log"
exec >>"$log" 2>&1

message() {
  title=$1
  body=$2
  choice=$(osascript -e \
    "display dialog \"$body\" with title \"$title\" buttons {\"Show log\", \"OK\"} default button \"OK\"" \
    2>/dev/null || true)
  case "$choice" in
    *"Show log"*) open -a Console "$log" 2>/dev/null || open "$log" 2>/dev/null || true ;;
  esac
}

docker_message() {
  title=$1
  body=$2
  choice=$(osascript -e \
    "display dialog \"$body\" with title \"$title\" buttons {\"Open Docker\", \"Show log\", \"OK\"} default button \"OK\"" \
    2>/dev/null || true)
  case "$choice" in
    *"Open Docker"*) open -a Docker ;;
    *"Show log"*) open -a Console "$log" 2>/dev/null || open "$log" 2>/dev/null || true ;;
  esac
}

lock="$log_dir/launch.lock"
if ! mkdir "$lock" 2>/dev/null; then
  pid=$(cat "$lock/pid" 2>/dev/null || true)
  if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
    message "Personal HQ is already starting" \
      "Wait for the current launch to finish. Log: $log"
    exit 0
  fi
  rm -rf "$lock"
  if ! mkdir "$lock" 2>/dev/null; then
    exit 0
  fi
fi
echo $$ > "$lock/pid"
trap 'rm -rf "$lock"' EXIT INT TERM

if [ ! -f "$repo/Makefile" ]; then
  message "Personal HQ could not start" \
    "The repository path is missing: $repo. Rerun make launcher. Log: $log"
  exit 1
fi

port=$(sed -n 's/^HQ_WEB_PORT=//p' "$repo/.env" 2>/dev/null | tail -1)
port=${port:-3000}
url="http://localhost:$port"

if [ "${HQ_LAUNCH_DRY_RUN:-0}" = "1" ]; then
  echo "repo=$repo"
  echo "url=$url"
  exit 0
fi

docker_bin=${HQ_DOCKER:-}
if [ -z "$docker_bin" ]; then
  if command -v docker >/dev/null 2>&1; then
    docker_bin=docker
  else
    for candidate in \
      /usr/local/bin/docker \
      /opt/homebrew/bin/docker \
      /Applications/Docker.app/Contents/Resources/bin/docker; do
      if [ -x "$candidate" ]; then
        docker_bin=$candidate
        break
      fi
    done
  fi
fi

if [ -z "$docker_bin" ]; then
  docker_message "Docker is not installed" \
    "Install Docker Desktop, then try again. Log: $log"
  exit 1
fi

if ! "$docker_bin" info >/dev/null 2>&1; then
  open -a Docker >/dev/null 2>&1 || true
  count=0
  timeout=${HQ_LAUNCH_DOCKER_WAIT:-120}
  while ! "$docker_bin" info >/dev/null 2>&1; do
    count=$((count + 1))
    if [ "$count" -ge "$timeout" ]; then
      docker_message "Docker did not start" \
        "Open Docker Desktop, then try again. Log: $log"
      exit 1
    fi
    sleep 1
  done
fi

cd "$repo"
if ! make up; then
  message "Personal HQ could not start" \
    "The stack failed to start. Choose Show log for details. Log: $log"
  exit 1
fi

if ! open "$url"; then
  message "Personal HQ is running" \
    "Open $url in the browser. Log: $log"
  exit 1
fi

if [ "${HQ_LAUNCH_TEST:-0}" != "1" ]; then
  osascript -e 'display notification "Personal HQ is ready" with title "Personal HQ"' \
    >/dev/null 2>&1 || true
fi
