"""Integration tests for items API routes, ETag, sorting, and household isolation."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.domain.enums import MEMBER_COLORS
from app.main import create_app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_items_api.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file}")
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()


def _create_household(client: TestClient, name: str, member_name: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/households",
        json={"household_name": name, "display_name": member_name, "color": MEMBER_COLORS[0]},
    )
    assert res.status_code == 201
    data = res.json()
    return {
        "token": data["member_token"],
        "member_id": data["member"]["id"],
        "household_id": data["household"]["id"],
    }


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_items_crud_sorting_etag_and_clear_bought(client: TestClient) -> None:
    hh = _create_household(client, "بيت أبو أحمد", "أمي")
    headers = _auth(hh["token"])

    # Create normal and urgent items
    r1 = client.post(
        "/api/v1/items",
        json={"name": "خبز", "quantity_text": "خبزتين", "category": "bakery"},
        headers=headers,
    )
    assert r1.status_code == 201
    bread = r1.json()
    assert bread["requested_by_member_id"] == hh["member_id"]

    r2 = client.post(
        "/api/v1/items",
        json={"name": "بيض", "category": "dairy_eggs", "urgency": "urgent"},
        headers=headers,
    )
    assert r2.status_code == 201
    eggs = r2.json()

    # Duplicate open item -> 409 with existing_item_id
    dup = client.post("/api/v1/items", json={"name": "خبز"}, headers=headers)
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "duplicate_item"
    assert dup.json()["error"]["existing_item_id"] == bread["id"]

    # List items: urgent first, then created_at ascending
    list_res = client.get("/api/v1/items", headers=headers)
    assert list_res.status_code == 200
    etag = list_res.headers["ETag"]
    items = list_res.json()["items"]
    assert [i["id"] for i in items] == [eggs["id"], bread["id"]]

    # ETag 304 Not Modified
    not_mod = client.get("/api/v1/items", headers={**headers, "If-None-Match": etag})
    assert not_mod.status_code == 304

    # PATCH item
    patch_res = client.patch(
        f"/api/v1/items/{bread['id']}",
        json={"quantity_text": "3 أرغفة", "note": "من المخبز"},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["quantity_text"] == "3 أرغفة"
    assert patch_res.json()["note"] == "من المخبز"

    # Mark eggs as bought -> moves to end
    bought_res = client.post(
        f"/api/v1/items/{eggs['id']}/status",
        json={"status": "bought"},
        headers=headers,
    )
    assert bought_res.status_code == 200
    assert bought_res.json()["bought_by_member_id"] == hh["member_id"]
    assert bought_res.json()["bought_at"] is not None

    # Invalid transition bought -> cancelled returns 422
    bad_trans = client.post(
        f"/api/v1/items/{eggs['id']}/status",
        json={"status": "cancelled"},
        headers=headers,
    )
    assert bad_trans.status_code == 422
    assert bad_trans.json()["error"]["code"] == "invalid_transition"

    # Clear bought (soft archive)
    clear_res = client.post("/api/v1/items/clear-bought", headers=headers)
    assert clear_res.status_code == 200
    assert clear_res.json()["archived_count"] == 1

    # Archived item is excluded from GET /items
    after_clear = client.get("/api/v1/items", headers=headers).json()["items"]
    assert [i["id"] for i in after_clear] == [bread["id"]]


def test_items_cross_household_isolation(client: TestClient) -> None:
    hh1 = _create_household(client, "بيت 1", "أمي")
    hh2 = _create_household(client, "بيت 2", "خالد")

    created = client.post(
        "/api/v1/items",
        json={"name": "بندورة"},
        headers=_auth(hh1["token"]),
    ).json()

    # hh2 cannot see hh1's items
    hh2_list = client.get("/api/v1/items", headers=_auth(hh2["token"])).json()["items"]
    assert hh2_list == []

    # hh2 cannot PATCH or change status of hh1's item -> 404 (not 403)
    patch_other = client.patch(
        f"/api/v1/items/{created['id']}",
        json={"name": "خيار"},
        headers=_auth(hh2["token"]),
    )
    assert patch_other.status_code == 404

    status_other = client.post(
        f"/api/v1/items/{created['id']}/status",
        json={"status": "bought"},
        headers=_auth(hh2["token"]),
    )
    assert status_other.status_code == 404


def test_items_history_and_household_isolation(client: TestClient) -> None:
    hh1 = _create_household(client, "بيت 1", "أمي")
    hh2 = _create_household(client, "بيت 2", "خالد")

    # Create two items in hh1: mark one bought, keep one open
    bought_item = client.post(
        "/api/v1/items",
        json={"name": "حليب", "category": "dairy_eggs"},
        headers=_auth(hh1["token"]),
    ).json()
    client.post(
        f"/api/v1/items/{bought_item['id']}/status",
        json={"status": "bought"},
        headers=_auth(hh1["token"]),
    )
    client.post(
        "/api/v1/items",
        json={"name": "خبز", "category": "bakery"},
        headers=_auth(hh1["token"]),
    )

    # Archive bought item -> should still appear in history
    client.post("/api/v1/items/clear-bought", headers=_auth(hh1["token"]))

    hist_res = client.get("/api/v1/items/history?limit=50", headers=_auth(hh1["token"]))
    assert hist_res.status_code == 200
    hist_items = hist_res.json()["items"]
    assert [i["id"] for i in hist_items] == [bought_item["id"]]

    # hh2 must not see hh1's history
    hh2_hist = client.get("/api/v1/items/history?limit=50", headers=_auth(hh2["token"]))
    assert hh2_hist.status_code == 200
    assert hh2_hist.json()["items"] == []


def test_suggestions_new_household_returns_defaults(client: TestClient) -> None:
    """New household with no history gets default Arabic suggestions."""
    hh = _create_household(client, "بيت جديد", "أحمد")

    res = client.get("/api/v1/items/suggestions", headers=_auth(hh["token"]))
    assert res.status_code == 200
    suggestions = res.json()
    assert isinstance(suggestions, list)
    assert len(suggestions) > 0
    assert "حليب" in suggestions


def test_suggestions_ordered_by_frequency(client: TestClient) -> None:
    """Suggestions from history are ordered by purchase frequency."""
    hh = _create_household(client, "بيت الاقتراح", "سارة")
    token = hh["token"]

    def buy(name: str) -> None:
        item = client.post(
            "/api/v1/items",
            json={"name": name, "category": "other"},
            headers=_auth(token),
        ).json()
        client.post(
            f"/api/v1/items/{item['id']}/status",
            json={"status": "bought"},
            headers=_auth(token),
        )

    buy("أرز")
    buy("أرز")
    buy("زيت")

    res = client.get("/api/v1/items/suggestions", headers=_auth(token))
    assert res.status_code == 200
    suggestions = res.json()
    assert "أرز" in suggestions
    assert "زيت" in suggestions
    assert suggestions.index("أرز") < suggestions.index("زيت")


def test_suggestions_household_isolation(client: TestClient) -> None:
    """Each household sees only its own suggestions."""
    hh1 = _create_household(client, "بيت 1", "خالد")
    hh2 = _create_household(client, "بيت 2", "نورة")

    item = client.post(
        "/api/v1/items",
        json={"name": "كاتشب فريد", "category": "other"},
        headers=_auth(hh1["token"]),
    ).json()
    client.post(
        f"/api/v1/items/{item['id']}/status",
        json={"status": "bought"},
        headers=_auth(hh1["token"]),
    )

    res = client.get("/api/v1/items/suggestions", headers=_auth(hh2["token"]))
    assert res.status_code == 200
    assert "كاتشب فريد" not in res.json()


def test_suggestions_limit_param(client: TestClient) -> None:
    """limit query param is respected."""
    hh = _create_household(client, "بيت الحد", "ليلى")

    res = client.get("/api/v1/items/suggestions?limit=5", headers=_auth(hh["token"]))
    assert res.status_code == 200
    assert len(res.json()) <= 5


def test_f17_item_permissions_403_for_non_admin_members(client: TestClient) -> None:
    """Non-admin members cannot edit/cancel others' items, undo others' buys, or clear bought."""
    hh = client.post(
        "/api/v1/households",
        json={
            "household_name": "بيت الصلاحيات",
            "display_name": "المدير",
            "color": MEMBER_COLORS[0],
        },
    ).json()
    m1 = client.post(
        "/api/v1/households/join",
        json={"invite_code": hh["invite_code"], "display_name": "سارة", "color": MEMBER_COLORS[1]},
    ).json()
    m2 = client.post(
        "/api/v1/households/join",
        json={"invite_code": hh["invite_code"], "display_name": "عمر", "color": MEMBER_COLORS[2]},
    ).json()

    admin_hdr = _auth(hh["member_token"])
    m1_hdr = _auth(m1["member_token"])
    m2_hdr = _auth(m2["member_token"])

    # m1 creates an item
    item = client.post("/api/v1/items", json={"name": "تفاح"}, headers=m1_hdr).json()

    # m2 cannot edit m1's item -> 403
    res_edit_other = client.patch(
        f"/api/v1/items/{item['id']}",
        json={"quantity_text": "كيلو"},
        headers=m2_hdr,
    )
    assert res_edit_other.status_code == 403

    # m2 cannot cancel m1's item -> 403
    res_cancel_other = client.post(
        f"/api/v1/items/{item['id']}/status",
        json={"status": "cancelled"},
        headers=m2_hdr,
    )
    assert res_cancel_other.status_code == 403

    # m1 can edit own open item -> 200
    assert (
        client.patch(
            f"/api/v1/items/{item['id']}",
            json={"quantity_text": "2 كيلو"},
            headers=m1_hdr,
        ).status_code
        == 200
    )

    # m2 marks m1's item as bought -> 200
    assert (
        client.post(
            f"/api/v1/items/{item['id']}/status",
            json={"status": "bought"},
            headers=m2_hdr,
        ).status_code
        == 200
    )

    # m1 cannot undo m2's buy -> 403
    assert (
        client.post(
            f"/api/v1/items/{item['id']}/status",
            json={"status": "open"},
            headers=m1_hdr,
        ).status_code
        == 403
    )

    # m1 cannot clear bought -> 403
    assert client.post("/api/v1/items/clear-bought", headers=m1_hdr).status_code == 403

    # Admin can undo m2's buy -> 200, re-buy, and clear bought -> 200
    assert (
        client.post(
            f"/api/v1/items/{item['id']}/status",
            json={"status": "open"},
            headers=admin_hdr,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/items/{item['id']}/status",
            json={"status": "bought"},
            headers=admin_hdr,
        ).status_code
        == 200
    )
    assert client.post("/api/v1/items/clear-bought", headers=admin_hdr).status_code == 200


def test_f18_item_note_validation_422(client: TestClient) -> None:
    """Creating or updating an item with note > 200 chars returns 422."""
    hh = _create_household(client, "بيت الملاحظات", "أبو أحمد")
    hdr = _auth(hh["token"])

    too_long = client.post(
        "/api/v1/items",
        json={"name": "لبن", "note": "س" * 201},
        headers=hdr,
    )
    assert too_long.status_code == 422
    assert too_long.json()["error"]["code"] == "note_too_long"

    created = client.post(
        "/api/v1/items",
        json={"name": "لبن", "note": "  المراعي كامل الدسم  "},
        headers=hdr,
    )
    assert created.status_code == 201
    item = created.json()
    assert item["note"] == "المراعي كامل الدسم"

    bad_patch = client.patch(
        f"/api/v1/items/{item['id']}",
        json={"note": "ص" * 201},
        headers=hdr,
    )
    assert bad_patch.status_code == 422

    ok_patch = client.patch(
        f"/api/v1/items/{item['id']}",
        json={"note": "قليل الدسم"},
        headers=hdr,
    )
    assert ok_patch.status_code == 200
    assert ok_patch.json()["note"] == "قليل الدسم"


def test_f19_sort_oldest_newest_and_undo_clears_bought(client: TestClient) -> None:
    """Sort modes oldest/newest work and undoing bought clears server bought_at/bought_by."""
    hh = _create_household(client, "بيت التوقيت", "أبو أحمد")
    hdr = _auth(hh["token"])

    i1 = client.post("/api/v1/items", json={"name": "أول", "urgency": "normal"}, headers=hdr).json()
    i2 = client.post(
        "/api/v1/items", json={"name": "ثاني", "urgency": "urgent"}, headers=hdr
    ).json()

    oldest = client.get("/api/v1/items?sort=oldest", headers=hdr).json()["items"]
    newest = client.get("/api/v1/items?sort=newest", headers=hdr).json()["items"]
    assert [i["id"] for i in oldest] == [i1["id"], i2["id"]]
    assert [i["id"] for i in newest] == [i2["id"], i1["id"]]

    bought = client.post(
        f"/api/v1/items/{i1['id']}/status",
        json={"status": "bought"},
        headers=hdr,
    ).json()
    assert bought["bought_at"] is not None
    assert bought["bought_by_member_id"] == hh["member_id"]

    undone = client.post(
        f"/api/v1/items/{i1['id']}/status",
        json={"status": "open"},
        headers=hdr,
    ).json()
    assert undone["bought_at"] is None
    assert undone["bought_by_member_id"] is None


def test_f19_paste_requested_by_vs_added_by_permissions(client: TestClient) -> None:
    """Permissions use added_by while display uses requested_by."""
    hh = client.post(
        "/api/v1/households",
        json={"household_name": "بيت الأوقات", "display_name": "المدير", "color": MEMBER_COLORS[0]},
    ).json()
    sara = client.post(
        "/api/v1/households/join",
        json={"invite_code": hh["invite_code"], "display_name": "سارة", "color": MEMBER_COLORS[1]},
    ).json()
    mom = client.post(
        "/api/v1/households/join",
        json={"invite_code": hh["invite_code"], "display_name": "أمي", "color": MEMBER_COLORS[2]},
    ).json()

    sara_hdr = _auth(sara["member_token"])
    mom_hdr = _auth(mom["member_token"])

    confirmed = client.post(
        "/api/v1/paste/confirm",
        headers=sara_hdr,
        json={"items": [{"name": "لبن", "requested_by": "أمي", "category": "dairy_eggs"}]},
    ).json()
    item = confirmed["items"][0]
    assert item["requested_by_member_id"] == mom["member"]["id"]
    assert item["added_by_member_id"] == sara["member"]["id"]

    # Added_by (sara) can edit; requested_by-only (mom) cannot -> 403
    assert (
        client.patch(
            f"/api/v1/items/{item['id']}", json={"note": "طازج"}, headers=sara_hdr
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/items/{item['id']}", json={"note": "تعديل"}, headers=mom_hdr
        ).status_code
        == 403
    )
