# KAGE repository layout

## Active product (use these)

| Path | Role |
|------|------|
| `kage-api/` | FastAPI gateway: agent loop, tools, MCP, memory, WS |
| `kage-web/` | Next.js console + landing |
| `tools/` | Shared host tools (anomaly, camera, voice, browser helpers) |
| `training/` | Thesis anomaly model train / eval / realtime inference |
| `models/` | Deployed checkpoints (`anomaly_detector.pth`, …) |
| `TheMochi/` | ESP32 / ELSA firmware & sensor sketches |
| `config.py` + `.env` | Root config / secrets (loaded by `kage-api`) |

## Supporting / research

| Path | Role |
|------|------|
| `research paper/` | Paper sources, evaluation scripts |
| `experiments/` | Experiment artifacts |
| `agents/`, `llm/`, `web_hosting/` | Legacy terminal / Flask paths (prefer `kage-api`) |
| `browser control/` | Optional Playwright Flask control (:5000) |
| `prompts/`, `utils/`, `scripts/`, `tests/` | Shared helpers & tests |

## Anomaly detection

- **Training**: `training/` (see `training/README_TRAINING.md`)
- **Runtime wrapper**: `tools/anomaly_detection.py`
- **Agent tools** (kage-api): `start_anomaly_detection`, `stop_anomaly_detection`, `batch_detect_videos` → `kage-api/core/services/anomaly.py`
- **UI**: Console → Camera → “Anomaly detection (thesis)”

## Do not commit

Runtime junk is gitignored: `browser_data/`, `*.log`, `camera/`, `kage-api/error_logs/`, `kage-api/output/`, local `brainwave-ref/` copies, etc.
