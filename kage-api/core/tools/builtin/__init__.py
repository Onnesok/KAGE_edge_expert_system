"""Built-in tools — thin adapters over the existing repo `tools/` + services.

All heavy imports are lazy (inside handlers) so the API boots even when optional
deps (torch/YOLO/botasaurus/voice) are missing.
"""

from __future__ import annotations

from typing import Any

from core.schemas import ToolSpec
from core.tools.base import ToolContext, obj_schema
from core.tools.registry import registry


# --------------------------------------------------------------------------- #
# Handlers
# --------------------------------------------------------------------------- #
def _web_search(args: dict[str, Any], ctx: ToolContext) -> str:
    query = str(args.get("query") or "").strip()
    if not query:
        return "No query provided."
    try:
        from services.search_service import search_web_comprehensive

        return search_web_comprehensive(query, user_message=query)
    except Exception:
        try:
            from tools.search import web_search

            return web_search(query)
        except Exception as exc:
            return f"Search failed: {exc}"


def _fetch_page(args: dict[str, Any], ctx: ToolContext) -> str:
    url = str(args.get("url") or "").strip()
    if not url:
        return "No URL provided."
    try:
        from services.search_service import fetch_page_content

        res = fetch_page_content(url, max_chars=int(args.get("max_chars", 3000)))
        return res.get("text") if res.get("ok") else f"Fetch failed: {res.get('error')}"
    except Exception as exc:
        return f"Fetch failed: {exc}"


def _read_file(args: dict[str, Any], ctx: ToolContext) -> str:
    from tools.fs import read_text_file

    return read_text_file(str(args.get("path") or ""))


def _write_file(args: dict[str, Any], ctx: ToolContext) -> str:
    from tools.fs import write_text_file

    return write_text_file(str(args.get("path") or ""), str(args.get("content") or ""))


def _calculator(args: dict[str, Any], ctx: ToolContext) -> str:
    try:
        from utils.calculator import calculator

        return str(calculator(str(args.get("expression") or "")))
    except Exception as exc:
        return f"Calculator error: {exc}"


def _http_get(args: dict[str, Any], ctx: ToolContext) -> str:
    try:
        from tools.net import http_get

        return http_get(str(args.get("url") or ""))
    except Exception as exc:
        return f"HTTP GET failed: {exc}"


_SENSOR_UNITS = {
    "temperature": "C", "humidity": "%", "pm25": "ug/m3",
    "pm10": "ug/m3", "co2": "ppm", "tvoc": "ppb",
}


def _get_sensors(args: dict[str, Any], ctx: ToolContext) -> dict:
    from core.services.sensors import get_sensors

    data = get_sensors(use_mock=bool(args.get("mock", False)))
    connected = bool(data.get("connected"))

    numeric = {k: data[k] for k in _SENSOR_UNITS if isinstance(data.get(k), (int, float))}

    # Honest failure: if we did not actually connect / obtain any values, tell the
    # model to say so. Do NOT emit an empty "reading" it might fill with guesses.
    if not connected or not numeric:
        return {
            "content": (
                "Environmental sensor UNAVAILABLE: could not connect to ELSA/Mochi "
                "or no live values were returned. You did NOT get a reading. Tell the "
                "user you couldn't retrieve the sensor values right now. Do NOT state "
                "any temperature, humidity, or air-quality numbers."
            ),
            "attachments": [{"type": "sensor_snapshot", "data": {"connected": False}}],
        }

    lines = ["Sensor reading (live):"]
    for key, unit in _SENSOR_UNITS.items():
        if key in numeric:
            lines.append(f"- {key}: {numeric[key]} {unit}")
    if data.get("airQuality") is not None:
        lines.append(f"- airQuality: {data['airQuality']}")
    lines.append("Only report the values listed above. Do not invent missing ones.")

    snapshot = {"connected": True, **numeric}
    return {
        "content": "\n".join(lines),
        "attachments": [{"type": "sensor_snapshot", "data": snapshot}],
    }


