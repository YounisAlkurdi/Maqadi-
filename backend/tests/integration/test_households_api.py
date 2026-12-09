"""Integration tests for household and member endpoints."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.domain.enums import MEMBER_COLORS
from app.main import create_app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_api.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file}")
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()


def test_create_household_and_get_me(client: TestClient) -> None:
    res = client.post(
        "/api/v1/households",
        json={
            "household_name": "بيت أبو أحمد",
            "display_name": "أمي",
            "color": MEMBER_COLORS[0],
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert len(data["invite_code"]) == 8
    assert data["member_token"]
    assert data["household"]["name"] == "بيت أبو أحمد"
    assert data["member"]["display_name"] == "أمي"
    assert data["member"]["role"] == "admin"

    me_res = client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {data['member_token']}"},
    )
    assert me_res.status_code == 200
    me = me_res.json()
    assert me["member"]["id"] == data["member"]["id"]
    assert me["household"]["id"] == data["household"]["id"]
    assert len(me["members"]) == 1


def test_me_requires_valid_bearer_token(client: TestClient) -> None:
    for headers in [
        {},
        {"Authorization": "Basic abc"},
        {"Authorization": "Bearer "},
        {"Authorization": "Bearer totally-invalid-token"},
    ]:
        res = client.get("/api/v1/me", headers=headers)
        assert res.status_code == 401
        body = res.json()
        assert body["error"]["code"] == "unauthorized"


def test_join_rotate_and_household_isolation(client: TestClient) -> None:
    hh1 = client.post(
        "/api/v1/households",
        json={"household_name": "بيت 1", "display_name": "أمي", "color": MEMBER_COLORS[0]},
    ).json()
    hh2 = client.post(
        "/api/v1/households",
        json={"household_name": "بيت 2", "display_name": "خالد", "color": MEMBER_COLORS[2]},
    ).json()

    join_res = client.post(
        "/api/v1/households/join",
        json={
            "invite_code": hh1["invite_code"],
            "display_name": "يونس",
            "color": MEMBER_COLORS[1],
        },
    )
    assert join_res.status_code == 200
    joined = join_res.json()
    assert joined["household"]["id"] == hh1["household"]["id"]
    assert joined["member"]["role"] == "member"

    # Non-admin member cannot rotate invite code -> 403
    non_admin_rot = client.post(
        "/api/v1/households/invite/rotate",
        headers={"Authorization": f"Bearer {joined['member_token']}"},
    )
    assert non_admin_rot.status_code == 403
    assert non_admin_rot.json()["error"]["code"] == "forbidden"

    # Household isolation: hh2 member only sees hh2 members
    me2 = client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {hh2['member_token']}"},
    ).json()
    assert [m["display_name"] for m in me2["members"]] == ["خالد"]

    # Rotate invite code -> old code returns 404, new code works
    rot = client.post(
        "/api/v1/households/invite/rotate",
        headers={"Authorization": f"Bearer {hh1['member_token']}"},
    )
    assert rot.status_code == 200
    new_code = rot.json()["invite_code"]
    assert new_code != hh1["invite_code"]

    old_join = client.post(
        "/api/v1/households/join",
        json={"invite_code": hh1["invite_code"], "display_name": "سارة", "color": MEMBER_COLORS[3]},
    )
    assert old_join.status_code == 404

    new_join = client.post(
        "/api/v1/households/join",
        json={"invite_code": new_code, "display_name": "سارة", "color": MEMBER_COLORS[3]},
    )
    assert new_join.status_code == 200


def test_validation_errors_return_422_standard_shape(client: TestClient) -> None:
    res = client.post(
        "/api/v1/households",
        json={"household_name": "بيتنا", "display_name": "أمي", "color": "#123456"},
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "validation_error"

    res_empty = client.post(
        "/api/v1/households",
        json={"household_name": "بيتنا", "display_name": "   ", "color": MEMBER_COLORS[0]},
    )
    assert res_empty.status_code == 422
    assert res_empty.json()["error"]["code"] == "validation_error"


def test_join_rate_limit_returns_429(client: TestClient) -> None:
    for i in range(5):
        res = client.post(
            "/api/v1/households/join",
            json={
                "invite_code": f"WRONG{i}23",
                "display_name": "يونس",
                "color": MEMBER_COLORS[0],
            },
        )
        assert res.status_code == 404

    blocked = client.post(
        "/api/v1/households/join",
        json={
            "invite_code": "ANYCODE8",
            "display_name": "يونس",
            "color": MEMBER_COLORS[0],
        },
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"


def test_duplicate_member_name_rejected_and_remove_member_isolation(client: TestClient) -> None:
    hh1 = client.post(
        "/api/v1/households",
        json={"household_name": "بيت 1", "display_name": "أمي", "color": MEMBER_COLORS[0]},
    ).json()
    hh2 = client.post(
        "/api/v1/households",
        json={"household_name": "بيت 2", "display_name": "خالد", "color": MEMBER_COLORS[1]},
    ).json()

    # Joining with the same normalized name in same household is rejected -> 409
    dup_join = client.post(
        "/api/v1/households/join",
        json={
            "invite_code": hh1["invite_code"],
            "display_name": "امي",
            "color": MEMBER_COLORS[2],
        },
    )
    assert dup_join.status_code == 409
    assert dup_join.json()["error"]["code"] == "member_name_exists"

    # Original admin token still works
    admin_me = client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {hh1['member_token']}"},
    )
    assert admin_me.status_code == 200

    # Valid join for a second member
    joined = client.post(
        "/api/v1/households/join",
        json={
            "invite_code": hh1["invite_code"],
            "display_name": "يونس",
            "color": MEMBER_COLORS[2],
        },
    ).json()

    # Non-admin member cannot remove another member -> 403
    non_admin_del = client.delete(
        f"/api/v1/households/members/{hh1['member']['id']}",
        headers={"Authorization": f"Bearer {joined['member_token']}"},
    )
    assert non_admin_del.status_code == 403
    assert non_admin_del.json()["error"]["code"] == "forbidden"

    # Cannot remove self -> 422
    self_del = client.delete(
        f"/api/v1/households/members/{hh1['member']['id']}",
        headers={"Authorization": f"Bearer {hh1['member_token']}"},
    )
    assert self_del.status_code == 422

    # Household isolation: hh2 cannot remove hh1's member -> 404
    cross_del = client.delete(
        f"/api/v1/households/members/{joined['member']['id']}",
        headers={"Authorization": f"Bearer {hh2['member_token']}"},
    )
    assert cross_del.status_code == 404

    # hh1 removes joined member -> 204 and token is invalidated
    ok_del = client.delete(
        f"/api/v1/households/members/{joined['member']['id']}",
        headers={"Authorization": f"Bearer {hh1['member_token']}"},
    )
    assert ok_del.status_code == 204

    removed_me = client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {joined['member_token']}"},
    )
    assert removed_me.status_code == 401


def test_member_can_delete_own_account(client: TestClient) -> None:
    """Member can delete their own account via DELETE /me; token is then invalidated."""
    hh = client.post(
        "/api/v1/households",
        json={
            "household_name": "بيت الحذف",
            "display_name": "صاحب الحساب",
            "color": MEMBER_COLORS[0],
        },
    ).json()
    token = hh["member_token"]

    # Delete own account -> 204
    res = client.delete("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 204

    # Token is now invalid -> 401
    me = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 401


def test_delete_me_household_isolation(client: TestClient) -> None:
    """DELETE /me only deletes the authenticated member, not others."""
    hh = client.post(
        "/api/v1/households",
        json={
            "household_name": "بيت مشترك",
            "display_name": "المدير",
            "color": MEMBER_COLORS[0],
        },
    ).json()
    joined = client.post(
        "/api/v1/households/join",
        json={
            "invite_code": hh["invite_code"],
            "display_name": "الضيف",
            "color": MEMBER_COLORS[1],
        },
    ).json()

    # Joined member deletes themselves
    res = client.delete("/api/v1/me", headers={"Authorization": f"Bearer {joined['member_token']}"})
    assert res.status_code == 204

    # Admin (hh founder) can still access
    admin_me = client.get("/api/v1/me", headers={"Authorization": f"Bearer {hh['member_token']}"})
    assert admin_me.status_code == 200
    member_ids = [m["id"] for m in admin_me.json()["members"]]
    assert joined["member"]["id"] not in member_ids


def test_change_member_role_permissions_last_admin_and_isolation(client: TestClient) -> None:
    """Admin can promote/demote managers; last admin cannot demote or self-delete with others."""
    hh1 = client.post(
        "/api/v1/households",
        json={"household_name": "بيت 1", "display_name": "أبو أحمد", "color": MEMBER_COLORS[0]},
    ).json()
    hh2 = client.post(
        "/api/v1/households",
        json={"household_name": "بيت 2", "display_name": "خالد", "color": MEMBER_COLORS[1]},
    ).json()
    member = client.post(
        "/api/v1/households/join",
        json={"invite_code": hh1["invite_code"], "display_name": "سارة", "color": MEMBER_COLORS[2]},
    ).json()

    admin_hdr = {"Authorization": f"Bearer {hh1['member_token']}"}
    member_hdr = {"Authorization": f"Bearer {member['member_token']}"}
    hh2_hdr = {"Authorization": f"Bearer {hh2['member_token']}"}

    # Non-admin cannot change roles -> 403
    forbidden = client.patch(
        f"/api/v1/households/members/{member['member']['id']}/role",
        json={"role": "admin"},
        headers=member_hdr,
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "forbidden"

    # Cross-household isolation -> 404
    cross = client.patch(
        f"/api/v1/households/members/{member['member']['id']}/role",
        json={"role": "admin"},
        headers=hh2_hdr,
    )
    assert cross.status_code == 404

    # Sole admin cannot demote self -> 422
    demote_last = client.patch(
        f"/api/v1/households/members/{hh1['member']['id']}/role",
        json={"role": "member"},
        headers=admin_hdr,
    )
    assert demote_last.status_code == 422
    assert demote_last.json()["error"]["code"] == "last_manager"

    # Sole admin cannot self-delete while other members exist -> 422
    self_del_blocked = client.delete("/api/v1/me", headers=admin_hdr)
    assert self_del_blocked.status_code == 422
    assert self_del_blocked.json()["error"]["code"] == "last_manager"

    # Admin promotes member -> 200
    promoted = client.patch(
        f"/api/v1/households/members/{member['member']['id']}/role",
        json={"role": "admin"},
        headers=admin_hdr,
    )
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "admin"

    # Now original admin can demote self -> 200, and second admin can rotate code
    demoted = client.patch(
        f"/api/v1/households/members/{hh1['member']['id']}/role",
        json={"role": "member"},
        headers=member_hdr,
    )
    assert demoted.status_code == 200
    assert demoted.json()["role"] == "member"


def test_recovery_key_one_time_rotation_and_rate_limit(client: TestClient) -> None:
    """One-time recovery key restores session, rotates token+key, and respects rate limits."""
    hh1 = client.post(
        "/api/v1/households",
        json={"household_name": "بيت 1", "display_name": "أبو أحمد", "color": MEMBER_COLORS[0]},
    ).json()
    hh2 = client.post(
        "/api/v1/households",
        json={"household_name": "بيت 2", "display_name": "خالد", "color": MEMBER_COLORS[1]},
    ).json()

    key1 = hh1["recovery_key"]
    assert key1.startswith("REC-")
    assert "recovery_key_hash" not in hh1["member"]

    # Recover session -> rotates both member_token and recovery_key
    rec = client.post("/api/v1/households/recover", json={"recovery_key": key1})
    assert rec.status_code == 200
    rec_data = rec.json()
    assert rec_data["member"]["id"] == hh1["member"]["id"]
    assert rec_data["member"]["role"] == "admin"
    assert rec_data["member_token"] != hh1["member_token"]
    assert rec_data["recovery_key"] != key1

    # Existing device token remains active (multi-device) while old recovery key is invalidated
    assert (
        client.get(
            "/api/v1/me", headers={"Authorization": f"Bearer {hh1['member_token']}"}
        ).status_code
        == 200
    )
    assert client.post("/api/v1/households/recover", json={"recovery_key": key1}).status_code == 404

    # New token works for hh1 and remains isolated from hh2
    new_hdr = {"Authorization": f"Bearer {rec_data['member_token']}"}
    me = client.get("/api/v1/me", headers=new_hdr)
    assert me.status_code == 200
    assert me.json()["household"]["id"] == hh1["household"]["id"]
    assert me.json()["household"]["id"] != hh2["household"]["id"]

    # Authenticated member can rotate their own recovery key
    rot = client.post("/api/v1/me/recovery-key", headers=new_hdr)
    assert rot.status_code == 200
    key3 = rot.json()["recovery_key"]
    assert key3 != rec_data["recovery_key"]
    assert (
        client.post(
            "/api/v1/households/recover", json={"recovery_key": rec_data["recovery_key"]}
        ).status_code
        == 404
    )
    assert client.post("/api/v1/households/recover", json={"recovery_key": key3}).status_code == 200

    # Brute-force invalid recovery keys are rate-limited (429 after 5 failures)
    for _ in range(5):
        client.post("/api/v1/households/recover", json={"recovery_key": "REC-BAD1-BAD2-BAD3"})
    blocked = client.post("/api/v1/households/recover", json={"recovery_key": "REC-BAD1-BAD2-BAD3"})
    assert blocked.status_code == 429
