#!/usr/bin/env bash
# up.sh — stack con GPU solo si hay NVIDIA disponible, si no en CPU.
# Reenvía sus argumentos a `docker compose`:
#
#   ./up.sh up -d                              # sistema final (CPU o GPU, automático)
#   ./up.sh --profile app-interna up -d        # Streamlit
#   ./up.sh --profile entrenamiento up -d      # entrenamiento
#   ./up.sh down                               # detener (no necesita GPU)
#   CPU=1 ./up.sh up -d                        # forzar CPU aunque haya GPU
#   GPU=1 ./up.sh up -d                        # forzar GPU (falla si no hay)
#
# Nota: tras conectar/desconectar la eGPU, re-ejecuta el script
# (Docker no la enchufa en caliente a contenedores ya creados).
set -euo pipefail
cd "$(dirname "$0")"

FILES=(-f docker-compose.yml)

if [ "${CPU:-0}" = "1" ]; then
  echo "[up.sh] CPU forzado (CPU=1)."
elif [ "${GPU:-0}" = "1" ] || nvidia-smi -L 2>/dev/null | grep -q '^GPU '; then
  echo "[up.sh] GPU detectada, activando docker-compose.gpu.yml."
  FILES+=(-f docker-compose.gpu.yml)
else
  echo "[up.sh] Sin GPU, modo CPU."
fi

exec docker compose "${FILES[@]}" "$@"
