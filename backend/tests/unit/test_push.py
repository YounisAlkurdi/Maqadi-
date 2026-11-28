from datetime import UTC, datetime

from app.application.push import NotifyHousehold, PushEventBus, SubscribePush, UnsubscribePush
from app.domain.entities import PushSubscription
from app.domain.errors import ValidationError


class FakeClock:
    def now(self) -> datetime:
        return datetime(2026, 11, 28, 12, 0, tzinfo=UTC)


class FakePushSubscriptionRepo:
    def __init__(self) -> None:
        self.items: dict[str, PushSubscription] = {}

    async def upsert(self, subscription: PushSubscription) -> PushSubscription:
        for existing_id, existing in list(self.items.items()):
            if existing.endpoint == subscription.endpoint:
                del self.items[existing_id]
        self.items[subscription.id] = subscription
        return subscription

    async def delete_by_endpoint(self, household_id: str, member_id: str, endpoint: str) -> bool:
        for sub_id, sub in list(self.items.items()):
            if (
                sub.household_id == household_id
                and sub.member_id == member_id
                and sub.endpoint == endpoint
            ):
                del self.items[sub_id]
                return True
        return False

    async def delete_by_id(self, subscription_id: str) -> None:
        self.items.pop(subscription_id, None)

    async def list_by_household(self, household_id: str) -> list[PushSubscription]:
        return [sub for sub in self.items.values() if sub.household_id == household_id]


class FakePushNotifier:
    def __init__(self, *, alive: bool = True) -> None:
        self.alive = alive
        self.sent: list[tuple[str, str, str, str]] = []

    async def send(
        self,
        subscription: PushSubscription,
        *,
        title: str,
        body: str,
        url: str = "/list.html",
    ) -> bool:
        self.sent.append((subscription.member_id, title, body, url))
        return self.alive


async def test_subscribe_and_upsert_same_endpoint() -> None:
    repo = FakePushSubscriptionRepo()
    use_case = SubscribePush(repo, FakeClock())

    sub1 = await use_case.execute(
        household_id="h1",
        member_id="m1",
        endpoint="https://push.example.com/abc",
        p256dh="key1",
        auth="auth1",
    )
    sub2 = await use_case.execute(
        household_id="h1",
        member_id="m2",
        endpoint="https://push.example.com/abc",
        p256dh="key2",
        auth="auth2",
    )

    assert sub1.endpoint == sub2.endpoint
    all_subs = await repo.list_by_household("h1")
    assert len(all_subs) == 1
    assert all_subs[0].member_id == "m2"


async def test_subscribe_rejects_non_https_endpoint() -> None:
    repo = FakePushSubscriptionRepo()
    use_case = SubscribePush(repo, FakeClock())

    try:
        await use_case.execute(
            household_id="h1",
            member_id="m1",
            endpoint="http://insecure.example.com/push",
            p256dh="key1",
            auth="auth1",
        )
        raise AssertionError("Expected ValidationError")
    except ValidationError:
        pass


async def test_notify_household_excludes_actor_and_prunes_expired() -> None:
    repo = FakePushSubscriptionRepo()
    subscribe = SubscribePush(repo, FakeClock())
    await subscribe.execute(
        household_id="h1",
        member_id="m1",
        endpoint="https://push.example.com/m1",
        p256dh="k1",
        auth="a1",
    )
    await subscribe.execute(
        household_id="h1",
        member_id="m2",
        endpoint="https://push.example.com/m2",
        p256dh="k2",
        auth="a2",
    )

    notifier = FakePushNotifier(alive=False)
    notify = NotifyHousehold(repo, notifier)
    bus = PushEventBus(notify)

    await bus.publish(
        "h1",
        "item.created",
        {"item_id": "i1", "item_name": "حليب", "actor_member_id": "m1"},
    )

    assert len(notifier.sent) == 1
    assert notifier.sent[0][0] == "m2"
    assert "حليب" in notifier.sent[0][2]
    # Expired subscription (alive=False) should be pruned
    remaining = await repo.list_by_household("h1")
    assert [s.member_id for s in remaining] == ["m1"]


async def test_unsubscribe_only_removes_matching_member() -> None:
    repo = FakePushSubscriptionRepo()
    subscribe = SubscribePush(repo, FakeClock())
    unsubscribe = UnsubscribePush(repo)

    await subscribe.execute(
        household_id="h1",
        member_id="m1",
        endpoint="https://push.example.com/m1",
        p256dh="k1",
        auth="a1",
    )

    assert not await unsubscribe.execute(
        household_id="h1",
        member_id="m2",
        endpoint="https://push.example.com/m1",
    )
    assert await unsubscribe.execute(
        household_id="h1",
        member_id="m1",
        endpoint="https://push.example.com/m1",
    )
