#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if ! command -v uv >/dev/null 2>&1; then
    echo "Install uv separately, then rerun make setup. No system tools are installed by this script." >&2
    exit 1
fi
if ! PATCH_DUEL_SETUP_PYTHON="$(uv python find --cache-dir "$PWD/.data/cache/uv" --no-python-downloads 3.12)"; then
    echo "Python 3.12 was not found. Install it with 'uv python install 3.12', then rerun make setup." >&2
    exit 1
fi
node -e 'if(process.versions.node.split(".")[0] !== "24") { throw Error("Node 24 LTS is required"); }'
uv sync --frozen --python "$PATCH_DUEL_SETUP_PYTHON" --no-python-downloads --cache-dir "$PWD/.data/cache/uv"
(cd frontend && npm ci --cache "$PWD/../.data/cache/npm")
mkdir -p .data/docker
DOCKER_CONFIG="${DOCKER_CONFIG:-$PWD/.data/docker}" docker build --tag patch-duel-runner:1 runner
