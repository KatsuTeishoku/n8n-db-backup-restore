#!/usr/bin/env bash
set -euo pipefail

if docker ps >/dev/null 2>&1; then
  DK="docker"
else
  DK="sudo docker"
fi

load_env() {
  if [ ! -f .env ]; then
    echo "[error] .env not found. Run ./scripts/bootstrap.sh first." >&2
    exit 1
  fi
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
}
