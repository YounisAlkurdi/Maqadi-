"""Integration tests for F21 soft delete, trash/restore, 30-day purge, events, and isolation."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import get_settings
from app.domain.enums import MEMBER_COLORS
from app.infrastructure import repos
from app.main import create_app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_trash_history.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file}")
    monkeypatch.setenv("LLM_PROVIDER", "none")
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()


def _create_hh(client: TestClient, hh_name: str, admin_name: str) -> dict:
    res = client.post(
        "/api/v1/households",
        json={"household_name": hh_name, "display_name": admin_name, "color": MEMBER_COLORS[0]},
    )
    assert res.status_code == 201
    return res.json()


def _join_hh(client: TestClient, invite_code: str, name: str) -> dict:
    res = client.post(
        "/api/v1/households/join",
        json={"invite_code": invite_code, "display_name": name, "color": MEMBER_COLORS[1]},
    )
    assert res.status_code == 200
    return res.json()


def test_soft_delete_excluded_from_all_read_paths_and_restore(client: TestClient) -> None:
    admin = _create_hh(client, "بيت العائلة", "أبو أحمد")
    member = _join_hh(client, admin["household"]["invite_code"], "سارة")

    admin_hdr = {"Authorization": f"Bearer {admin['member_token']}"}
    member_hdr = {"Authorization": f"Bearer {member['member_token']}"}

    created = client.post(
        "/api/v1/items",
        headers=member_hdr,
        json={"name": "حليب", "category": "dairy_eggs"},
    )
    assert created.status_code == 201
    item_id = created.json()["id"]

    # Creator can soft-delete their own open item.
    deleted = client.delete(f"/api/v1/items/{item_id}", headers=member_hdr)
    assert deleted.status_code == 200
    assert deleted.json()["deleted_at"] is not None
    assert deleted.json()["deleted_by_member_id"] == member["member"]["id"]

    # Every read path excludes deleted item.
    assert client.get("/api/v1/items", headers=admin_hdr).json()["items"] == []
    assert client.get("/api/v1/items/history", headers=admin_hdr).json()["items"] == []
    assert (
        client.patch(
            f"/api/v1/items/{item_id}", headers=admin_hdr, json={"name": "لبن"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/items/{item_id}/status", headers=admin_hdr, json={"status": "bought"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/items/{item_id}/assign",
            headers=admin_hdr,
            json={"member_id": admin["member"]["id"]},
        ).status_code
        == 404
    )

    preview = client.post("/api/v1/paste/preview", headers=admin_hdr, json={"text": "حليب"})
    assert preview.status_code == 200
    assert all(i["merge_with_item_id"] is None for i in preview.json()["items"])

    # Non-manager cannot access trash or restore.
    assert client.get("/api/v1/items/trash", headers=member_hdr).status_code == 403
    assert client.post(f"/api/v1/items/{item_id}/restore", headers=member_hdr).status_code == 403

    # Manager sees it in trash and restores it.
    trash = client.get("/api/v1/items/trash", headers=admin_hdr)
    assert trash.status_code == 200
    assert [i["id"] for i in trash.json()["items"]] == [item_id]

    restored = client.post(f"/api/v1/items/{item_id}/restore", headers=admin_hdr)
    assert restored.status_code == 200
    assert restored.json()["deleted_at"] is None
    assert [i["id"] for i in client.get("/api/v1/items", headers=admin_hdr).json()["items"]] == [
        item_id
    ]

    # Re-adding after delete succeeds without 409, and restoring when duplicate exists returns 409.
    assert client.delete(f"/api/v1/items/{item_id}", headers=admin_hdr).status_code == 200
    readded = client.post("/api/v1/items", headers=admin_hdr, json={"name": "حليب"})
    assert readded.status_code == 201
    conflict_restore = client.post(f"/api/v1/items/{item_id}/restore", headers=admin_hdr)
    assert conflict_restore.status_code == 409


@pytest.mark.asyncio
async def test_purge_only_items_older_than_30_days(client: TestClient) -> None:
    admin = _create_hh(client, "بيت العائلة", "أبو أحمد")
    admin_hdr = {"Authorization": f"Bearer {admin['member_token']}"}

    old_item = client.post("/api/v1/items", headers=admin_hdr, json={"name": "خبز"}).json()
    recent_item = client.post("/api/v1/items", headers=admin_hdr, json={"name": "بيض"}).json()

    assert client.delete(f"/api/v1/items/{old_item['id']}", headers=admin_hdr).status_code == 200
    assert client.delete(f"/api/v1/items/{recent_item['id']}", headers=admin_hdr).status_code == 200

    # Age old_item to 31 days ago and recent_item to 29 days ago directly in DB.
    engine = client.app.state.db_engine  # type: ignore[union-attr]
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE items SET deleted_at = :ts WHERE id = :id"),
            {"ts": now - timedelta(days=31), "id": old_item["id"]},
        )
        await conn.execute(
            text("UPDATE items SET deleted_at = :ts WHERE id = :id"),
            {"ts": now - timedelta(days=29), "id": recent_item["id"]},
        )

    # Listing trash triggers purge; only >30-day item is purged.
    trash = client.get("/api/v1/items/trash", headers=admin_hdr)
    assert trash.status_code == 200
    assert [i["id"] for i in trash.json()["items"]] == [recent_item["id"]]


def test_events_logged_for_actions_privacy_cap_and_isolation(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    hh_a = _create_hh(client, "بيت أ", "أبو أحمد")
    m_a = _join_hh(client, hh_a["household"]["invite_code"], "سارة")
    hh_b = _create_hh(client, "بيت ب", "أبو خالد")

    a_admin_hdr = {"Authorization": f"Bearer {hh_a['member_token']}"}
    a_member_hdr = {"Authorization": f"Bearer {m_a['member_token']}"}
    b_admin_hdr = {"Authorization": f"Bearer {hh_b['member_token']}"}

    # Member cannot read events.
    assert client.get("/api/v1/items/events", headers=a_member_hdr).status_code == 403

    # Perform lifecycle actions: add, edit, assign, buy, unbuy, delete, restore, role change, paste.
    item = client.post("/api/v1/items", headers=a_admin_hdr, json={"name": "تفاح"}).json()
    item_id = item["id"]
    client.patch(
        f"/api/v1/items/{item_id}", headers=a_admin_hdr, json={"note": "أحمر"}
    ).raise_for_status()
    client.post(
        f"/api/v1/items/{item_id}/assign",
        headers=a_admin_hdr,
        json={"member_id": m_a["member"]["id"]},
    ).raise_for_status()
    client.post(
        f"/api/v1/items/{item_id}/status", headers=a_admin_hdr, json={"status": "bought"}
    ).raise_for_status()
    client.post(
        f"/api/v1/items/{item_id}/status", headers=a_admin_hdr, json={"status": "open"}
    ).raise_for_status()
    client.delete(f"/api/v1/items/{item_id}", headers=a_admin_hdr).raise_for_status()
    client.post(f"/api/v1/items/{item_id}/restore", headers=a_admin_hdr).raise_for_status()
    client.patch(
        f"/api/v1/households/members/{m_a['member']['id']}/role",
        headers=a_admin_hdr,
        json={"role": "admin"},
    ).raise_for_status()

    raw_paste_secret = "رسالة واتساب سرية للغاية"
    client.post(
        "/api/v1/paste/confirm",
        headers=a_admin_hdr,
        json={"items": [{"name": "موز", "category": "produce", "urgency": "normal"}]},
    ).raise_for_status()

    events_res = client.get("/api/v1/items/events", headers=a_admin_hdr)
    assert events_res.status_code == 200
    events = events_res.json()["events"]
    types = {e["event_type"] for e in events}
    assert {
        "item.added",
        "item.edited",
        "item.assigned",
        "item.bought",
        "item.unbought",
        "item.deleted",
        "item.restored",
        "member.role_changed",
    }.issubset(types)

    # Edit event stores structured old/new values; no raw text or tokens anywhere.
    edit_ev = next(e for e in events if e["event_type"] == "item.edited")
    edit_payload = json.loads(edit_ev["payload_json"])
    assert edit_payload["changes"]["note"] == {"old": None, "new": "أحمر"}
    serialized_all = json.dumps(events, ensure_ascii=False)
    assert raw_paste_secret not in serialized_all
    assert hh_a["member_token"] not in serialized_all

    # Household isolation: hh_b cannot see hh_a's events or trash/restore hh_a's item.
    assert client.get("/api/v1/items/events", headers=b_admin_hdr).json()["events"] == []
    assert client.get("/api/v1/items/trash", headers=b_admin_hdr).json()["items"] == []
    assert client.delete(f"/api/v1/items/{item_id}", headers=b_admin_hdr).status_code == 404
    assert client.post(f"/api/v1/items/{item_id}/restore", headers=b_admin_hdr).status_code == 404

    # Cap enforcement: verify household event cap trims older events.
    monkeypatch.setattr(repos, "MAX_HOUSEHOLD_EVENTS", 5)
    client.post("/api/v1/items", headers=a_admin_hdr, json={"name": "برتقال"}).raise_for_status()
    capped = client.get("/api/v1/items/events", headers=a_admin_hdr).json()["events"]
    assert len(capped) == 5
