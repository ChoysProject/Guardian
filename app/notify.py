"""알림 채널. 설정에서 켠 채널로만 보내고, 실패해도 예외를 올리지 않는다."""
from __future__ import annotations

import logging

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

EXPO_URL = "https://exp.host/--/api/v2/push/send"


def enabled_channels() -> list[str]:
    names: list[str] = []
    if settings.notify.expo.enabled and settings.notify.expo.tokens:
        names.append("expo")
    if settings.notify.webhook.enabled and settings.notify.webhook.url:
        names.append("webhook")
    return names


def send(title: str, body: str) -> list[str]:
    """켜진 채널로 한 번씩. 알림이 깨져도 감시는 계속 돌아야 하므로 사유만 돌려준다."""
    results: list[str] = []
    for channel in enabled_channels():
        try:
            if channel == "expo":
                _send_expo(title, body)
            else:
                _send_webhook(title, body)
            results.append(f"{channel}: ok")
        except Exception as exc:
            logger.warning("알림 실패 %s: %s", channel, exc)
            detail = str(exc).strip() or type(exc).__name__
            results.append(f"{channel}: {detail[:120]}")
    return results


def _send_expo(title: str, body: str) -> None:
    cfg = settings.notify.expo
    messages = [
        {
            "to": token,
            "title": title,
            "body": body,
            "sound": "default",
            "channelId": cfg.channel_id,
        }
        for token in cfg.tokens
    ]
    response = httpx.post(EXPO_URL, json=messages, timeout=settings.notify.timeout_seconds)
    response.raise_for_status()
    # Expo 는 토큰이 죽어도 200 을 준다. 실패는 본문 data[] 에만 있으므로 여기서 봐야 한다.
    try:
        tickets = (response.json() or {}).get("data") or []
    except Exception:
        return
    failed = [
        str((item.get("details") or {}).get("error") or item.get("message") or "error")
        for item in tickets
        if isinstance(item, dict) and item.get("status") == "error"
    ]
    if failed:
        raise RuntimeError(", ".join(dict.fromkeys(failed)))


def _send_webhook(title: str, body: str) -> None:
    cfg = settings.notify.webhook
    response = httpx.post(
        cfg.url,
        json={"title": title, "body": body},
        timeout=settings.notify.timeout_seconds,
    )
    response.raise_for_status()
