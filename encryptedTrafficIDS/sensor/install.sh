#!/usr/bin/env bash
set -euo pipefail

CONSOLE_URL="${1:-${NDR_CONSOLE_URL:-http://localhost:8000}}"
ENROLL_TOKEN="${2:-${NDR_ENROLLMENT_TOKEN:-}}"
INTERFACE="${3:-${NDR_INTERFACE:-auto}}"

if [ -z "$ENROLL_TOKEN" ]; then
  echo "Usage: curl -sSL <console>/install.sh | bash -s -- <CONSOLE_URL> <ENROLLMENT_TOKEN> [INTERFACE]"
  exit 1
fi

echo "[*] Installing EncryptedTraffic NDR Edge Sensor..."
echo "    Console   : $CONSOLE_URL"
echo "    Interface : $INTERFACE"

INSTALL_DIR="/opt/ndr-sensor"
mkdir -p "$INSTALL_DIR"

if command -v docker >/dev/null 2>&1; then
  docker rm -f ndr-edge-sensor >/dev/null 2>&1 || true
  docker run -d \
    --name ndr-edge-sensor \
    --restart unless-stopped \
    --net=host \
    --cap-add=NET_RAW \
    --cap-add=NET_ADMIN \
    -e NDR_CONSOLE_URL="$CONSOLE_URL" \
    -e NDR_ENROLLMENT_TOKEN="$ENROLL_TOKEN" \
    -e NDR_INTERFACE="$INTERFACE" \
    -v "$INSTALL_DIR:/app/data" \
    encrypted-ndr-sensor:latest
  echo "[+] Edge Sensor container 'ndr-edge-sensor' started."
else
  echo "[!] Docker not found; install Python 3.11+ and run: python3 sensor/agent.py --console-url $CONSOLE_URL --token $ENROLL_TOKEN --interface $INTERFACE"
fi
