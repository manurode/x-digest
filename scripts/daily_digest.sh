#!/bin/bash
# daily_digest.sh — Script wrapper para el cron job de x-digest
# Ejecuta el pipeline y guarda el output para que el agente Hermes lo procese.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
OUTPUT_DIR="/tmp/x-digest"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

mkdir -p "$OUTPUT_DIR"

# Asegurar que xurl está en el PATH
export PATH="$HOME/.local/bin:$PATH"

cd "$PROJECT_DIR"

echo "[$(date)] Starting x-digest pipeline..."

# Ejecutar pipeline
python -m src.pipeline \
    -n 100 \
    -m 30 \
    -c "$PROJECT_DIR/config.yaml" \
    -o "$OUTPUT_DIR/pipeline_${TIMESTAMP}.json" \
    2>&1

EXIT_CODE=$?

if [ $EXIT_CODE -eq 0 ]; then
    echo "[$(date)] Pipeline completed successfully."
    # Imprimir el path del archivo de contexto para el cron job
    echo "CONTEXT_FILE=$OUTPUT_DIR/pipeline_${TIMESTAMP}.txt"
else
    echo "[$(date)] Pipeline failed with exit code $EXIT_CODE."
    exit $EXIT_CODE
fi
