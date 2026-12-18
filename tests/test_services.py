import json

from fastapi.testclient import TestClient

from app import services
from app.main import app
from app.models import Server, SessionLocal, init_db

SAMPLE = json.dumps(
    [
        {
            "name": "moa-server",
            "id": 1,
            "status": "online",
            "restarts": 2,
            "started": 1764000000000,
            "memory": 92800000,
            "cpu": 0.4,
        },
        {
            "name": "guardian",
            "id": 3,
            "status": "errored",
            "restarts": 0,
            "started": None,
            "memory": None,
            "cpu": None,
        },
    ]
)


def test_parse_processes_shapes_rows():
    rows = services.parse_processes(SAMPLE)
    assert [row["name"] for row in rows] == ["guardian", "moa-server"]  # 이름순
    moa = rows[1]
    assert moa["status"] == "online"
    assert moa["restarts"] == 2
    assert moa["memory_mb"] == 88.5
    assert moa["started_at"].year == 2025


def test_parse_processes_tolerates_missing_fields():
    broken = services.parse_processes(SAMPLE)[0]
    assert broken["started_at"] is None
    assert broken["memory_mb"] == 0.0
    assert broken["cpu"] == 0


def test_parse_processes_bad_input():
    assert services.parse_processes("") == []
    assert services.parse_processes("pm2: command not found") == []
    assert services.parse_processes('{"not": "a list"}') == []
    assert services.parse_processes('[{"status": "online"}]') == []  # 이름 없으면 버린다


def test_pm2_command_does_not_ship_environment():
    # pm2_env.env 에 .env 값이 들어 있으므로, 서버에서 추려 보내야 한다.
    assert "pm2 jlist" in services.PM2_COMMAND
    assert "node -e" in services.PM2_COMMAND
    assert "env" not in services._PROJECT_JS.split("return")[1]


def test_collect_all_reports_per_server_error(monkeypatch):
    ok = Server(name="good", host="10.0.0.1", username="u")
    bad = Server(name="bad", host="10.0.0.2", username="u")

    def _list(server):
        if server.name == "bad":
            raise RuntimeError("연결 거부")
        return services.parse_processes(SAMPLE)

    monkeypatch.setattr(services, "list_processes", _list)
    groups = services.collect_all([ok, bad])
    assert groups[0]["error"] == ""
    assert len(groups[0]["processes"]) == 2
    assert groups[1]["error"] == "연결 거부"
    assert groups[1]["processes"] == []


def test_services_page_lists_processes(monkeypatch):
    init_db()
    db = SessionLocal()
    try:
        db.query(Server).filter(Server.name == "pm2-box").delete()
        db.add(Server(name="pm2-box", collector_type="ssh", host="10.0.0.9", username="u", enabled=True))
        db.commit()
    finally:
        db.close()

    monkeypatch.setattr(services, "list_processes", lambda server: services.parse_processes(SAMPLE))
    with TestClient(app) as client:
        body = client.get("/services").text
    assert "moa-server" in body
    assert "88.5 MB" in body
    assert "errored" in body
    assert "pm2 restart" in body  # 재시작은 사람이 한다는 안내


def test_services_page_shows_connect_error(monkeypatch):
    init_db()
    db = SessionLocal()
    try:
        db.query(Server).filter(Server.name == "pm2-box").delete()
        db.add(Server(name="pm2-box", collector_type="ssh", host="10.0.0.9", username="u", enabled=True))
        db.commit()
    finally:
        db.close()

    def _boom(server):
        raise RuntimeError("timed out")

    monkeypatch.setattr(services, "list_processes", _boom)
    with TestClient(app) as client:
        body = client.get("/services").text
    assert "조회 실패: timed out" in body
