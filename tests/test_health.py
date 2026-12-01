import json

from fastapi.testclient import TestClient

from app import health, notify
from app.config import settings
from app.main import app
from app.models import Monitor, MonitorEvent, SessionLocal, init_db
from app.plugins.runtime import solution_map


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text="{}"):
        self.status_code = status_code
        self._payload = payload
        self._text = text

    def json(self):
        if self._payload is None:
            raise ValueError("JSON 아님")
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def _fake_get(response_or_exc):
    def _get(url, timeout=None, follow_redirects=False):
        if isinstance(response_or_exc, Exception):
            raise response_or_exc
        return response_or_exc

    return _get


def test_probe_status_and_expected_json(monkeypatch):
    monkeypatch.setattr(health.httpx, "get", _fake_get(FakeResponse(200, {"ok": True, "mongo": True})))
    assert health.probe("http://x/health", {}, 1) == (True, 200, "")
    assert health.probe("http://x/health", {"mongo": True}, 1)[0] is True

    ok, code, reason = health.probe("http://x/health", {"mongo": False}, 1)
    assert ok is False and code == 200 and "mongo" in reason

    monkeypatch.setattr(health.httpx, "get", _fake_get(FakeResponse(503, {})))
    assert health.probe("http://x/health", {}, 1) == (False, 503, "HTTP 503")

    monkeypatch.setattr(health.httpx, "get", _fake_get(FakeResponse(200, None)))
    assert health.probe("http://x/health", {"ok": True}, 1)[2] == "응답이 JSON 이 아닙니다"

    monkeypatch.setattr(health.httpx, "get", _fake_get(RuntimeError("연결 거부")))
    ok, code, reason = health.probe("http://x/health", {}, 1)
    assert ok is False and code == 0 and "RuntimeError" in reason


def test_parse_expect_bad_input():
    assert health.parse_expect("") == {}
    assert health.parse_expect("{bad") == {}
    assert health.parse_expect("[1,2]") == {}
    assert health.parse_expect('{"a": 1}') == {"a": 1}


def test_transition_notifies_once_per_change(monkeypatch):
    init_db()
    sent = []
    monkeypatch.setattr(health, "notify_send", lambda title, body: sent.append((title, body)) or ["test: ok"])
    db = SessionLocal()
    try:
        db.query(MonitorEvent).delete()
        db.query(Monitor).delete()
        db.commit()
        monitor = Monitor(name="t-moa", url="http://x/health", expect_json="{}")
        db.add(monitor)
        db.commit()

        monkeypatch.setattr(health.httpx, "get", _fake_get(FakeResponse(500, {})))
        # fail_threshold=2 이므로 한 번 실패로는 장애가 아니다 (04:00 재부팅 같은 순간 끊김)
        assert health.check_one(db, monitor) == "unknown"
        assert sent == []
        assert health.check_one(db, monitor) == "down"
        assert len(sent) == 1

        # 계속 실패해도 알림은 다시 가지 않는다
        health.check_one(db, monitor)
        health.check_one(db, monitor)
        assert len(sent) == 1

        monkeypatch.setattr(health.httpx, "get", _fake_get(FakeResponse(200, {})))
        assert health.check_one(db, monitor) == "up"
        assert len(sent) == 2
        health.check_one(db, monitor)
        assert len(sent) == 2

        events = db.query(MonitorEvent).order_by(MonitorEvent.id).all()
        assert [item.status for item in events] == ["down", "up"]
    finally:
        db.query(MonitorEvent).delete()
        db.query(Monitor).delete()
        db.commit()
        db.close()


def test_first_check_up_is_not_notified(monkeypatch):
    init_db()
    sent = []
    monkeypatch.setattr(health, "notify_send", lambda title, body: sent.append(title) or [])
    monkeypatch.setattr(health.httpx, "get", _fake_get(FakeResponse(200, {})))
    db = SessionLocal()
    try:
        monitor = Monitor(name="t-first", url="http://x/health")
        db.add(monitor)
        db.commit()
        assert health.check_one(db, monitor) == "up"
        assert sent == []
    finally:
        db.query(Monitor).filter(Monitor.name == "t-first").delete()
        db.commit()
        db.close()


def test_notify_channels_off_by_default():
    assert notify.enabled_channels() == []
    assert notify.send("제목", "내용") == []


def test_notify_expo_posts_messages(monkeypatch):
    posted = {}

    def _post(url, json=None, timeout=None):
        posted["url"] = url
        posted["body"] = json
        return FakeResponse(200, {})

    monkeypatch.setattr(notify.httpx, "post", _post)
    monkeypatch.setattr(settings.notify.expo, "enabled", True)
    monkeypatch.setattr(settings.notify.expo, "tokens", ["ExponentPushToken[abc]"])
    try:
        assert notify.send("제목", "내용") == ["expo: ok"]
    finally:
        monkeypatch.undo()
    assert posted["url"] == notify.EXPO_URL
    assert posted["body"][0]["to"] == "ExponentPushToken[abc]"
    assert posted["body"][0]["sound"] == "default"
    assert posted["body"][0]["channelId"] == "notice"


