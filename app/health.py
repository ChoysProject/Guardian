"""등록한 주소로 HTTP 생존 확인. 상태가 바뀔 때만 알림을 보낸다."""
from __future__ import annotations

import json
import logging
from datetime import datetime

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Monitor, MonitorEvent
from app.notify import send as notify_send

logger = logging.getLogger(__name__)

UNKNOWN = "unknown"
UP = "up"
DOWN = "down"


def parse_expect(raw: str) -> dict:
    """기대 JSON. 객체가 아니면 확인을 건너뛴다(상태코드만 본다)."""
    try:
        value = json.loads(raw or "{}")
    except (TypeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def probe(url: str, expect: dict, timeout: float) -> tuple[bool, int, str]:
    """(정상인가, 상태코드, 사유). 운영 서버에 부담 없게 짧은 타임아웃으로 한 번만 찍는다."""
    try:
        response = httpx.get(url, timeout=timeout, follow_redirects=True)
    except Exception as exc:
        return False, 0, f"{type(exc).__name__}: {exc}"
    if response.status_code != 200:
        return False, response.status_code, f"HTTP {response.status_code}"
    if not expect:
        return True, response.status_code, ""
    try:
        payload = response.json()
    except Exception:
        return False, response.status_code, "응답이 JSON 이 아닙니다"
    if not isinstance(payload, dict):
        return False, response.status_code, "응답 JSON 이 객체가 아닙니다"
    for key, want in expect.items():
        got = payload.get(key)
        if got != want:
            return False, response.status_code, f"{key}={got!r} (기대 {want!r})"
    return True, response.status_code, ""


def check_one(db: Session, monitor: Monitor, now: datetime | None = None) -> str:
    moment = now or datetime.utcnow()
    threshold = max(settings.health.fail_threshold, 1)
    ok, code, reason = probe(monitor.url, parse_expect(monitor.expect_json), settings.health.timeout_seconds)
    before = monitor.status
    monitor.last_checked_at = moment
    monitor.last_status_code = code
    monitor.last_error = "" if ok else reason
    if ok:
        monitor.fail_streak = 0
        if before != UP:
            monitor.status = UP
            monitor.last_changed_at = moment
            # 최초 등록(unknown)에서 정상은 사건이 아니므로 알리지 않는다.
            if before == DOWN:
                _record(db, monitor, UP, "복구됨", moment)
    else:
        monitor.fail_streak = (monitor.fail_streak or 0) + 1
        if monitor.fail_streak >= threshold and before != DOWN:
            monitor.status = DOWN
            monitor.last_changed_at = moment
            _record(db, monitor, DOWN, reason, moment)
    db.commit()
    return monitor.status


def _record(db: Session, monitor: Monitor, status: str, detail: str, moment: datetime) -> None:
    db.add(
        MonitorEvent(
            monitor_id=monitor.id,
            status=status,
            occurred_at=moment,
            detail=detail[:500],
        )
    )
    label = "복구" if status == UP else "장애"
    title = f"[{settings.app.name}] {monitor.name} {label}"
    body = f"{monitor.url}\n{detail}".strip()
    sent = notify_send(title, body)
    monitor.last_notified = ", ".join(sent) if sent else "켜진 채널 없음"


def run_health_checks(db: Session) -> dict:
    if not settings.health.enabled:
        return {"checked": 0, "down": 0, "skipped": True}
    monitors = db.query(Monitor).filter(Monitor.enabled.is_(True)).order_by(Monitor.name).all()
    down = 0
    for monitor in monitors:
        try:
            if check_one(db, monitor) == DOWN:
                down += 1
        except Exception:
            db.rollback()
            logger.exception("생존 확인 실패: %s", monitor.name)
    return {"checked": len(monitors), "down": down, "skipped": False}
