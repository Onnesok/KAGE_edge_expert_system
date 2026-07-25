"""KAGE Gateway — single web-first, agentic-first process.

One FastAPI app owns the REST API, the typed WebSocket control plane, and the
MJPEG video feed. The LLM-driven ReAct loop (core.agent) is the brain; the old
terminal-first / rule-based path is retired.
"""

from __future__ import annotations

import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, StreamingResponse

# --------------------------------------------------------------------------- #
# Path + env setup
# --------------------------------------------------------------------------- #
ROOT = Path(__file__).resolve().parents[1]
API_DIR = Path(__file__).resolve().parent
for p in (str(ROOT), str(API_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ImportError:
    pass

from api.gateway_ws import router as ws_router  # noqa: E402
from api.routes import all_routers  # noqa: E402
from core import bootstrap  # noqa: E402


@asynccontextmanager
async def lifespan(app: FastAPI):
    bootstrap.init_sync()
    mcp_result = await bootstrap.init_async()
    port = int(os.getenv("KAGE_API_PORT", "8000"))
    print(f"KAGE Gateway ready — http://0.0.0.0:{port}  (REST + WS /ws + /video_feed)")
    print(f"  MCP: {mcp_result.get('tool_count', 0)} tools from "
          f"{len(mcp_result.get('servers', []))} server(s)")
    try:
        yield
    finally:
        await bootstrap.shutdown()


app = FastAPI(title="KAGE Gateway", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in all_routers():
    app.include_router(router)
app.include_router(ws_router)


@app.get("/")
def root():
    return RedirectResponse(url=f"http://localhost:{os.getenv('KAGE_WEB_PORT', '3000')}/app")


@app.get("/video_feed")
def video_feed():
    from core.services.camera import camera

    if not camera.is_running():
        camera.start()
    return StreamingResponse(
        camera.mjpeg_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.getenv("KAGE_API_PORT", "8000")),
        reload=False,
    )
