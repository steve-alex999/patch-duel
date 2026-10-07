#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -c 'import sys; assert sys.version_info[:2] == (3, 12), "Python 3.12 is required"'
node -e 'if(process.versions.node.split(".")[0] !== "24") { throw Error("Node 24 LTS is required"); }'
if command -v uv >/dev/null 2>&1; then
    uv sync --frozen --cache-dir "$PWD/.data/cache/uv"
else
    echo "Install uv separately, then rerun make setup. No system tools are installed by this script." >&2
    exit 1
fi
(cd frontend && npm ci --cache "$PWD/../.data/cache/npm")
mkdir -p .data/docker
DOCKER_CONFIG="${DOCKER_CONFIG:-$PWD/.data/docker}" docker build --tag patch-duel-runner:1 runner
