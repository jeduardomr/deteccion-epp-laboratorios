#!/usr/bin/env bash
# Elige GPU si hay NVIDIA (o GPU=1/CPU=1) y reenvía los argumentos a docker compose.
# Tras conectar/desconectar la eGPU hay que re-ejecutarlo: Docker no la enchufa en caliente.
set -euo pipefail
cd "$(dirname "$0")"

FILES=(-f docker-compose.yml)
if [ -f docker-compose.override.yml ]; then
  FILES+=(-f docker-compose.override.yml)
fi

if [ "${CPU:-0}" = "1" ]; then
  echo "[up.sh] CPU forzado (CPU=1)."
elif [ "${GPU:-0}" = "1" ] || nvidia-smi -L 2>/dev/null | grep -q '^GPU '; then
  echo "[up.sh] GPU detectada, activando docker-compose.gpu.yml."
  FILES+=(-f docker-compose.gpu.yml)
else
  echo "[up.sh] Sin GPU, modo CPU."
fi

exec docker compose "${FILES[@]}" "$@"
