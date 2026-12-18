from datetime import datetime

from app.pipeline.normalize import make_signature, parse_line, parse_text


def test_parse_iso_error_line():
    event = parse_line("2026-08-25 10:03:44 ERROR [worker] Connection refused to 10.0.0.12:5432")
    assert event is not None
    assert event.level == "error"
    assert event.process_name == "worker"
    assert "Connection refused" in event.message
    assert "<ip>" in event.signature
    assert "10.0.0.12" not in event.signature


def test_parse_syslog_auth():
    event = parse_line(
        "Aug 25 11:15:03 demo-local sshd[4412]: Failed password for root from 192.168.10.5 port 55122 ssh2",
        default_host="fallback",
    )
    assert event is not None
    assert event.host == "demo-local"
    assert event.process_name == "sshd"
    assert event.level == "info"


def test_parse_bracket_level():
    event = parse_line("[ERROR] boom")
    assert event is not None
    assert event.level == "error"
    assert event.message == "boom"


def test_signature_strips_noise():
    sig = make_signature("timeout id=0xabc user=9 uuid=aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
    assert "0xabc" not in sig
    assert "<hex>" in sig
    assert "<uuid>" in sig


def test_parse_text_skips_blank():
    events = parse_text("\n\nINFO ok\n")
    assert len(events) == 1
    assert events[0].level == "info"


def test_parse_pino_error_line():
    event = parse_line(
        '{"level":50,"time":1700000000000,"pid":9,"hostname":"box-1",'
        '"err":{"type":"Error","message":"connect ECONNREFUSED"},"msg":"request errored"}',
        default_host="fallback",
    )
    assert event is not None
    assert event.level == "error"
    assert event.host == "box-1"
    # 원인은 msg 가 아니라 err.message 에 있어서 붙여 둬야 규칙이 본다.
    assert event.message == "request errored: connect ECONNREFUSED"
    assert event.occurred_at == datetime(2023, 11, 14, 22, 13, 20)


def test_parse_pino_levels():
    warn = parse_line('{"level":40,"msg":"disk almost full"}')
    info = parse_line('{"level":30,"msg":"listening"}')
    worded = parse_line('{"level":"error","msg":"boom"}')
    custom = parse_line('{"level":55,"msg":"odd level"}')
    assert (warn.level, info.level, worded.level) == ("warn", "info", "error")
    assert custom.level == "error"  # 10 단위로 내림해 50 으로 본다
    assert info.signature == "listening"


def test_parse_json_falls_back_to_text():
    # dict 가 아니거나 깨진 JSON 은 기존 텍스트 경로로 떨어져야 한다.
    array = parse_line('{"level":50} trailing junk ERROR')
    assert array is not None and array.level == "error"
    nomsg = parse_line('{"level":50,"reqId":"req-1"}')
    assert nomsg is not None and nomsg.level == "error"