def _take_and_analyze_photo(args: dict[str, Any], ctx: ToolContext) -> dict:
    from core.services.camera import camera

    filename = str(args.get("filename") or "photo.jpg")
    prompt = str(args.get("prompt") or "Describe what you see in this photo in detail.")
    shot = camera.take_photo(filename)
    if not shot.get("ok"):
        return {"content": f"Camera error: {shot.get('error')}"}
    rel = shot["path"]
    try:
        from tools.ollama import analyze_image_with_ollama

        analysis = analyze_image_with_ollama(rel, prompt)
    except Exception as exc:
        analysis = f"(photo saved to {rel}; analysis unavailable: {exc})"
    return {"content": f"{analysis}\n\nSaved to {rel}", "result": analysis}


def _camera_control(args: dict[str, Any], ctx: ToolContext) -> str:
    from core.services.camera import camera

    action = str(args.get("action") or "").lower()
    if action == "start":
        res = camera.start()
    elif action == "stop":
        res = camera.stop()
    else:
        return "action must be 'start' or 'stop'"
    return "Camera " + ("started" if action == "start" else "stopped") + (
        "" if res.get("ok") else f" (error: {res.get('error')})"
    )


def _get_datetime(args: dict[str, Any], ctx: ToolContext) -> str:
    from datetime import datetime

    now = datetime.now().astimezone()
    return now.strftime("%A, %B %d, %Y %I:%M %p %Z").strip()


def _list_directory(args: dict[str, Any], ctx: ToolContext) -> str:
    from core.services.files import list_folder

    folder = str(args.get("folder") or "camera")
    try:
        items = list_folder(folder)
    except Exception as exc:
        return f"Could not list '{folder}': {exc}"
    if not items:
        return f"'{folder}' is empty or unavailable."
    lines = [f"{folder}/ ({len(items)} item(s)):"]
    for it in items[:50]:
        name = it.get("name") or it.get("path") or "?"
        size = it.get("size")
        lines.append(f"- {name}" + (f" ({size} bytes)" if size else ""))
    return "\n".join(lines)


def _web_links(args: dict[str, Any], ctx: ToolContext) -> str:
    query = str(args.get("query") or "").strip()
    if not query:
        return "No query provided."
    try:
        from services.search_service import search_list_links

        return search_list_links(query, max_links=int(args.get("max_links", 15)))
    except Exception as exc:
        return f"Link search failed: {exc}"


def _remember(args: dict[str, Any], ctx: ToolContext) -> str:
    note = str(args.get("note") or "").strip()
    if not note:
        return "Nothing to remember (empty note)."
    from core.memory import store as memory

    scope = str(args.get("scope") or "longterm").strip().lower()
    if scope in ("session", "short", "shortterm", "short-term"):
        sid = ctx.session_id or "default"
        existing = memory.notes_markdown(sid)
        updated = (existing + ("\n" if existing else "") + f"- {note}").strip()
        memory.set_notes_markdown(sid, updated)
        return f"Noted (session): {note}"
    memory.append_longterm_note(note)
    return f"Noted (long-term): {note}"


def _recall(args: dict[str, Any], ctx: ToolContext) -> str:
    from core.memory import store as memory

    scope = str(args.get("scope") or "all").strip().lower()
    query = str(args.get("query") or args.get("q") or "").strip().lower()
    sid = ctx.session_id or "default"
    session_notes = memory.notes_markdown(sid).strip()
    longterm = memory.longterm_notes().strip()
    facts = memory.longterm_facts()

    def _filter(text: str) -> str:
        if not query or not text:
            return text
        lines = [ln for ln in text.splitlines() if query in ln.lower()]
        return "\n".join(lines) if lines else ""

    if scope in ("session", "short", "shortterm", "short-term"):
        out = _filter(session_notes) if query else session_notes
        return out or ("No matching session notes." if query else "No session notes yet.")
    if scope in ("long", "longterm", "long-term", "global"):
        out = _filter(longterm) if query else longterm
        if not out and facts:
            import json as _json

            blob = _json.dumps(facts, ensure_ascii=False)
            if not query or query in blob.lower():
                out = f"```json\n{_json.dumps(facts, indent=2, ensure_ascii=False)}\n```"
        return out or ("No matching long-term notes." if query else "No long-term notes yet.")

    parts = []
    lt = _filter(longterm) if query else longterm
    sn = _filter(session_notes) if query else session_notes
    if lt:
        parts.append(f"## Long-term memory\n{lt}")
    if facts and (not query or query in str(facts).lower()):
        import json as _json

        parts.append(
            "## Long-term facts\n```json\n"
            + _json.dumps(facts, indent=2, ensure_ascii=False)
            + "\n```"
        )
    if sn:
        parts.append(f"## Session notes\n{sn}")
    if parts:
        return "\n\n".join(parts)
    if query:
        return f"Nothing in local memory matched “{query}”. You can ask the user and then call remember."
    return "No notes saved yet. Ask the user and call remember to store facts."

