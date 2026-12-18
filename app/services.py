"""서버에 떠 있는 pm2 프로세스를 읽기만 한다. 재시작·중지 같은 동작은 넣지 않는다."""

from __future__ import annotations

import json
import logging
import shlex
from datetime import datetime

from app.config import settings
from app.models import Server

logger = logging.getLogger(__name__)

# pm2 jlist 는 pm2_env.env 에 프로세스 환경변수를 통째로 담는다(.env 값 포함).
# 그래서 서버 쪽에서 쓸 필드만 추려 보낸다. node 는 pm2 가 있으면 반드시 있다.
_PROJECT_JS = (
    'let s="";'
    'process.stdin.on("data",d=>s+=d).on("end",()=>{'
    'const out=JSON.parse(s||"[]").map(p=>{'
    'const e=p.pm2_env||{},m=p.monit||{};'
    'return {name:p.name,id:p.pm_id,status:e.status,restarts:e.restart_time,'
    'started:e.pm_uptime,memory:m.memory,cpu:m.cpu};'
    '});'
    'process.stdout.write(JSON.stringify(out));'
    '});'
)
PM2_COMMAND = f"pm2 jlist 2>/dev/null | node -e {shlex.quote(_PROJECT_JS)}"


def parse_processes(raw: str) -> list[dict]:
    """추려 온 JSON 을 화면에 쓸 모양으로. 깨진 줄은 조용히 버린다."""
    text = (raw or "").strip()
    if not text:
        return []
    try:
        rows = json.loads(text)
    except json.JSONDecodeError:
        return []
    if not isinstance(rows, list):
        return []
    out: list[dict] = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("name"):
            continue
        out.append(
            {
                "name": str(row.get("name")),
                "id": row.get("id"),
                "status": str(row.get("status") or "unknown"),
                "restarts": int(row.get("restarts") or 0),
                "started_at": _epoch_ms(row.get("started")),
                "memory_mb": round((row.get("memory") or 0) / 1048576, 1),
                "cpu": row.get("cpu") or 0,
            }
        )
    out.sort(key=lambda item: item["name"])
    return out


def _epoch_ms(value) -> datetime | None:
    try:
        return datetime.utcfromtimestamp(int(value) / 1000)
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def list_processes(server: Server) -> list[dict]:
    """서버 한 대의 pm2 목록. 연결 실패는 호출한 쪽에서 서버별로 보여준다."""
    from app.resource_collect import _connect

    client = _connect(server)
    try:
        _stdin, stdout, _stderr = client.exec_command(
            PM2_COMMAND,
            timeout=settings.collect.ssh_timeout_seconds,
        )
        raw = stdout.read().decode("utf-8", errors="replace")
    finally:
        client.close()
    return parse_processes(raw)


def collect_all(servers: list[Server]) -> list[dict]:
    """서버마다 결과나 사유 중 하나를 담아 돌려준다. 한 대가 막혀도 나머지는 보인다."""
    groups = []
    for server in servers:
        entry = {"server": server, "processes": [], "error": ""}
        try:
            entry["processes"] = list_processes(server)
        except Exception as exc:
            logger.warning("pm2 조회 실패 %s: %s", server.name, exc)
            entry["error"] = str(exc).strip() or type(exc).__name__
        groups.append(entry)
    return groups
