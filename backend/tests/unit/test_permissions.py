"""Unit tests covering every cell of the Release 2 permission matrix in domain/permissions.py."""

from datetime import UTC, datetime

from app.domain.entities import Item, Member
from app.domain.enums import Category, ItemSource, ItemStatus, MemberRole, Urgency
from app.domain.permissions import Action, can


def _member(member_id: str, role: MemberRole) -> Member:
    return Member(
        id=member_id,
        household_id="hh-1",
        display_name=member_id,
        color="#2A7F85",
        token_hash=f"hash-{member_id}",
        created_at=datetime(2026, 12, 1, 10, 0, tzinfo=UTC),
        role=role,
    )


def _item(
    *,
    requested_by: str = "m-1",
    bought_by: str | None = None,
    status: ItemStatus = ItemStatus.OPEN,
) -> Item:
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    return Item(
        id="item-1",
        household_id="hh-1",
        name="حليب",
        name_normalized="حليب",
        quantity_text=None,
        note=None,
        category=Category.DAIRY_EGGS,
        status=status,
        urgency=Urgency.NORMAL,
        requested_by_member_id=requested_by,
        bought_by_member_id=bought_by,
        source=ItemSource.MANUAL,
        created_at=now,
        updated_at=now,
    )


def test_admin_can_perform_every_action() -> None:
    admin = _member("admin-1", MemberRole.ADMIN)
    other_item = _item(requested_by="m-2", bought_by="m-3", status=ItemStatus.BOUGHT)
    for action in Action:
        assert can(admin, action, other_item, owner_id="m-2", assigner_id="m-2", assignee_id="m-3")


def test_member_general_actions() -> None:
    member = _member("m-1", MemberRole.MEMBER)
    assert can(member, Action.ADD_ITEM)
    assert can(member, Action.PASTE_IMPORT)
    assert can(member, Action.MARK_BOUGHT, _item(requested_by="m-2"))
    assert can(member, Action.ASSIGN_ITEM, _item(requested_by="m-2"))
    assert can(member, Action.MANAGE_RECURRING)
    assert can(member, Action.ADD_COMMENT, _item(requested_by="m-2"))


def test_member_admin_only_actions_denied() -> None:
    member = _member("m-1", MemberRole.MEMBER)
    assert not can(member, Action.CLEAR_BOUGHT)
    assert not can(member, Action.VIEW_TRASH_HISTORY)
    assert not can(member, Action.MANAGE_HOUSEHOLD)


def test_member_edit_and_delete_item_ownership_and_open_status() -> None:
    member = _member("m-1", MemberRole.MEMBER)
    own_open = _item(requested_by="m-1", status=ItemStatus.OPEN)
    own_bought = _item(requested_by="m-1", bought_by="m-1", status=ItemStatus.BOUGHT)
    other_open = _item(requested_by="m-2", status=ItemStatus.OPEN)

    assert can(member, Action.EDIT_ITEM, own_open)
    assert not can(member, Action.EDIT_ITEM, own_bought)
    assert not can(member, Action.EDIT_ITEM, other_open)

    assert can(member, Action.DELETE_ITEM, own_open)
    assert not can(member, Action.DELETE_ITEM, own_bought)
    assert not can(member, Action.DELETE_ITEM, other_open)


def test_member_undo_bought_and_cancel_ownership() -> None:
    member = _member("m-1", MemberRole.MEMBER)
    bought_by_self = _item(requested_by="m-2", bought_by="m-1", status=ItemStatus.BOUGHT)
    bought_by_other = _item(requested_by="m-1", bought_by="m-2", status=ItemStatus.BOUGHT)

    assert can(member, Action.UNDO_BOUGHT, bought_by_self)
    assert not can(member, Action.UNDO_BOUGHT, bought_by_other)

    assert can(member, Action.CANCEL_ITEM, _item(requested_by="m-1"))
    assert not can(member, Action.CANCEL_ITEM, _item(requested_by="m-2"))


def test_member_unassign_and_delete_comment_ownership() -> None:
    member = _member("m-1", MemberRole.MEMBER)
    assert can(member, Action.UNASSIGN_ITEM, assigner_id="m-1", assignee_id="m-2")
    assert can(member, Action.UNASSIGN_ITEM, assigner_id="m-2", assignee_id="m-1")
    assert not can(member, Action.UNASSIGN_ITEM, assigner_id="m-2", assignee_id="m-3")

    # Self-assign allowed on any item; assigning to another requires creator or admin.
    assert can(member, Action.ASSIGN_ITEM, _item(requested_by="m-2"), assignee_id="m-1")
    assert can(member, Action.ASSIGN_ITEM, _item(requested_by="m-1"), assignee_id="m-2")
    assert not can(member, Action.ASSIGN_ITEM, _item(requested_by="m-2"), assignee_id="m-3")

    assert can(member, Action.DELETE_COMMENT, owner_id="m-1")
    assert not can(member, Action.DELETE_COMMENT, owner_id="m-2")
