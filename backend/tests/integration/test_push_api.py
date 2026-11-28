from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.enums import MEMBER_COLORS
from app.main import create_app


def _make_client(tmp_path) -> TestClient:
    db_path = tmp_path / "test_push.db"
    settings = Settings(
        app_env="test",
        database_url=f"sqlite+aiosqlite:///{db_path}",
        llm_provider="none",
    )
    app = create_app()
    from app.composition import create_lifespan

    app.router.lifespan_context = create_lifespan(settings)
    return TestClient(app)


def test_vapid_public_key_when_unconfigured(tmp_path) -> None:
    with _make_client(tmp_path) as client:
        res = client.get("/api/v1/push/vapid-public-key")
        assert res.status_code == 200
        assert res.json() == {"configured": False, "public_key": None}


def test_push_subscribe_unsubscribe_and_household_isolation(tmp_path) -> None:
    with _make_client(tmp_path) as client:
        h1 = client.post(
            "/api/v1/households",
            json={
                "household_name": "بيت 1",
                "display_name": "أحمد",
                "color": MEMBER_COLORS[0],
            },
        ).json()
        h2 = client.post(
            "/api/v1/households",
            json={
                "household_name": "بيت 2",
                "display_name": "سارة",
                "color": MEMBER_COLORS[1],
            },
        ).json()

        headers_h1 = {"Authorization": f"Bearer {h1['member_token']}"}
        headers_h2 = {"Authorization": f"Bearer {h2['member_token']}"}

        # Unauthenticated subscribe is rejected
        unauth = client.post(
            "/api/v1/push/subscribe",
            json={
                "endpoint": "https://push.example.com/sub1",
                "keys": {"p256dh": "p256dh_val", "auth": "auth_val"},
            },
        )
        assert unauth.status_code == 401

        # Household 1 subscribes
        sub_res = client.post(
            "/api/v1/push/subscribe",
            headers=headers_h1,
            json={
                "endpoint": "https://push.example.com/sub1",
                "keys": {"p256dh": "p256dh_val", "auth": "auth_val"},
            },
        )
        assert sub_res.status_code == 201
        assert sub_res.json() == {"subscribed": True}

        # Household 2 cannot unsubscribe Household 1's endpoint
        cross_unsub = client.request(
            "DELETE",
            "/api/v1/push/subscribe",
            headers=headers_h2,
            json={"endpoint": "https://push.example.com/sub1"},
        )
        assert cross_unsub.status_code == 200
        assert cross_unsub.json() == {"unsubscribed": False}

        # Household 1 can unsubscribe its own endpoint
        own_unsub = client.request(
            "DELETE",
            "/api/v1/push/subscribe",
            headers=headers_h1,
            json={"endpoint": "https://push.example.com/sub1"},
        )
        assert own_unsub.status_code == 200
        assert own_unsub.json() == {"unsubscribed": True}
