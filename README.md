# KAGE — Knowledge-Guided Edge Expert System

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Edge-resident expert system for **governed agentic assistance in home elderlycare**.  
This repository is the **software companion** to the KAGE / ELSA prototype: a six-route governance policy, host permission gate over tools, embodied environmental sensing, edge durable personalization, and a local caregiver web dashboard.

> **Scope of this branch (`KAGE_web_centric`):** runnable web-centric stack (`kage-api` + `kage-web` + ELSA firmware). Manuscripts, private datasets, browser profiles, and collected telemetry are **not** included.

---

## What this system does

| Capability | Role |
|---|---|
| Six-route policy | Maps home-care intents (comfort, vision, guarded health, web, dashboard, general chat) to tool classes |
| Host permission gate | Model proposes tool calls; host / caregiver decides (auto / ask / deny) |
| ELSA sensing | ESP32-C3 JSON contract for room telemetry; numeric claims verified (EGF) |
| Edge memory | Durable personalization stored locally under the same gates |
| Caregiver UI | Local-network dashboard for chat, sensors, camera, and audit |

---

## Repository layout

### Core application (primary)

| Path | Description |
|---|---|
| [`kage-api/`](kage-api/) | FastAPI backend: agent loop, routing, MCP tools, permissions, EGF grounding, sensors, memory, WebSocket gateway |
| [`kage-web/`](kage-web/) | Next.js caregiver dashboard and landing UI |
| [`TheMochi/`](TheMochi/) | ELSA / Mochi firmware (OLED, touch, sensor node sketches; flash/setup notes under [`TheMochi/seedstudio/`](TheMochi/seedstudio/)) |
| [`browser control/`](browser%20control/) | Browser MCP server used by the web-grounded route |
| [`config.py`](config.py) | Shared configuration loader (secrets via environment variables — **do not commit `.env`**) |
| [`requirements.txt`](requirements.txt) | Root Python dependency list (legacy / shared tooling) |
| [`kage-api/requirements.txt`](kage-api/requirements.txt) | API-specific Python dependencies |
| [`scripts/start_kage.ps1`](scripts/start_kage.ps1) / [`scripts/start_kage.sh`](scripts/start_kage.sh) | Convenience launchers for the web-centric stack |
| [`scripts/start_browser_control.py`](scripts/start_browser_control.py) | Starts the browser MCP process |

### Supporting Python packages

| Path | Description |
|---|---|
| [`agents/`](agents/) | Legacy / shared agent helpers used by older entry points |
| [`llm/`](llm/) | LLM provider managers and adapters |
| [`tools/`](tools/) | Tool registry and integrations (browser, search, anomaly helpers, etc.) |
| [`prompts/`](prompts/) | Prompt templates and policy text |
| [`utils/`](utils/) | Shared utilities |
| [`main.py`](main.py) | Legacy CLI / host entry point (prefer `kage-api` + `kage-web` for the dashboard path) |

### Optional / secondary tracks

| Path | Description |
|---|---|
| [`training/`](training/) | Separate vision / anomaly training and inference experiments (not required to run the caregiver dashboard) |
| [`experiments/`](experiments/) | Small experiment scratch scripts |
| [`web_hosting/`](web_hosting/) | Older hosting helper (superseded by `kage-web` for the main UI) |

---

## Quick start (web-centric path)

### Prerequisites

