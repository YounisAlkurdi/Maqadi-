"""Web Push notifier adapter using pywebpush and VAPID."""

import asyncio
import json
import logging
from urllib.parse import urlparse

from py_vapid import Vapid
from pywebpush import WebPushException, webpush

from app.domain.entities import PushSubscription

logger = logging.getLogger(__name__)


def _load_vapid(raw_key: str) -> Vapid | None:
    cleaned = raw_key.replace("\\n", "\n").strip()
    if not cleaned:
        return None
    if "BEGIN " in cleaned:
        return Vapid.from_pem(cleaned.encode("utf-8"))
    return Vapid.from_string(private_key=cleaned)


class WebPushNotifier:
    """Sends Web Push notifications via pywebpush in a worker thread."""

    def __init__(
        self,
        *,
        vapid_private_key: str,
        vapid_subject: str,
        ttl_seconds: int = 3600,
    ) -> None:
        self._vapid = _load_vapid(vapid_private_key)
        self._vapid_subject = vapid_subject.strip() or "mailto:admin@maqadi.app"
        self._ttl_seconds = ttl_seconds

    @property
    def is_configured(self) -> bool:
        return self._vapid is not None

    async def send(
        self,
        subscription: PushSubscription,
        *,
        title: str,
        body: str,
        url: str = "/list.html",
    ) -> bool:
        """Send a push notification. Returns False if the subscription is expired/gone (404/410)."""
        if self._vapid is None:
            return True

        payload = json.dumps(
            {"title": title, "body": body, "url": url},
            ensure_ascii=False,
        )
        subscription_info = {
            "endpoint": subscription.endpoint,
            "keys": {
                "p256dh": subscription.p256dh,
                "auth": subscription.auth,
            },
        }
        parsed = urlparse(subscription.endpoint)
        aud = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else ""
        claims: dict[str, str] = {"sub": self._vapid_subject}
        if aud:
            claims["aud"] = aud

        def _send_sync() -> bool:
            try:
                webpush(
                    subscription_info=subscription_info,
                    data=payload,
                    vapid_private_key=self._vapid,
                    vapid_claims=claims,
                    ttl=self._ttl_seconds,
                )
                return True
            except WebPushException as exc:
                status_code = exc.response.status_code if exc.response is not None else None
                if status_code in (404, 410):
                    return False
                logger.warning("WebPush delivery failed (status=%s)", status_code)
                return True
            except Exception:
                logger.warning("WebPush unexpected error", exc_info=True)
                return True

        return await asyncio.to_thread(_send_sync)
