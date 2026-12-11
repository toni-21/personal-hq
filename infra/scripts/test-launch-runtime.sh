#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT

setup() {
  dir=$1
  mkdir -p "$dir/app/Contents/MacOS" "$dir/app/Contents/Resources" \
    "$dir/repo" "$dir/bin" "$dir/home"
  cp infra/launcher/launch.sh "$dir/app/Contents/MacOS/launch"
  chmod +x "$dir/app/Contents/MacOS/launch"
  printf '%s\n' "$dir/repo" > "$dir/app/Contents/Resources/repo.path"
  printf 'HQ_WEB_PORT=3999\n' > "$dir/repo/.env"
  printf 'all:\n\t@true\n' > "$dir/repo/Makefile"
  printf '#!/bin/sh\nexit 0\n' > "$dir/bin/docker"
  printf '#!/bin/sh\necho "$@" >> "%s/make.calls"\n' "$dir" > "$dir/bin/make"
  printf '#!/bin/sh\necho "$@" >> "%s/open.calls"\n' "$dir" > "$dir/bin/open"
  printf '#!/bin/sh\necho "$@" >> "%s/osascript.calls"\nexit 0\n' "$dir" > "$dir/bin/osascript"
  chmod +x "$dir/bin/"*
}

run_launch() {
  dir=$1
  HOME="$dir/home" PATH="$dir/bin:$PATH" HQ_LAUNCH_TEST=1 \
    sh "$dir/app/Contents/MacOS/launch"
}

# Happy path: make up, then the browser at the .env port.
setup "$root/ok"
run_launch "$root/ok"
grep -q "up" "$root/ok/make.calls"
grep -q "http://localhost:3999" "$root/ok/open.calls"

# A stale lock is recovered.
setup "$root/stale"
mkdir -p "$root/stale/home/Library/Logs/PersonalHQ/launch.lock"
printf '999999\n' > "$root/stale/home/Library/Logs/PersonalHQ/launch.lock/pid"
run_launch "$root/stale"
grep -q "up" "$root/stale/make.calls"

# A live lock stops the second launch.
setup "$root/active"
mkdir -p "$root/active/home/Library/Logs/PersonalHQ/launch.lock"
printf '%s\n' "$$" > "$root/active/home/Library/Logs/PersonalHQ/launch.lock/pid"
run_launch "$root/active"
test ! -f "$root/active/make.calls"
grep -q "already starting" "$root/active/osascript.calls"

# A moved repository is reported.
setup "$root/moved"
rm "$root/moved/repo/Makefile"
if run_launch "$root/moved"; then
  echo "moved repository started" >&2
  exit 1
fi
grep -q "repository path is missing" "$root/moved/osascript.calls"

# A failed make up is reported.
setup "$root/fail"
printf '#!/bin/sh\nexit 1\n' > "$root/fail/bin/make"
if run_launch "$root/fail"; then
  echo "failed make up started" >&2
  exit 1
fi
grep -q "failed to start" "$root/fail/osascript.calls"

# Finder's minimal PATH must still find the tools; the docker path is explicit.
setup "$root/path"
mv "$root/path/bin/docker" "$root/path/docker"
HOME="$root/path/home" PATH="$root/path/bin" HQ_DOCKER="$root/path/docker" \
  HQ_LAUNCH_TEST=1 /bin/sh "$root/path/app/Contents/MacOS/launch"
grep -q "up" "$root/path/make.calls"

echo "launcher runtime passed"
