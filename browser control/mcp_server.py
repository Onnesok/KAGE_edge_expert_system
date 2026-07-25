"""Flask browser-control server (Playwright) on http://127.0.0.1:5000.

Not protocol MCP — a REST API that KAGE's playwright_* / browser_search tools call.
Playwright's sync API is greenlet-bound to one thread, so all browser ops are
serialized onto a dedicated worker thread.
"""

from __future__ import annotations

import os
import queue
import threading
import traceback
from typing import Any, Callable

from flask import Flask, jsonify, request, Response
from playwright.sync_api import sync_playwright

app = Flask(__name__)

# Job queue: (callable, result_queue)
_jobs: queue.Queue = queue.Queue()
_worker_started = False
_worker_lock = threading.Lock()

# Browser state — only touched on the worker thread
_pw = None
_browser = None
_page = None


def _ensure_worker() -> None:
    global _worker_started
    with _worker_lock:
        if _worker_started:
            return

        def _loop() -> None:
            while True:
                fn, out_q = _jobs.get()
                try:
                    out_q.put(("ok", fn()))
                except Exception as exc:
                    out_q.put(("err", f"{exc}\n{traceback.format_exc()}"))

        t = threading.Thread(target=_loop, name="playwright-worker", daemon=True)
        t.start()
        _worker_started = True


def _run(fn: Callable[[], Any], timeout: float = 90.0) -> Any:
    """Run fn on the Playwright worker thread and return its result."""
    _ensure_worker()
    out_q: queue.Queue = queue.Queue(maxsize=1)
    _jobs.put((fn, out_q))
    try:
        status, payload = out_q.get(timeout=timeout)
    except queue.Empty:
        raise TimeoutError("Browser operation timed out")
    if status == "err":
        raise RuntimeError(payload)
    return payload


def _start_browser() -> None:
    global _pw, _browser, _page
    if _pw is None:
        _pw = sync_playwright().start()
    headless = os.environ.get("BROWSER_HEADLESS", "0").strip().lower() in (
        "1",
        "true",
        "yes",
    )
    user_data_dir = os.path.join(os.path.dirname(__file__), "..", "data", "browser_user_data")
    os.makedirs(user_data_dir, exist_ok=True)
    args = [
        "--disable-blink-features=AutomationControlled",
        "--disable-infobars",
        "--disable-dev-shm-usage",
        "--no-sandbox",
        "--disable-gpu",
    ]
    ua = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    try:
        _browser = _pw.chromium.launch_persistent_context(
            user_data_dir,
            headless=headless,
            args=args,
            user_agent=ua,
            viewport={"width": 1280, "height": 800},
            ignore_https_errors=True,
        )
        _page = _browser.pages[0] if _browser.pages else _browser.new_page()
    except Exception as first_err:
        print(f"Persistent context failed ({first_err}); ephemeral launch…")
        br = _pw.chromium.launch(headless=headless, args=args)
        _browser = br
        _page = br.new_page(
            user_agent=ua,
            viewport={"width": 1280, "height": 800},
            ignore_https_errors=True,
        )


def _require_page():
    if _page is None:
        raise RuntimeError("No page open — call /open_url first")
    return _page


@app.route("/open_url", methods=["POST"])
def open_url():
    data = request.json or {}
    url = data.get("url")
    if not url:
        return jsonify({"error": "Missing url"}), 400

    def job():
        global _page
        if _browser is None:
            _start_browser()
        page = _require_page()
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        return {"status": "ok", "url": url}

    try:
        return jsonify(_run(job, timeout=90))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/click", methods=["POST"])
def click():
    data = request.json or {}
    selector = data.get("selector")
    if not selector:
        return jsonify({"error": "Missing selector"}), 400

    def job():
        page = _require_page()
        page.wait_for_selector(selector, timeout=15000)
        page.click(selector)
        return {"status": "clicked", "selector": selector}

    try:
        return jsonify(_run(job))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/type", methods=["POST"])
def type_text():
    data = request.json or {}
    selector = data.get("selector")
    text = data.get("text")
    if not selector or text is None:
        return jsonify({"error": "Missing selector or text"}), 400

    def job():
        page = _require_page()
        page.wait_for_selector(selector, timeout=15000)
        page.fill(selector, text)
        return {"status": "typed", "selector": selector, "text": text}

    try:
        return jsonify(_run(job))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/close", methods=["POST"])
def close():
    def job():
        global _pw, _browser, _page
        if _page is not None:
            try:
                _page.close()
            except Exception:
                pass
            _page = None
        if _browser is not None:
            try:
                _browser.close()
            except Exception:
                pass
            _browser = None
        if _pw is not None:
            try:
                _pw.stop()
            except Exception:
                pass
            _pw = None
        return {"status": "closed"}

    try:
        return jsonify(_run(job))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/content", methods=["GET"])
def content():
    def job():
        page = _require_page()
        # Prefer readable text for agent snapshots; fall back to HTML.
        try:
            text = page.inner_text("body")
            if text and text.strip():
                return text
        except Exception:
            pass
        return page.content()

    try:
        body = _run(job)
        return Response(body, status=200, mimetype="text/plain; charset=utf-8")
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/screenshot", methods=["GET"])
def screenshot():
    def job():
        page = _require_page()
        path = os.path.join(os.path.dirname(__file__), "debug_screenshot.png")
        page.screenshot(path=path)
        with open(path, "rb") as f:
            return f.read()

    try:
        data = _run(job)
        return Response(data, status=200, mimetype="image/png")
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/health", methods=["GET"])
def health():
    """Always 200 when Flask is up — clients only need reachability."""

    def job():
        url = None
        try:
            url = _page.url if _page else None
        except Exception:
            url = None
        return {
            "status": "ok",
            "browser": bool(_browser),
            "page": bool(_page),
            "url": url,
        }

    try:
        # Health must not block forever if worker is busy navigating.
        return jsonify(_run(job, timeout=5)), 200
    except Exception:
        return jsonify(
            {"status": "ok", "browser": False, "page": False, "url": None, "busy": True}
        ), 200


@app.route("/press_key", methods=["POST"])
def press_key():
    data = request.json or {}
    key = data.get("key")
    if not key:
        return jsonify({"error": "Missing key"}), 400

    def job():
        page = _require_page()
        page.keyboard.press(key)
        return {"status": "pressed", "key": key}

    try:
        return jsonify(_run(job))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/goto_url", methods=["POST"])
def goto_url():
    data = request.json or {}
    url = data.get("url")
    if not url:
        return jsonify({"error": "Missing url"}), 400

    def job():
        page = _require_page()
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        return {"status": "ok", "url": url}

    try:
        return jsonify(_run(job))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    print("Browser control Flask listening on http://127.0.0.1:5000")
    print("(Chromium starts on first /open_url; set BROWSER_HEADLESS=1 for headless)")
    app.run(host="0.0.0.0", port=5000, threaded=True)
