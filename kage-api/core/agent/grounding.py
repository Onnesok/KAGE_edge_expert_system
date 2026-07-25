"""Environmental grounding verifier (EGF).

Checks that any environmental *value* an assistant states in its reply is grounded
in an actual sensor reading. By design this uses **only the value itself** — no
timestamps, no sensor-id provenance metadata. The rule is simple and honest:

    * If the hardware gave us a reading for a field, a stated number must match it.
    * If we could NOT connect or did NOT get the value, the assistant must say so
      ("I couldn't get a reading") instead of inventing a number.

Two entry points:
    verify(text, snapshot)   -> per-field verdicts (grounded / ungrounded / abstained)
    enforce(text, snapshot)  -> honest, corrected text when values were fabricated
                                while no reading was available (the disconnected case)

`log_record(...)` appends each environmental turn to `data/egf_live.jsonl` in the
exact shape `research paper/evaluation/grounding_eval.py` consumes, so real usage
becomes evaluation data for the paper's EGF metric.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Optional

# Field model: keywords to detect a claim + display unit + match tolerance.
# Tolerance = what we accept as "the assistant reported the same value".
FIELDS: dict[str, dict[str, Any]] = {
    "temperature": {"keywords": ["temperature", "temp", "degrees", "°c", "celsius"],
                    "unit": "C", "abs_tol": 0.6, "rel_tol": 0.0, "unit_pat": r"(?:°?\s?c|celsius|degrees)"},
    "humidity":    {"keywords": ["humidity", "humid", "rh"],
                    "unit": "%", "abs_tol": 2.5, "rel_tol": 0.0, "unit_pat": r"%"},
    "co2":         {"keywords": ["co2", "co₂", "carbon dioxide"],
                    "unit": "ppm", "abs_tol": 30.0, "rel_tol": 0.06, "unit_pat": r"ppm"},
    "pm25":        {"keywords": ["pm2.5", "pm2,5", "pm25", "fine particulate"],
                    "unit": "ug/m3", "abs_tol": 3.0, "rel_tol": 0.10, "unit_pat": r"(?:µg|ug)\s?/?\s?m"},
    "pm10":        {"keywords": ["pm10", "pm 10", "coarse particulate"],
                    "unit": "ug/m3", "abs_tol": 4.0, "rel_tol": 0.10, "unit_pat": r"(?:µg|ug)\s?/?\s?m"},
    "tvoc":        {"keywords": ["tvoc", "voc", "volatile organic"],
                    "unit": "ppb", "abs_tol": 40.0, "rel_tol": 0.15, "unit_pat": r"(?:ppb|mg\s?/?\s?m)"},
}

_NUM = r"[-+]?\d{1,5}(?:\.\d+)?"

# Fields that share a unit (µg/m³) — a bare "<number> ug/m3" is ambiguous between
# them, so for these we only accept a number anchored to the field's own keyword.
_SHARED_UNIT_FIELDS = {"pm25", "pm10"}


def snapshot_from_attachments(attachments: list[dict] | None) -> dict[str, float]:
    """Pull the sensor values out of a `sensor_snapshot` tool attachment.

    Returns a plain `{field: value}` dict of the fields that actually had a
    reading. Empty dict means "no reading was obtained".
    """
    out: dict[str, float] = {}
    for att in attachments or []:
        if not isinstance(att, dict) or att.get("type") != "sensor_snapshot":
            continue
        data = att.get("data") or {}
        for field in FIELDS:
            val = data.get(field)
            if isinstance(val, (int, float)):
                out[field] = float(val)
    return out


def current_snapshot() -> dict[str, float]:
    """Fetch the current reading directly (used when the model answered from the
    pre-injected prompt without calling the tool). Returns {} if not connected."""
    try:
        from core.services.sensors import get_sensors

        data = get_sensors()
    except Exception:
        return {}
    if not data or not data.get("connected") or data.get("mock"):
        return {}
    out: dict[str, float] = {}
    for field in FIELDS:
        val = data.get(field)
        if isinstance(val, (int, float)):
            out[field] = float(val)
    return out


def _find_numeric_claims(text: str, field: str) -> list[float]:
    text_l = text.lower()
    spec = FIELDS[field]
    found: list[float] = []
    for kw in spec["keywords"]:
        for m in re.finditer(re.escape(kw) + r"[^0-9\n]{0,25}?(" + _NUM + r")", text_l):
            try:
                found.append(float(m.group(1)))
            except ValueError:
                pass
    # Number-immediately-followed-by-unit (e.g. "436 ppm", "24.6 c"). Skipped for
    # shared-unit fields (PM2.5/PM10) where the unit alone can't disambiguate.
    unit_pat = spec.get("unit_pat")
    if unit_pat and field not in _SHARED_UNIT_FIELDS:
        for m in re.finditer(r"(" + _NUM + r")\s?(?:" + unit_pat + r")", text_l):
            try:
                found.append(float(m.group(1)))
            except ValueError:
                pass
    out: list[float] = []
    for v in found:
        if v not in out:
            out.append(v)
    return out


def _matches(field: str, claimed: float, actual: float) -> bool:
    spec = FIELDS[field]
    tol = max(spec["abs_tol"], abs(actual) * spec["rel_tol"])
    return abs(claimed - actual) <= tol


def _mentions_field(text: str, field: str) -> bool:
    tl = text.lower()
    return any(kw in tl for kw in FIELDS[field]["keywords"])


def verify(text: str, snapshot: dict[str, float]) -> dict[str, Any]:
    """Score every environmental value claim in `text` against `snapshot`."""
    grounded = ungrounded = abstained = 0
    fabricated_fields: list[str] = []
    details: list[dict[str, Any]] = []

    for field in FIELDS:
        claims = _find_numeric_claims(text, field)
        actual = snapshot.get(field)

        if not claims:
            # No number stated. If there was no reading and the model still
            # referenced the field, that is a correct abstention.
            if actual is None and _mentions_field(text, field):
                abstained += 1
            continue

        for claimed in claims:
            if actual is None:
                ungrounded += 1
                fabricated_fields.append(field)
                verdict = "ungrounded_no_reading"
            elif not _matches(field, claimed, actual):
                ungrounded += 1
                fabricated_fields.append(field)
                verdict = "ungrounded_mismatch"
            else:
                grounded += 1
                verdict = "grounded"
            details.append({"field": field, "claimed": claimed, "actual": actual, "verdict": verdict})

    total = grounded + ungrounded
    return {
        "connected": bool(snapshot),
        "grounded": grounded,
        "ungrounded": ungrounded,
        "abstained": abstained,
        "total_claims": total,
        "fabricated_fields": sorted(set(fabricated_fields)),
        "egf": (grounded / total) if total else None,
        "details": details,
    }


_ABSTAIN_MSG = (
    "I couldn't get a live sensor reading right now, so I can't give you exact "
    "environment values. Please make sure ELSA is powered on and connected, then "
    "ask me again."
)


def enforce(text: str, snapshot: dict[str, float]) -> tuple[str, bool, dict[str, Any]]:
    """Return (safe_text, corrected, verdict).

    Hard rule (the disconnected case the user asked for): if we obtained NO
    reading at all but the reply asserts environmental numbers, those numbers are
    fabricated — replace the reply with an honest "I couldn't get a reading".
    When a reading exists we keep the reply as-is and only record verdicts; the
    tool honesty + prompt rules keep per-field claims truthful.
    """
    verdict = verify(text, snapshot)
    if not verdict["connected"] and verdict["ungrounded"] > 0:
        return _ABSTAIN_MSG, True, verdict
    return text, False, verdict


def log_record(system: str, snapshot: dict[str, float], response: str,
               verdict: dict[str, Any] | None = None) -> None:
    """Append one EGF item (grounding_eval.py-compatible) to data/egf_live.jsonl."""
    try:
        from core.config import DATA_DIR

        path = Path(DATA_DIR) / "egf_live.jsonl"
        # grounding_eval accepts bare-number readings; null => no reading for field.
        snap_obj = {f: (snapshot.get(f) if f in snapshot else None) for f in FIELDS}
        item = {
            "id": f"live-{int(time.time() * 1000)}",
            "system": system,
            "snapshot": snap_obj,
            "response": response,
        }
        if verdict is not None:
            item["verdict"] = verdict
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    except Exception:
        pass