def _speak(args: dict[str, Any], ctx: ToolContext) -> str:
    from core.services.voice import speak

    text = str(args.get("text") or "").strip()
    if not text:
        return "Nothing to say."
    res = speak(text)
    if res.get("ok"):
        return "Spoken aloud."
    if res.get("aborted"):
        return "Speech cancelled."
    return f"Could not speak: {res.get('error')}"


def _start_anomaly(args: dict[str, Any], ctx: ToolContext) -> str:
    from core.services import anomaly as anomaly_svc

    source = args.get("source", 0)
    try:
        source = int(source) if str(source).isdigit() else source
    except Exception:
        source = 0
    scale = float(args.get("threshold_scale") or 1.0)
    res = anomaly_svc.start(source=source, threshold_scale=scale)
    msg = res.get("message") or str(res)
    if not res.get("ok", True):
        return f"ERROR: {msg}"
    return msg


def _stop_anomaly(args: dict[str, Any], ctx: ToolContext) -> str:
    from core.services import anomaly as anomaly_svc

    res = anomaly_svc.stop()
    msg = res.get("message") or str(res)
    if not res.get("ok", True):
        return f"ERROR: {msg}"
    return msg


def _batch_anomaly(args: dict[str, Any], ctx: ToolContext) -> str:
    from core.services import anomaly as anomaly_svc

    scale = float(args.get("threshold_scale") or 1.0)
    res = anomaly_svc.batch(threshold_scale=scale)
    return res.get("message") or str(res)


def _analyze_image(args: dict[str, Any], ctx: ToolContext) -> str:
    path = str(args.get("path") or "").strip()
    if not path:
        return "No image path provided."
    prompt = str(args.get("prompt") or "Describe this image in detail.")
    try:
        from tools.ollama import analyze_image_with_ollama

        return analyze_image_with_ollama(path, prompt)
    except Exception as exc:
        return f"Image analysis failed: {exc}"


# --------------------------------------------------------------------------- #
# Flask browser-control server (http://127.0.0.1:5000) — not protocol MCP
# --------------------------------------------------------------------------- #
def _browser_down_msg() -> str:
    return (
        "No browser MCP is connected. Open Models → MCP → Store and Install Playwright "
        "(local @playwright/mcp), then retry."
    )


def _playwright_navigate(args: dict[str, Any], ctx: ToolContext) -> str:
    from tools.browser import playwright_navigate

    return playwright_navigate(str(args.get("url") or ""))


def _playwright_snapshot(args: dict[str, Any], ctx: ToolContext) -> str:
    from tools.browser import playwright_snapshot

    return playwright_snapshot()


def _playwright_click(args: dict[str, Any], ctx: ToolContext) -> str:
    from tools.browser import playwright_click

    return playwright_click(str(args.get("selector") or args.get("element_description") or ""))


def _playwright_type(args: dict[str, Any], ctx: ToolContext) -> str:
    from tools.browser import playwright_type

    return playwright_type(
        str(args.get("text") or ""),
        str(args.get("selector") or args.get("element_description") or "input"),
    )


def _playwright_press_key(args: dict[str, Any], ctx: ToolContext) -> str:
    from tools.browser import playwright_press_key

    return playwright_press_key(str(args.get("key") or "Enter"))


def _playwright_close(args: dict[str, Any], ctx: ToolContext) -> str:
    from tools.browser import playwright_close

    return playwright_close()


def _playwright_screenshot(args: dict[str, Any], ctx: ToolContext) -> str:
    from tools.browser import playwright_screenshot

    return playwright_screenshot()


