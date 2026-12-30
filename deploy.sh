#!/usr/bin/env bash
set -euo pipefail

MODE="onprem"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode)
      MODE="${2:-onprem}"
      shift 2
      ;;
    *)
      shift
      ;;
  esac
done

if [ "$MODE" = "saas" ]; then
  COMPOSE_FILE="encryptedTrafficIDS/deployment/saas/docker-compose.yml"
elif [ "$MODE" = "onprem" ]; then
  COMPOSE_FILE="encryptedTrafficIDS/deployment/onprem/docker-compose.yml"
else
  COMPOSE_FILE="encryptedTrafficIDS/deployment/docker/docker-compose.yml"
fi

API_URL="${API_URL:-http://localhost:8000}"

echo "============================================================"
echo "  EncryptedTraffic NDR Platform - Deployment (mode=$MODE)"
echo "============================================================"

echo "[1/3] Building containers ($COMPOSE_FILE)..."
docker-compose -f "$COMPOSE_FILE" build

echo "[2/3] Starting NDR stack..."
docker-compose -f "$COMPOSE_FILE" up -d

echo "[3/3] Waiting for NDR API health check at $API_URL/health..."
for i in $(seq 1 30); do
  if curl -sf "$API_URL/health" >/dev/null 2>&1; then
    echo "  [+] NDR API is healthy!"
    break
  fi
  if [ "$i" -eq 30 ]; then
    echo "  [!] Timed out waiting for NDR API"
    exit 1
  fi
  sleep 2
done

echo ""
echo "Deployment Complete ($MODE):"
echo "  - SOC Web Console : http://localhost:3001"
echo "  - NDR FastAPI     : http://localhost:8000/docs"
