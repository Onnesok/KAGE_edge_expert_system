#!/usr/bin/env bash
# KAGE web-first launcher (Linux/macOS)
# Usage: ./scripts/start_kage.sh

set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo ""
echo "========================================"
echo "  KAGE — starting web-first stack"
echo "========================================"
echo ""

export KAGE_API_PORT=8000
export KAGE_WS_PORT=8765

cd "$ROOT"
python kage-api/main.py &
API_PID=$!
echo "[1/2] KAGE API pid=$API_PID"

sleep 3

cd "$ROOT/kage-web"
if [ ! -d node_modules ]; then npm install; fi
npm run dev &
WEB_PID=$!
echo "[2/2] Next.js pid=$WEB_PID"

sleep 4
echo ""
echo "Open http://localhost:3000/app"
echo "Press Ctrl+C to stop."

trap "kill $API_PID $WEB_PID 2>/dev/null" EXIT
wait