def _browser_search_flask_only(args: dict[str, Any], ctx: ToolContext) -> str:
    """Legacy Flask :5000 browser only (no protocol MCP)."""
    query = str(args.get("query") or "").strip()
    if not query:
        return "No query provided."
    try:
        from tools.browser import (
            _mcp_unavailable,
            playwright_navigate,
            playwright_snapshot,
        )
        from urllib.parse import quote_plus

        if _mcp_unavailable():
            return _browser_down_msg()

        from core.services.browser_mcp import _target_url, re_is_url

        if re_is_url(query):
            url = _target_url(query)
        else:
            url = f"https://www.google.com/search?q={quote_plus(query)}"

        parts = [playwright_navigate(url), playwright_snapshot()]
        snap_all = "\n\n".join(parts)
        blocked = any(
            s in snap_all.lower()
            for s in (
                "unusual traffic",
                "not a robot",
                "captcha",
                "if this persists",
                "support email",
            )
        )
        if blocked and len(snap_all) < 400:
            try:
                from services.search_service import search_web_comprehensive

                web = search_web_comprehensive(query, user_message=query)
                return (
                    f"Browser opened for '{query}' but the page blocked automation. "
                    f"web_search fallback:\n\n{web}"
                )
            except Exception as fallback_exc:
                return (
                    f"Browser search for '{query}' hit a bot-check page, "
                    f"and web_search fallback also failed: {fallback_exc}\n\n{snap_all}"
                )
        return f"Browser search for '{query}'.\n\n{snap_all}"
    except Exception as exc:
        return f"Browser search failed: {exc}"


async def _browser_search(args: dict[str, Any], ctx: ToolContext) -> str:
    """Prefer connected Playwright MCP; fall back to Flask :5000."""
    query = str(args.get("query") or "").strip()
    if not query:
        return "No query provided."
    from core.services.browser_mcp import browser_search_smart

    _tool, content = await browser_search_smart(query, ctx)
    return content


def _open_browser(args: dict[str, Any], ctx: ToolContext) -> str:
    from tools.browser import open_browser

    return open_browser(str(args.get("url") or ""))