def test_notify_failure_does_not_raise(monkeypatch):
    def _boom(url, json=None, timeout=None):
        raise RuntimeError("네트워크 없음")

    monkeypatch.setattr(notify.httpx, "post", _boom)
    monkeypatch.setattr(settings.notify.webhook, "enabled", True)
    monkeypatch.setattr(settings.notify.webhook, "url", "http://hook.example/x")
    assert notify.send("제목", "내용") == ["webhook: 네트워크 없음"]


def test_notify_expo_reports_dead_token(monkeypatch):
    """Expo 는 토큰이 죽어도 200 을 준다. ok 로 넘기면 안 온 알림을 왔다고 적는다."""
    ticket = {
        "data": [
            {
                "status": "error",
                "message": '"ExponentPushToken[x]" is not a valid Expo push token',
                "details": {"error": "DeviceNotRegistered"},
            }
        ]
    }
    monkeypatch.setattr(notify.httpx, "post", lambda url, json=None, timeout=None: FakeResponse(200, ticket))
    monkeypatch.setattr(settings.notify.expo, "enabled", True)
    monkeypatch.setattr(settings.notify.expo, "tokens", ["ExponentPushToken[x]"])
    assert notify.send("제목", "내용") == ["expo: DeviceNotRegistered"]


def test_monitor_pages_and_crud():
    with TestClient(app) as client:
        page = client.get("/monitors")
        assert page.status_code == 200
        assert "서비스 생존 감시" in page.text
        assert "감시 대상 추가" in page.text
        assert "알림 채널이 켜져 있지 않습니다" in page.text

        bad = client.post("/monitors", data={"name": "x", "url": "ftp://nope"})
        assert bad.status_code == 400
        assert "http:// 또는 https://" in bad.text

        bad = client.post("/monitors", data={"name": "x", "url": "http://x/h", "expect_json": "[1]"})
        assert bad.status_code == 400
        assert "객체여야 합니다" in bad.text

        bad = client.post("/monitors", data={"name": " ", "url": "http://x/h"})
        assert bad.status_code == 400

        made = client.post(
            "/monitors",
            data={"name": "t-web", "url": "http://127.0.0.1:9/health", "expect_json": '{"ok": true}'},
            follow_redirects=True,
        )
        assert made.status_code == 200
        assert "t-web" in made.text

        dup = client.post("/monitors", data={"name": "t-web", "url": "http://x/h"})
        assert dup.status_code == 400
        assert "이미 있습니다" in dup.text

        listed = client.get("/monitors")
        monitor_id = None
        db = SessionLocal()
        try:
            monitor_id = db.query(Monitor).filter(Monitor.name == "t-web").one().id
        finally:
            db.close()
        assert f"/monitors/{monitor_id}/check" in listed.text

        # 닫힌 포트라 실제로 실패하고, 첫 실패는 아직 장애가 아니다
        checked = client.post(f"/monitors/{monitor_id}/check", follow_redirects=True)
        assert checked.status_code == 200

        off = client.post(f"/monitors/{monitor_id}/toggle", follow_redirects=True)
        assert "꺼짐" in off.text

        home = client.get("/")
        assert "서비스 생존" in home.text

        gone = client.post(f"/monitors/{monitor_id}/delete", follow_redirects=True)
        assert "t-web" not in gone.text


def test_check_all_runs_without_targets():
    with TestClient(app) as client:
        done = client.post("/monitors/check-all", follow_redirects=True)
        assert done.status_code == 200


def test_solution_map_reads_manifest_rules():
    mapping = solution_map()
    assert "logrotate" in mapping["disk.full"]
    assert "proxy_read_timeout" in mapping["nginx.upstream_timeout"]
    assert "auth_failures" not in mapping


def test_finding_detail_shows_solution():
    init_db()
    with TestClient(app) as client:
        db = SessionLocal()
        try:
            from app.models import Finding, Server

            server = db.query(Server).first()
            assert server is not None
            finding = Finding(
                server_id=server.id,
                occurred_at=__import__("datetime").datetime.utcnow(),
                severity="error",
                signature="disk.full",
                sample_lines=json.dumps(["No space left on device"]),
                plugin="stage1.disk_full",
                bucket="2026-11-30",
            )
            db.add(finding)
            db.commit()
            finding_id = finding.id
        finally:
            db.close()
        page = client.get(f"/findings/{finding_id}")
        assert page.status_code == 200
        assert "조치 가이드" in page.text
        assert "logrotate" in page.text
