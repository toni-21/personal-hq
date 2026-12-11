#!/bin/sh
# Nightly Markdown export followed by the Open WebUI knowledge sync.
set -eu
cd "$(dirname "$0")/../.."
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
/usr/local/bin/python3 infra/scripts/export-knowledge.py
/usr/local/bin/python3 infra/scripts/sync-knowledge.py