- Python 3.10+ (recommended)
- Node.js 18+ and npm
- Optional: [Ollama](https://ollama.com/) for local LLM/VLM (default edge path)
- ESP32-C3 + sensors for live ELSA telemetry (dashboard can run without hardware; env answers need the sensor contract)

### 1. Backend

```bash
cd kage-api
python -m venv .venv
# Windows: .venv\Scripts\activate
# Unix:    source .venv/bin/activate
pip install -r requirements.txt
# Create a local .env in the repo root or kage-api (gitignored).
# Set provider keys only there — never commit secrets.
uvicorn main:app --host 0.0.0.0 --port 8000
```

Or from repo root (Windows):

```powershell
.\scripts\start_kage.ps1
```

### 2. Frontend

```bash
cd kage-web
npm install
npm run dev
```

Open the local URL printed by Next.js (typically `http://localhost:3000`).

### 3. Browser tools (optional)

```bash
python scripts/start_browser_control.py
```

### 4. ELSA firmware

Flash sketches under [`TheMochi/`](TheMochi/) / [`TheMochi/seedstudio/`](TheMochi/seedstudio/) using Arduino IDE / PlatformIO as described in the firmware notes in that folder.

---

## Environment and secrets

- Copy or create a local `.env` (gitignored).
- Required keys depend on which providers you enable (e.g. Gemini, OpenRouter, NVIDIA). Local Ollama can run without cloud keys.
- **Never commit** `.env`, API keys, browser profiles, or captured sensor/chat logs.

---

## What is intentionally not in this repository

| Excluded | Reason |
|---|---|
| Manuscript / LaTeX (`research paper/`) | Submitted separately to the journal |
| Private datasets, `data/`, `camera/`, `videos/` | Privacy and size |
| Collected telemetry / `*.jsonl` dumps | Runtime artifacts |
| `browser_data/` | Local browser profiles |
| Large model weight files (`*.pt`, etc.) | Size / license; pull separately if needed |
| Nested `README.md` files | Single root README for clarity |
| Scratch / planning notes (`workplan*.md`) | Internal only |

---

## Reproducibility notes for reviewers

- **Default edge text model path:** local Ollama (see paper / `kage-api` settings for the deployed checkpoint family).
- **Routing evaluation prompts and aggregate sensor summaries** used in the manuscript should be obtained from the public archive linked in the paper’s data-availability statement (GitHub release v1.0.0 + [Zenodo DOI 10.5281/zenodo.21572163](https://doi.org/10.5281/zenodo.21572163)).
- This branch demonstrates the **implemented system**; it is an engineering prototype, not a clinically validated medical device.

---

## Citation

If you use this software, please cite the corresponding KAGE manuscript (Expert Systems with Applications submission).

**Software archive:** https://doi.org/10.5281/zenodo.21572163  
**Source code:** https://github.com/Onnesok/KAGE_edge_expert_system (release v1.0.0)

```bibtex
@article{hasan2026kage,
  title   = {KAGE: A Knowledge-Guided Edge Expert System for Governed Agentic Assistance in Elderlycare},
  author  = {Hasan, Ratul and Onon, Taznia Tabassum and Dasgupta, Aditya and Haque, Zyma Zareen and Alam, Md.~Golam Rabiul},
  journal = {Expert Systems with Applications},
  year    = {2026},
  note    = {Manuscript under review}
}

@software{hasan2026kage_software,
  author    = {Hasan, Ratul and Onon, Taznia Tabassum and Dasgupta, Aditya and Haque, Zyma Zareen and Alam, Md.~Golam Rabiul},
  title     = {{KAGE}: A Knowledge-Guided Edge Expert System for Governed Agentic Assistance in Elderlycare},
  year      = {2026},
  version   = {v1.0.0},
  url       = {https://github.com/Onnesok/KAGE_edge_expert_system},
  doi       = {10.5281/zenodo.21572163}
}
```

Plain text:

```text
Hasan, R., Onon, T. T., Dasgupta, A., Haque, Z. Z., & Alam, M. G. R. (2026).
KAGE: A Knowledge-Guided Edge Expert System for Governed Agentic Assistance in Elderlycare.
Expert Systems with Applications. (Manuscript under review)
Software archived at https://doi.org/10.5281/zenodo.21572163
```

---

## License

This project is released under the [MIT License](LICENSE).

For correspondence related to the academic submission, contact the corresponding author: **Ratul Hasan** (ratul.hasan@g.bracu.ac.bd).
