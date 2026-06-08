from __future__ import annotations

import json
import random
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any


def _read_json(path: str, default: dict) -> dict:
    p = Path(path)
    if not p.exists():
        return default.copy()
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _write_json(path: str, data: dict) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def today_key() -> str:
    return date.today().isoformat()


def get_daily_count(counter_path: str) -> int:
    data = _read_json(counter_path, {})
    return int(data.get(today_key(), 0))


def increment_daily(counter_path: str) -> int:
    data = _read_json(counter_path, {})
    key = today_key()
    data[key] = int(data.get(key, 0)) + 1
    _write_json(counter_path, data)
    return data[key]


def remaining_today(cfg: dict[str, Any]) -> int:
    limit = cfg["application"]["daily_limit"]
    used = get_daily_count(cfg["paths"]["daily_counter"])
    return max(0, limit - used)


def is_within_active_hours(cfg: dict[str, Any]) -> bool:
    stealth = cfg.get("stealth", {})
    if not stealth.get("enforce_active_hours", False):
        return True
    h = datetime.now().hour
    start = int(stealth.get("active_hours_start", 9))
    end = int(stealth.get("active_hours_end", 23))
    if end >= 24:
        return h >= start
    return start <= h < end


def human_delay(cfg: dict[str, Any]) -> None:
    lo = cfg["stealth"]["min_delay_seconds"]
    hi = cfg["stealth"]["max_delay_seconds"]
    time.sleep(random.uniform(lo, hi))


def already_applied(applied_path: str, job_id: str) -> bool:
    data = _read_json(applied_path, {"jobs": []})
    return job_id in data.get("jobs", [])


def _messages_db(path: str) -> dict:
    return _read_json(path, {"replied": {}, "accepted_offers": []})


def already_replied_to_message(db_path: str, job_id: str, message_id: str) -> bool:
    data = _messages_db(db_path)
    entry = data.get("replied", {}).get(job_id, {})
    return entry.get("last_message_id") == message_id


def mark_message_replied(
    db_path: str, job_id: str, message_id: str, meta: dict[str, Any]
) -> None:
    data = _messages_db(db_path)
    data.setdefault("replied", {})
    data["replied"][job_id] = {
        "last_message_id": message_id,
        "at": datetime.now().isoformat(),
        **meta,
    }
    _write_json(db_path, data)


def offer_already_accepted(db_path: str, job_id: str) -> bool:
    data = _messages_db(db_path)
    return job_id in data.get("accepted_offers", [])


def mark_offer_accepted(db_path: str, job_id: str, meta: dict[str, Any]) -> None:
    data = _messages_db(db_path)
    offers = data.setdefault("accepted_offers", [])
    if job_id not in offers:
        offers.append(job_id)
    data.setdefault("accept_history", []).append(
        {"job_id": job_id, "at": datetime.now().isoformat(), **meta}
    )
    _write_json(db_path, data)


def mark_applied(applied_path: str, job_id: str, meta: dict[str, Any]) -> None:
    data = _read_json(applied_path, {"jobs": [], "history": []})
    if job_id not in data["jobs"]:
        data["jobs"].append(job_id)
    data.setdefault("history", []).append(
        {"job_id": job_id, "at": datetime.now().isoformat(), **meta}
    )
    _write_json(applied_path, data)
