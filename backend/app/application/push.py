"""Use cases for Web Push subscriptions and household notifications."""

import asyncio
import uuid
from typing import Any
from urllib.parse import urlparse

from app.domain.entities import PushSubscription
from app.domain.errors import ValidationError
from app.domain.ports import Clock, PushNotifier, PushSubscriptionRepo


def _validate_endpoint(endpoint: str) -> str:
    clean = endpoint.strip()
    parsed = urlparse(clean)
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        raise ValidationError("Invalid push subscription endpoint")
    if parsed.scheme == "http" and parsed.hostname not in ("localhost", "127.0.0.1"):
        raise ValidationError("Push subscription endpoint must use HTTPS")
    return clean


class SubscribePush:
    """Register or update a member's Web Push subscription."""

    def __init__(self, repo: PushSubscriptionRepo, clock: Clock) -> None:
        self._repo = repo
        self._clock = clock

    async def execute(
        self,
        *,
        household_id: str,
        member_id: str,
        endpoint: str,
        p256dh: str,
        auth: str,
    ) -> PushSubscription:
        clean_endpoint = _validate_endpoint(endpoint)
        clean_p256dh = p256dh.strip()
        clean_auth = auth.strip()
        if not clean_p256dh or not clean_auth:
            raise ValidationError("Push subscription keys are required")

        sub = PushSubscription(
            id=str(uuid.uuid4()),
            household_id=household_id,
            member_id=member_id,
            endpoint=clean_endpoint,
            p256dh=clean_p256dh,
            auth=clean_auth,
            created_at=self._clock.now(),
        )
        return await self._repo.upsert(sub)


class UnsubscribePush:
    """Remove a member's Web Push subscription."""

    def __init__(self, repo: PushSubscriptionRepo) -> None:
        self._repo = repo

    async def execute(self, *, household_id: str, member_id: str, endpoint: str) -> bool:
        clean = endpoint.strip()
        if not clean:
            raise ValidationError("Endpoint is required")
        return await self._repo.delete_by_endpoint(household_id, member_id, clean)


class NotifyHousehold:
    """Send a push notification to household members (optionally excluding the actor)."""

    def __init__(self, repo: PushSubscriptionRepo, notifier: PushNotifier) -> None:
        self._repo = repo
        self._notifier = notifier

    async def execute(
        self,
        *,
        household_id: str,
        title: str,
        body: str,
        url: str = "/list.html",
        exclude_member_id: str | None = None,
    ) -> int:
        subscriptions = await self._repo.list_by_household(household_id)
        targets = [
            sub
            for sub in subscriptions
            if exclude_member_id is None or sub.member_id != exclude_member_id
        ]
        if not targets:
            return 0

        async def _deliver(sub: PushSubscription) -> bool:
            alive = await self._notifier.send(sub, title=title, body=body, url=url)
            if not alive:
                await self._repo.delete_by_id(sub.id)
                return False
            return True

        results = await asyncio.gather(*(_deliver(sub) for sub in targets), return_exceptions=True)
        return sum(1 for r in results if r is True)


class PushEventBus:
    """EventBus adapter that dispatches background Web Push notifications for list events."""

    def __init__(self, notify_household: NotifyHousehold) -> None:
        self._notify = notify_household

    async def publish(self, household_id: str, event_type: str, payload: dict[str, Any]) -> None:
        actor_member_id = payload.get("actor_member_id")
        if event_type == "item.created":
            count = payload.get("count")
            if isinstance(count, int) and count > 1:
                title = "طلبات جديدة في مقاضي"
                body = f"تمت إضافة {count} طلبات جديدة"
            else:
                item_name = payload.get("item_name")
                title = "طلب جديد في مقاضي"
                body = f"تمت إضافة: {item_name}" if item_name else "تمت إضافة طلب جديد"
            await self._notify.execute(
                household_id=household_id,
                title=title,
                body=body,
                url="/list.html",
                exclude_member_id=actor_member_id,
            )
        elif event_type == "item.updated" and payload.get("status") == "bought":
            item_name = payload.get("item_name")
            title = "تم شراء طلب"
            body = f"تم شراء: {item_name}" if item_name else "تم شراء طلب من القائمة"
            await self._notify.execute(
                household_id=household_id,
                title=title,
                body=body,
                url="/list.html",
                exclude_member_id=actor_member_id,
            )
