# KAGE Web App

Next.js frontend + Python `kage-api` headless service. **Caregivers use only the browser.**

## Quick start

From the repo:

```bash
cd kage-web
npm install
npm run dev
```

That starts **both** the Python `kage-api` (REST + WebSocket) and the Next.js UI. Open **http://localhost:3000/app** — chat, tools, sensors, camera, and system status are all in the web UI.

**One-time Python setup** (if not done already):

```bash
pip install -r kage-api/requirements.txt
```

### Alternative launchers

**Windows** — double-click or run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start_kage.ps1
```

**Linux / macOS:**

```bash
chmod +x scripts/start_kage.sh
./scripts/start_kage.sh
```

## What runs in the background

| Service | Port | Role |
|---------|------|------|
| `kage-api` | 8000 REST, 8765 WS | Agent, tools, ELSA, camera stream |
| `kage-web` | 3000 | Next.js UI (landing + `/app` console) |
| Ollama (optional) | 11434 | Local LLM — start separately if needed |

## Web console (`/app`)

- **Chat** — governed agent via WebSocket
- **Sensors** — live ELSA telemetry
- **Camera** — MJPEG feed + capture / LLaVA actions
- **Tools** — full catalog from `GET /api/tools`; param dialogs for search, files, calculator, etc.
- **Audit** — route and tool log
- **System** — API / WS / ELSA / Ollama status; set ELSA IP from the browser

## API endpoints (used by the web UI)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/status` | Health: ELSA, Ollama, camera, WS |
| GET | `/api/sensors/latest` | ELSA JSON (+ `connected`, `source`) |
| GET | `/api/tools` | Web tool catalog with param schemas |
| POST | `/api/tools/run` | Run a tool (REST alternative to WS) |
| GET | `/api/settings` | Runtime settings |
| POST | `/api/settings/elsa` | `{ "ip": "192.168.4.1" }` |
| POST | `/api/chat` | REST chat (WS preferred for streaming) |
| GET | `/video_feed` | MJPEG camera |

## Environment

```bash
# kage-web/.env.local
NEXT_PUBLIC_KAGE_API_URL=http://localhost:8000
NEXT_PUBLIC_KAGE_WS_URL=ws://localhost:8765

# Optional — kage-api
MOCHI_SERVER_IP=192.168.4.1
KAGE_API_PORT=8000
KAGE_WS_PORT=8765
```

## Architecture

```
Browser (Next.js /app)
    │  REST + WebSocket
    ▼
kage-api (Python, headless)
    ├── tools/registry.py + main.py callables
    ├── LangGraph agent (ChatAgent)
    ├── ELSA / Mochi client
    └── web_hosting WebSocket + video feed
```

Tools **execute in Python**; the web UI **triggers** them. Do not rewrite tool logic in Next.js.

## Manual dev (split terminals, optional)

If you prefer running services separately:

```bash
# Terminal 1
python kage-api/main.py

# Terminal 2
cd kage-web && npm run dev:web
```

## Structure

| Path | Role |
|------|------|
| `kage-web/` | Next.js UI |
| `kage-api/` | FastAPI gateway + tool/settings services |
| `scripts/start_kage.ps1` | One-click Windows launcher |
| `tools/` | Python tool implementations |
| `web_hosting/` | WebSocket server + camera frames |
