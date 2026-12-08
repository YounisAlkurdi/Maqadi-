"""Integration tests for F20 item assignment, filters, member removal cleanup, and isolation."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.domain.enums import MEMBER_COLORS
from app.main import create_app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_assignee.db"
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


def test_self_assign_and_unassign_flow(client: TestClient) -> None:
    admin = _create_hh(client, "بيت العائلة", "أبو أحمد")
    m1 = _join_hh(client, admin["household"]["invite_code"], "سارة")
    m2 = _join_hh(client, admin["household"]["invite_code"], "عمر")

    admin_hdr = {"Authorization": f"Bearer {admin['member_token']}"}
    m1_hdr = {"Authorization": f"Bearer {m1['member_token']}"}
    m2_hdr = {"Authorization": f"Bearer {m2['member_token']}"}

    created = client.post(
        "/api/v1/items",
        headers=admin_hdr,
        json={"name": "حليب", "category": "dairy_eggs"},
    )
    assert created.status_code == 201
    item_id = created.json()["id"]
    assert created.json()["assigned_to_member_id"] is None

    # Any member can tap "أنا بجيبه" on an unassigned item.
    claim = client.post(
        f"/api/v1/items/{item_id}/assign",
        headers=m1_hdr,
        json={"member_id": m1["member"]["id"]},
    )
    assert claim.status_code == 200
    assert claim.json()["assigned_to_member_id"] == m1["member"]["id"]
    assert claim.json()["assigned_by_member_id"] == m1["member"]["id"]

    # Another regular member cannot steal an already-assigned item.
    steal = client.post(
        f"/api/v1/items/{item_id}/assign",
        headers=m2_hdr,
        json={"member_id": m2["member"]["id"]},
    )
    assert steal.status_code == 403

    # Third member cannot unassign someone else's assignment.
    unassign_m2 = client.delete(f"/api/v1/items/{item_id}/assign", headers=m2_hdr)
    assert unassign_m2.status_code == 403

    # Assignee can unassign themselves.
    unassign_m1 = client.delete(f"/api/v1/items/{item_id}/assign", headers=m1_hdr)
    assert unassign_m1.status_code == 200
    assert unassign_m1.json()["assigned_to_member_id"] is None


def test_creator_and_manager_can_assign_others(client: TestClient) -> None:
    admin = _create_hh(client, "بيت العائلة", "أبو أحمد")
    m1 = _join_hh(client, admin["household"]["invite_code"], "سارة")
    m2 = _join_hh(client, admin["household"]["invite_code"], "عمر")

    admin_hdr = {"Authorization": f"Bearer {admin['member_token']}"}
    m1_hdr = {"Authorization": f"Bearer {m1['member_token']}"}
    m2_hdr = {"Authorization": f"Bearer {m2['member_token']}"}

    # m1 creates an item; m1 (creator) can assign it to m2.
    created = client.post(
        "/api/v1/items",
        headers=m1_hdr,
        json={"name": "خبز"},
    )
    assert created.status_code == 201
    item_id = created.json()["id"]

    # m2 (neither creator nor manager) cannot assign m1's item to someone else.
    forbidden = client.post(
        f"/api/v1/items/{item_id}/assign",
        headers=m2_hdr,
        json={"member_id": m1["member"]["id"]},
    )
    assert forbidden.status_code == 403

    # Creator m1 assigns to m2.
    assigned = client.post(
        f"/api/v1/items/{item_id}/assign",
        headers=m1_hdr,
        json={"member_id": m2["member"]["id"]},
    )
    assert assigned.status_code == 200
    assert assigned.json()["assigned_to_member_id"] == m2["member"]["id"]

    # Manager can reassign to m1.
    reassigned = client.post(
        f"/api/v1/items/{item_id}/assign",
        headers=admin_hdr,
        json={"member_id": m1["member"]["id"]},
    )
    assert reassigned.status_code == 200
    assert reassigned.json()["assigned_to_member_id"] == m1["member"]["id"]


def test_create_update_paste_and_filters(client: TestClient) -> None:
    admin = _create_hh(client, "بيت العائلة", "أبو أحمد")
    m1 = _join_hh(client, admin["household"]["invite_code"], "سارة")

    admin_hdr = {"Authorization": f"Bearer {admin['member_token']}"}
    m1_hdr = {"Authorization": f"Bearer {m1['member_token']}"}

    # Create with assignee
    r1 = client.post(
        "/api/v1/items",
        headers=admin_hdr,
        json={"name": "بيض", "assigned_to_member_id": m1["member"]["id"]},
    )
    assert r1.status_code == 201
    assert r1.json()["assigned_to_member_id"] == m1["member"]["id"]

    # Create unassigned
    r2 = client.post("/api/v1/items", headers=admin_hdr, json={"name": "زيت"})
    assert r2.status_code == 201

    # Paste confirm with assignee (works with LLM_PROVIDER=none)
    r3 = client.post(
        "/api/v1/paste/confirm",
        headers=admin_hdr,
        json={
            "items": [
                {
                    "name": "سكر",
                    "category": "pantry",
                    "urgency": "normal",
                    "assigned_to_member_id": admin["member"]["id"],
                }
            ]
        },
    )
    assert r3.status_code == 200
    assert r3.json()["items"][0]["assigned_to_member_id"] == admin["member"]["id"]

    # Filter: mine for m1 -> بيض
    mine_m1 = client.get("/api/v1/items?filter=mine", headers=m1_hdr)
    assert mine_m1.status_code == 200
    assert [i["name"] for i in mine_m1.json()["items"]] == ["بيض"]

    # Filter: unassigned -> زيت
    unassigned = client.get("/api/v1/items?filter=unassigned", headers=m1_hdr)
    assert unassigned.status_code == 200
    assert [i["name"] for i in unassigned.json()["items"]] == ["زيت"]

    # Update item assignee via PATCH
    patched = client.patch(
        f"/api/v1/items/{r2.json()['id']}",
        headers=admin_hdr,
        json={"assigned_to_member_id": m1["member"]["id"]},
    )
    assert patched.status_code == 200
    assert patched.json()["assigned_to_member_id"] == m1["member"]["id"]


def test_removing_member_clears_assignments_and_isolation(client: TestClient) -> None:
    hh_a = _create_hh(client, "بيت أ", "أبو أحمد")
    m_a = _join_hh(client, hh_a["household"]["invite_code"], "سارة")
    hh_b = _create_hh(client, "بيت ب", "أبو خالد")

    a_admin_hdr = {"Authorization": f"Bearer {hh_a['member_token']}"}
    b_admin_hdr = {"Authorization": f"Bearer {hh_b['member_token']}"}

    created = client.post(
        "/api/v1/items",
        headers=a_admin_hdr,
        json={"name": "تفاح", "assigned_to_member_id": m_a["member"]["id"]},
    )
    assert created.status_code == 201
    item_id = created.json()["id"]

    # Cross-household isolation: hh_b cannot assign hh_a's item
    cross_assign = client.post(
        f"/api/v1/items/{item_id}/assign",
        headers=b_admin_hdr,
        json={"member_id": hh_b["member"]["id"]},
    )
    assert cross_assign.status_code == 404

    # Cross-household isolation: hh_a cannot assign to hh_b's member
    cross_target = client.post(
        f"/api/v1/items/{item_id}/assign",
        headers=a_admin_hdr,
        json={"member_id": hh_b["member"]["id"]},
    )
    assert cross_target.status_code == 404

    # Removing m_a clears assignment in the same transaction
    del_res = client.delete(
        f"/api/v1/households/members/{m_a['member']['id']}",
        headers=a_admin_hdr,
    )
    assert del_res.status_code == 204

    items_res = client.get("/api/v1/items", headers=a_admin_hdr)
    assert items_res.status_code == 200
    apple = next(i for i in items_res.json()["items"] if i["id"] == item_id)
    assert apple["assigned_to_member_id"] is None
    assert apple["assigned_by_member_id"] is None
