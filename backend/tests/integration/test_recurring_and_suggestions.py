"""Integration tests for F22 recurring templates and F23 history suggestions."""

import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.domain.enums import MEMBER_COLORS
from app.domain.normalize import normalize_ar
from app.domain.recurring import today_amman
from app.infrastructure.models import ItemORM
from app.main import create_app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_recurring_suggestions.db"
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


def test_f22_recurring_due_apply_skip_open_and_isolation(client: TestClient) -> None:
    hh_a = _create_hh(client, "بيت أ", "أبو أحمد")
    m_a = _join_hh(client, hh_a["household"]["invite_code"], "سارة")
    hh_b = _create_hh(client, "بيت ب", "أبو خالد")

    a_admin_hdr = {"Authorization": f"Bearer {hh_a['member_token']}"}
    a_member_hdr = {"Authorization": f"Bearer {m_a['member_token']}"}
    b_admin_hdr = {"Authorization": f"Bearer {hh_b['member_token']}"}

    today_wd = today_amman(datetime.now(UTC)).weekday()
    t1 = client.post(
        "/api/v1/recurring",
        headers=a_admin_hdr,
        json={
            "name": "حليب",
            "quantity_text": "2 لتر",
            "note": "كامل الدسم",
            "category": "dairy_eggs",
            "cadence": "weekly",
            "day_of_week": today_wd,
        },
    )
    assert t1.status_code == 201
    t1_id = t1.json()["id"]

    t2 = client.post(
        "/api/v1/recurring",
        headers=a_admin_hdr,
        json={
            "name": "خبز",
            "category": "bakery",
            "cadence": "weekly",
            "day_of_week": today_wd,
        },
    )
    assert t2.status_code == 201

    # Add "خبز" manually so it's already open -> due should skip "خبز" and return only "حليب"
    client.post("/api/v1/items", headers=a_admin_hdr, json={"name": "خبز"}).raise_for_status()
    due = client.get("/api/v1/recurring/due", headers=a_member_hdr)
    assert due.status_code == 200
    assert [t["id"] for t in due.json()["templates"]] == [t1_id]

    # Confirming member becomes added_by_member_id
    applied = client.post(
        "/api/v1/recurring/apply",
        headers=a_member_hdr,
        json={"template_ids": [t1_id]},
    )
    assert applied.status_code == 200
    assert len(applied.json()["items"]) == 1
    created_item = applied.json()["items"][0]
    assert created_item["name"] == "حليب"
    assert created_item["quantity_text"] == "2 لتر"
    assert created_item["note"] == "كامل الدسم"
    assert created_item["added_by_member_id"] == m_a["member"]["id"]

    # After applying today, due list is empty
    assert client.get("/api/v1/recurring/due", headers=a_member_hdr).json()["templates"] == []

    # Household isolation: hh_b cannot list/update/delete hh_a's template
    assert client.get("/api/v1/recurring", headers=b_admin_hdr).json()["templates"] == []
    assert (
        client.patch(
            f"/api/v1/recurring/{t1_id}", headers=b_admin_hdr, json={"active": False}
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/recurring/{t1_id}", headers=b_admin_hdr).status_code == 404


def test_f23_suggestions_arabic_normalization_ranking_deleted_and_isolation(
    client: TestClient,
) -> None:
    hh_a = _create_hh(client, "بيت أ", "أبو أحمد")
    hh_b = _create_hh(client, "بيت ب", "أبو خالد")

    a_hdr = {"Authorization": f"Bearer {hh_a['member_token']}"}
    b_hdr = {"Authorization": f"Bearer {hh_b['member_token']}"}

    # Buy "بندورة بلدية" twice, "بندورة كرزية" once, and delete "بندورة محذوفة"
    for qty in ("1 كيلو", "2 كيلو"):
        item = client.post(
            "/api/v1/items",
            headers=a_hdr,
            json={
                "name": "بندورة بلدية",
                "quantity_text": qty,
                "note": "طازجة",
                "category": "produce",
            },
        ).json()
        client.post(
            f"/api/v1/items/{item['id']}/status", headers=a_hdr, json={"status": "bought"}
        ).raise_for_status()

    cherry = client.post(
        "/api/v1/items",
        headers=a_hdr,
        json={"name": "بندورة كرزية", "category": "produce"},
    ).json()
    client.post(
        f"/api/v1/items/{cherry['id']}/status", headers=a_hdr, json={"status": "bought"}
    ).raise_for_status()

    deleted = client.post(
        "/api/v1/items",
        headers=a_hdr,
        json={"name": "بندورة محذوفة", "category": "produce"},
    ).json()
    client.delete(f"/api/v1/items/{deleted['id']}", headers=a_hdr).raise_for_status()

    # Search with "بندوره" (ة -> ه normalization)
    res = client.get("/api/v1/items/suggestions?q=بندوره", headers=a_hdr)
    assert res.status_code == 200
    data = res.json()
    assert [s["name"] for s in data] == ["بندورة بلدية", "بندورة كرزية"]
    assert data[0]["category"] == "produce"
    assert data[0]["quantity_text"] == "2 كيلو"
    assert data[0]["note"] == "طازجة"

    # Household isolation: hh_b sees nothing from hh_a
    assert client.get("/api/v1/items/suggestions?q=بندوره", headers=b_hdr).json() == []


@pytest.mark.asyncio
async def test_f23_suggestions_under_100ms_on_5000_items(client: TestClient) -> None:
    hh = _create_hh(client, "بيت كبير", "أبو أحمد")
    hdr = {"Authorization": f"Bearer {hh['member_token']}"}
    hh_id = hh["household"]["id"]

    engine = client.app.state.db_engine  # type: ignore[union-attr]
    now = datetime.now(UTC)
    rows = [
        ItemORM(
            id=str(uuid.uuid4()),
            household_id=hh_id,
            name=f"غرض رقم {i}",
            name_normalized=normalize_ar(f"غرض رقم {i}"),
            quantity_text=None,
            note=None,
            category="other",
            status="bought",
            urgency="normal",
            requested_by_member_id=hh["member"]["id"],
            added_by_member_id=hh["member"]["id"],
            bought_by_member_id=hh["member"]["id"],
            source="manual",
            created_at=now,
            updated_at=now,
            bought_at=now,
        )
        for i in range(5000)
    ]
    from sqlalchemy.ext.asyncio import async_sessionmaker

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        session.add_all(rows)
        await session.commit()

    # Warm once, then measure query latency
    client.get("/api/v1/items/suggestions?q=غرض", headers=hdr).raise_for_status()
    t0 = time.perf_counter()
    res = client.get("/api/v1/items/suggestions?q=غرض", headers=hdr)
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert res.status_code == 200
    assert len(res.json()) == 5
    assert elapsed_ms < 100, f"Suggestions query took {elapsed_ms:.1f}ms (>= 100ms)"
