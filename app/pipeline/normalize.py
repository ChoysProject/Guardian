from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable

# pino·bunyan 이 쓰는 숫자 레벨. 10 trace / 20 debug / 30 info / 40 warn / 50 error / 60 fatal.
JSON_LEVELS = {10: "debug", 20: "debug", 30: "info", 40: "warn", 50: "error", 60: "error"}

LEVEL_ALIASES = {
    "ERR": "error",
    "ERROR": "error",
    "FATAL": "error",
    "CRIT": "error",
    "CRITICAL": "error",
    "WARN": "warn",
    "WARNING": "warn",
    "INFO": "info",
    "DEBUG": "debug",
    "TRACE": "debug",
}

LEVEL_RE = re.compile(
    r"\b(ERROR|ERR|FATAL|CRITICAL|CRIT|WARN|WARNING|INFO|DEBUG|TRACE)\b",
    re.IGNORECASE,
)
ISO_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)"
    r"(?:\s+(?P<level>[A-Z]+))?"
    r"(?:\s+\[(?P<proc>[^\]]+)\])?"
    r"\s+(?P<msg>.*)$"
)
SYSLOG_RE = re.compile(
    r"^(?P<ts>\w{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2})\s+"
    r"(?P<host>\S+)\s+"
    r"(?P<proc>\S+?)(?:\[(?P<pid>\d+)\])?:\s+"
    r"(?P<msg>.*)$"
)
BRACKET_LEVEL_RE = re.compile(r"^\[(?P<level>[A-Za-z]+)\]\s*(?P<msg>.*)$")

IP_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
NUM_RE = re.compile(r"\b\d+\b")
UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
HEX_RE = re.compile(r"\b0x[0-9a-fA-F]+\b")


@dataclass
class NormalizedEvent:
    raw: str
    message: str
    level: str = "info"
    host: str = ""
    process_name: str = ""
    occurred_at: datetime | None = None
    signature: str = ""
    extra: dict = field(default_factory=dict)


def canonicalize_level(value: str | None) -> str | None:
    if not value:
        return None
    return LEVEL_ALIASES.get(value.upper())


def make_signature(message: str) -> str:
    text = UUID_RE.sub("<uuid>", message)
    text = HEX_RE.sub("<hex>", text)
    text = IP_RE.sub("<ip>", text)
    text = NUM_RE.sub("<n>", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:480]


def _parse_iso(ts: str) -> datetime | None:
    raw = ts.replace("Z", "+00:00")
    if re.match(r".*[+-]\d{4}$", raw):
        raw = raw[:-5] + raw[-5:-2] + ":" + raw[-2:]
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)


def _parse_syslog_ts(ts: str, now: datetime | None = None) -> datetime | None:
    now = now or datetime.utcnow()
    try:
        parsed = datetime.strptime(f"{now.year} {ts}", "%Y %b %d %H:%M:%S")
    except ValueError:
        return None
    return parsed


def _parse_epoch(value: float) -> datetime | None:
    # pino 는 밀리초로 찍는다. 1e11 보다 크면 초가 아니라 밀리초다(초라면 서기 5138년).
    seconds = value / 1000 if value > 1e11 else value
    try:
        return datetime.fromtimestamp(seconds, timezone.utc).replace(tzinfo=None)
    except (ValueError, OSError, OverflowError):
        return None


def _parse_json_line(raw: str, default_host: str) -> NormalizedEvent | None:
    """pino·bunyan 처럼 한 줄이 통째로 JSON 인 로그. 숫자 레벨을 못 읽으면 전부 info 로 떨어진다."""
    try:
        doc = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(doc, dict):
        return None
    message = str(doc.get("msg") or doc.get("message") or "").strip()

    # 던져진 예외는 msg 가 뭉뚱그려져 있고 원인은 err.message 에 있다.
    err = doc.get("err")
    if isinstance(err, dict):
        detail = str(err.get("message") or "").strip()
        if detail and detail not in message:
            message = f"{message}: {detail}" if message else detail
    # msg 없이 레벨만 찍는 줄(logger.error({err}))이 있다. 본문이 없다고 버리면 레벨까지 잃는다.
    if not message:
        message = raw

    value = doc.get("level")
    level = None
    if isinstance(value, bool):
        level = None
    elif isinstance(value, (int, float)):
        level = JSON_LEVELS.get(int(value) // 10 * 10)
    elif value:
        level = canonicalize_level(str(value))
    if not level:
        found = LEVEL_RE.search(raw)
        level = canonicalize_level(found.group(1)) if found else "info"

    stamp = doc.get("time", doc.get("timestamp", doc.get("@timestamp")))
    occurred_at = None
    if isinstance(stamp, bool):
        occurred_at = None
    elif isinstance(stamp, (int, float)):
        occurred_at = _parse_epoch(stamp)
    elif isinstance(stamp, str):
        occurred_at = _parse_iso(stamp)

    return NormalizedEvent(
        raw=raw,
        message=message,
        level=level or "info",
        host=str(doc.get("hostname") or default_host),
        process_name=str(doc.get("name") or ""),
        occurred_at=occurred_at,
        signature=make_signature(message),
    )


def parse_line(line: str, default_host: str = "") -> NormalizedEvent | None:
    raw = line.rstrip("\r\n")
    if not raw.strip():
        return None

    if raw.lstrip().startswith("{"):
        event = _parse_json_line(raw.strip(), default_host)
        if event:
            return event

    host = default_host
    process_name = ""
    message = raw
    occurred_at = None
    level = None

    iso = ISO_RE.match(raw)
    syslog = SYSLOG_RE.match(raw)
    if iso:
        occurred_at = _parse_iso(iso.group("ts"))
        level = canonicalize_level(iso.group("level"))
        process_name = iso.group("proc") or ""
        message = iso.group("msg")
    elif syslog:
        occurred_at = _parse_syslog_ts(syslog.group("ts"))
        host = syslog.group("host") or default_host
        process_name = syslog.group("proc") or ""
        message = syslog.group("msg")

    bracket = BRACKET_LEVEL_RE.match(message)
    if bracket and not level:
        level = canonicalize_level(bracket.group("level"))
        message = bracket.group("msg")

    if not level:
        found = LEVEL_RE.search(raw)
        level = canonicalize_level(found.group(1)) if found else "info"

    return NormalizedEvent(
        raw=raw,
        message=message.strip(),
        level=level or "info",
        host=host,
        process_name=process_name,
        occurred_at=occurred_at,
        signature=make_signature(message.strip()),
    )


def parse_text(text: str, default_host: str = "") -> list[NormalizedEvent]:
    events: list[NormalizedEvent] = []
    for line in text.splitlines():
        event = parse_line(line, default_host=default_host)
        if event:
            events.append(event)
    return events


def iter_levels(events: Iterable[NormalizedEvent], *levels: str) -> list[NormalizedEvent]:
    wanted = {item.lower() for item in levels}
    return [event for event in events if event.level in wanted]
