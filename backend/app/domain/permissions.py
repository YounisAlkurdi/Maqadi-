"""Pure domain authorization matrix for Maqadi (stdlib + domain only)."""

from enum import StrEnum

from app.domain.entities import Item, Member
from app.domain.enums import ItemStatus, MemberRole


class Action(StrEnum):
    """Domain actions subject to role and ownership checks."""

    ADD_ITEM = "add_item"
    PASTE_IMPORT = "paste_import"
    EDIT_ITEM = "edit_item"
    DELETE_ITEM = "delete_item"
    MARK_BOUGHT = "mark_bought"
    UNDO_BOUGHT = "undo_bought"
    CANCEL_ITEM = "cancel_item"
    ASSIGN_ITEM = "assign_item"
    UNASSIGN_ITEM = "unassign_item"
    CLEAR_BOUGHT = "clear_bought"
    MANAGE_RECURRING = "manage_recurring"
    VIEW_TRASH_HISTORY = "view_trash_history"
    MANAGE_HOUSEHOLD = "manage_household"
    ADD_COMMENT = "add_comment"
    DELETE_COMMENT = "delete_comment"


def _item_creator_id(item: Item | None) -> str | None:
    if item is None:
        return None
    added_by = getattr(item, "added_by_member_id", None)
    return added_by if added_by is not None else item.requested_by_member_id


def can(
    actor: Member,
    action: Action,
    item: Item | None = None,
    *,
    owner_id: str | None = None,
    assigner_id: str | None = None,
    assignee_id: str | None = None,
) -> bool:
    """Return True if `actor` is authorized to perform `action`."""
    if actor.role == MemberRole.ADMIN:
        return True

    if action in (
        Action.ADD_ITEM,
        Action.PASTE_IMPORT,
        Action.MARK_BOUGHT,
        Action.MANAGE_RECURRING,
        Action.ADD_COMMENT,
    ):
        return True

    if action == Action.ASSIGN_ITEM:
        if assignee_id is None or assignee_id == actor.id or item is None:
            return True
        return _item_creator_id(item) == actor.id

    if action in (Action.CLEAR_BOUGHT, Action.VIEW_TRASH_HISTORY, Action.MANAGE_HOUSEHOLD):
        return False

    if action in (Action.EDIT_ITEM, Action.DELETE_ITEM):
        if item is None or item.status != ItemStatus.OPEN:
            return False
        return _item_creator_id(item) == actor.id

    if action == Action.UNDO_BOUGHT:
        if item is None:
            return False
        return item.bought_by_member_id == actor.id

    if action == Action.CANCEL_ITEM:
        if item is None:
            return False
        return _item_creator_id(item) == actor.id

    if action == Action.UNASSIGN_ITEM:
        effective_assignee = (
            assignee_id if assignee_id is not None else getattr(item, "assigned_to_member_id", None)
        )
        return actor.id in (assigner_id, effective_assignee)

    if action == Action.DELETE_COMMENT:
        return owner_id is not None and owner_id == actor.id

    return False