# --------------------------------------------------------------------------- #
# Registration
# --------------------------------------------------------------------------- #
_SPECS = [
    ToolSpec(
        name="web_search",
        label="Web Search",
        description=(
            "Search the public web for current information. "
            "Do NOT use for personal 'who is X' / 'do you know X' — call recall first; "
            "only web_search if the user wants an internet look-up."
        ),
        category="research",
        parameters=obj_schema(query={"type": "string", "description": "Search query", "_required": True}),
        handler=_web_search,
    ),
    ToolSpec(
        name="fetch_page",
        label="Fetch Page",
        description="Fetch and extract readable text from a web page URL.",
        category="research",
        parameters=obj_schema(
            url={"type": "string", "description": "Page URL", "_required": True},
            max_chars={"type": "integer", "description": "Max characters", "default": 3000},
        ),
        handler=_fetch_page,
    ),
    ToolSpec(
        name="read_file",
        label="Read File",
        description="Read a text file from within the project.",
        category="files",
        parameters=obj_schema(path={"type": "string", "description": "Relative path", "_required": True}),
        handler=_read_file,
    ),
    ToolSpec(
        name="write_file",
        label="Write File",
        description="Write text to a file within the project (creates directories).",
        category="files",
        dangerous=True,
        parameters=obj_schema(
            path={"type": "string", "description": "Relative path", "_required": True},
            content={"type": "string", "description": "File content", "_required": True},
        ),
        handler=_write_file,
    ),
    ToolSpec(
        name="calculator",
        label="Calculator",
        description="Evaluate a mathematical expression.",
        category="utility",
        parameters=obj_schema(expression={"type": "string", "description": "Math expression", "_required": True}),
        handler=_calculator,
    ),
    ToolSpec(
        name="http_get",
        label="HTTP GET",
        description="Fetch a URL via HTTP GET.",
        category="research",
        parameters=obj_schema(url={"type": "string", "description": "URL", "_required": True}),
        handler=_http_get,
    ),
    ToolSpec(
        name="get_sensors",
        label="Read Sensors",
        description="Read the latest environmental sensors (temperature, humidity, air quality) from ELSA/Mochi hardware.",
        category="environment",
        parameters=obj_schema(mock={"type": "boolean", "description": "Force mock data", "default": False}),
        handler=_get_sensors,
    ),
    ToolSpec(
        name="take_and_analyze_photo",
        label="Take & Analyze Photo",
        description="Capture a photo from the camera and analyze it with a vision model.",
        category="vision",
        parameters=obj_schema(
            prompt={"type": "string", "description": "What to look for", "default": "Describe what you see."},
            filename={"type": "string", "description": "Output filename", "default": "photo.jpg"},
        ),
        handler=_take_and_analyze_photo,
    ),
    ToolSpec(
        name="camera_control",
        label="Camera Control",
        description="Start or stop the live camera stream.",
        category="vision",
        dangerous=True,
        parameters=obj_schema(action={"type": "string", "description": "'start' or 'stop'", "_required": True}),
        handler=_camera_control,
    ),
    ToolSpec(
        name="get_datetime",
        label="Date & Time",
        description="Get the current local date and time.",
        category="utility",
        parameters=obj_schema(),
        handler=_get_datetime,
    ),
    ToolSpec(
        name="list_directory",
        label="List Files",
        description="List files in a project folder (e.g. 'camera' for captured photos).",
        category="files",
        parameters=obj_schema(
            folder={"type": "string", "description": "Folder name", "default": "camera"}
        ),
        handler=_list_directory,
    ),
    ToolSpec(
        name="web_links",
        label="Find Links",
        description="Search the web and return a list of relevant links (URLs + titles) without summarizing.",
        category="research",
        parameters=obj_schema(
            query={"type": "string", "description": "Search query", "_required": True},
            max_links={"type": "integer", "description": "Max links", "default": 15},
        ),
        handler=_web_links,
    ),
    ToolSpec(
        name="remember",
        label="Remember",
        description=(
            "Save a durable personal fact to LONG-TERM memory (cross-session). "
            "Call whenever the user tells you who someone is, their name, preferences, "
            "location, or anything to keep. Use scope=session only for this-chat notes."
        ),
        category="utility",
        parameters=obj_schema(
            note={"type": "string", "description": "The fact to remember", "_required": True},
            scope={
                "type": "string",
                "description": "longterm (default, cross-session) or session (this chat only)",
            },
        ),
        handler=_remember,
    ),
    ToolSpec(
        name="recall",
        label="Recall Notes",
        description=(
            "Search local memory (long-term + session) for people, facts, and preferences. "
            "Call this BEFORE web_search for 'who is' / 'do you know' questions."
        ),
        category="utility",
        parameters=obj_schema(
            query={
                "type": "string",
                "description": "Optional name or keyword to filter (e.g. Aditya)",
            },
            scope={
                "type": "string",
                "description": "all (default), longterm, or session",
            },
        ),
        handler=_recall,
    ),
    ToolSpec(
        name="speak",
        label="Speak Aloud",
        description="Speak the given text aloud through the device speaker (text-to-speech).",
        category="voice",
        parameters=obj_schema(
            text={"type": "string", "description": "Text to speak", "_required": True}
        ),
        handler=_speak,
    ),
    ToolSpec(
        name="start_anomaly_detection",
        label="Start Anomaly Detection",
        description=(
            "Start the thesis BiLSTM (temporal) elderly anomaly detector on a "
            "camera or video. Opens a realtime OpenCV window on the host PC using "
            "training/experiments/checkpoints_temporal/best_model.pth."
        ),
        category="vision",
        parameters=obj_schema(
            source={
                "type": "string",
                "description": "Camera index (0) or video file path",
                "default": "0",
            },
            threshold_scale={
                "type": "number",
                "description": "Multiplier on the BiLSTM decision threshold (higher = fewer alarms)",
                "default": 1.0,
            },
        ),
        handler=_start_anomaly,
    ),
    ToolSpec(
        name="stop_anomaly_detection",
        label="Stop Anomaly Detection",
        description="Stop the running realtime anomaly detection window.",
        category="vision",
        parameters=obj_schema(),
        handler=_stop_anomaly,
    ),
    ToolSpec(
        name="batch_detect_videos",
        label="Batch Anomaly Eval",
        description=(
            "Run anomaly detection over training dataset videos and report accuracy "
            "(blocking; for evaluation, not everyday chat)."
        ),
        category="vision",
        parameters=obj_schema(
            threshold_scale={
                "type": "number",
                "description": "Sensitivity multiplier",
                "default": 1.0,
            },
        ),
        handler=_batch_anomaly,
    ),
    ToolSpec(
        name="analyze_image",
        label="Analyze Image",
        description="Analyze an existing image file (by path) with a vision model.",
        category="vision",
        parameters=obj_schema(
            path={"type": "string", "description": "Image path", "_required": True},
            prompt={"type": "string", "description": "What to look for", "default": "Describe this image."},
        ),
        handler=_analyze_image,
    ),
    # Flask Playwright browser control (http://127.0.0.1:5000) — not protocol MCP
    ToolSpec(
        name="browser_search",
        label="Browser Search",
        description=(
            "Open a URL or run a web search in the connected Playwright MCP browser. "
            "For people/initials (e.g. faculty nicknames), it also tries to open the "
            "best official profile page. Always report names exactly as shown on that "
            "page — never guess a full name from initials or SERP titles alone."
        ),
        category="browser",
        parameters=obj_schema(query={"type": "string", "description": "Search query", "_required": True}),
        handler=_browser_search,
    ),
    ToolSpec(
        name="playwright_navigate",
        label="Browser Navigate",
        description=(
            "Legacy Flask browser navigate (:5000). Prefer mcp__playwright__browser_navigate "
            "when Playwright MCP is connected."
        ),
        category="browser",
        parameters=obj_schema(url={"type": "string", "description": "URL to open", "_required": True}),
        handler=_playwright_navigate,
    ),
    ToolSpec(
        name="playwright_snapshot",
        label="Browser Snapshot",
        description=(
            "Legacy Flask browser snapshot. Prefer mcp__playwright__browser_snapshot when available."
        ),
        category="browser",
        parameters=obj_schema(),
        handler=_playwright_snapshot,
    ),
    ToolSpec(
        name="playwright_click",
        label="Browser Click",
        description="Legacy Flask browser click. Prefer mcp__playwright__browser_click when available.",
        category="browser",
        parameters=obj_schema(
            selector={"type": "string", "description": "CSS selector or element description", "_required": True}
        ),
        handler=_playwright_click,
    ),
    ToolSpec(
        name="playwright_type",
        label="Browser Type",
        description="Legacy Flask browser type. Prefer mcp__playwright__browser_type when available.",
        category="browser",
        parameters=obj_schema(
            text={"type": "string", "description": "Text to type", "_required": True},
            selector={"type": "string", "description": "CSS selector", "default": "input"},
        ),
        handler=_playwright_type,
    ),
    ToolSpec(
        name="playwright_press_key",
        label="Browser Press Key",
        description="Legacy Flask browser key press. Prefer mcp__playwright__browser_press_key when available.",
        category="browser",
        parameters=obj_schema(key={"type": "string", "description": "Key name e.g. Enter", "_required": True}),
        handler=_playwright_press_key,
    ),
    ToolSpec(
        name="playwright_screenshot",
        label="Browser Screenshot",
        description="Take a screenshot of the current Flask Playwright browser page.",
        category="browser",
        parameters=obj_schema(),
        handler=_playwright_screenshot,
    ),
    ToolSpec(
        name="playwright_close",
        label="Browser Close",
        description="Close the Flask Playwright browser session.",
        category="browser",
        parameters=obj_schema(),
        handler=_playwright_close,
    ),
    ToolSpec(
        name="open_browser",
        label="Open System Browser",
        description="Open a URL in the system default browser (not Playwright).",
        category="browser",
        parameters=obj_schema(url={"type": "string", "description": "URL", "_required": True}),
        handler=_open_browser,
    ),
]


def register_all() -> None:
    for spec in _SPECS:
        registry.register_builtin(spec)
