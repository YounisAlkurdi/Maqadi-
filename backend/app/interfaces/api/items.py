"""Items endpoints."""

from typing import Annotated, Literal

from fastapi import APIRouter, Header, Query, Response, status

from app.domain.enums import ItemStatus
from app.interfaces.api.deps import AuthDep, ContainerDep
from app.interfaces.schemas import (
    AssignItemRequest,
    ClearBoughtRequest,
    ClearBoughtResponse,
    CreateItemRequest,
    ItemEventListResponse,
    ItemEventOut,
    ItemHistoryResponse,
    ItemOut,
    ListItemsResponse,
    SetStatusRequest,
    SuggestionOut,
    TrashListResponse,
    UpdateItemRequest,
)

router = APIRouter(prefix="/items", tags=["items"])


@router.get("", response_model=ListItemsResponse)
async def list_items(
    auth: AuthDep,
    container: ContainerDep,
    response: Response,
    item_status: Annotated[ItemStatus | None, Query(alias="status")] = None,
    sort: Annotated[Literal["default", "oldest", "newest"], Query()] = "default",
    assignee_filter: Annotated[Literal["all", "mine", "unassigned"], Query(alias="filter")] = "all",
    if_none_match: Annotated[str | None, Header()] = None,
) -> ListItemsResponse | Response:
    member, household = auth
    result = await container.list_items.execute(
        household_id=household.id,
        status=item_status,
        sort=sort,
        assignee_filter=assignee_filter,
        actor_member_id=member.id,
    )

    if if_none_match is not None and if_none_match.strip() == result.etag:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers={"ETag": result.etag})

    response.headers["ETag"] = result.etag
    return ListItemsResponse(items=[ItemOut.from_domain(i) for i in result.items])


@router.post("", response_model=ItemOut, status_code=status.HTTP_201_CREATED)
async def create_item(
    body: CreateItemRequest,
    auth: AuthDep,
    container: ContainerDep,
) -> ItemOut:
    member, household = auth
    item = await container.add_item.execute(
        household_id=household.id,
        member_id=member.id,
        name=body.name,
        quantity_text=body.quantity_text,
        note=body.note,
        category=body.category,
        urgency=body.urgency,
        assigned_to_member_id=body.assigned_to_member_id,
    )
    return ItemOut.from_domain(item)


@router.get("/history", response_model=ItemHistoryResponse)
async def get_item_history(
    auth: AuthDep,
    container: ContainerDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> ItemHistoryResponse:
    _, household = auth
    items = await container.list_recent_bought.execute(household_id=household.id, limit=limit)
    return ItemHistoryResponse(items=[ItemOut.from_domain(i) for i in items])


@router.get("/trash", response_model=TrashListResponse)
async def get_trash(
    auth: AuthDep,
    container: ContainerDep,
) -> TrashListResponse:
    member, household = auth
    items = await container.list_trash.execute(household_id=household.id, actor=member)
    return TrashListResponse(items=[ItemOut.from_domain(i) for i in items])


@router.get("/events", response_model=ItemEventListResponse)
async def get_item_events(
    auth: AuthDep,
    container: ContainerDep,
    item_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> ItemEventListResponse:
    member, household = auth
    events = await container.list_item_events.execute(
        household_id=household.id,
        actor=member,
        item_id=item_id,
        limit=limit,
    )
    return ItemEventListResponse(events=[ItemEventOut.from_domain(e) for e in events])


@router.get("/suggestions", response_model=list[SuggestionOut] | list[str])
async def get_suggestions(
    auth: AuthDep,
    container: ContainerDep,
    q: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[SuggestionOut] | list[str]:
    """Return item name suggestions (structured ?q= search or legacy name list)."""
    _, household = auth
    if q is not None:
        items = await container.get_suggestions.search(
            household_id=household.id, q=q, limit=min(limit, 5)
        )
        return [SuggestionOut.from_domain(i) for i in items]
    return await container.get_suggestions.execute(household_id=household.id, limit=limit)


@router.patch("/{item_id}", response_model=ItemOut)
async def update_item(
    item_id: str,
    body: UpdateItemRequest,
    auth: AuthDep,
    container: ContainerDep,
) -> ItemOut:
    member, household = auth
    fields = body.model_fields_set
    kwargs: dict[str, object] = {}
    if "name" in fields and body.name is not None:
        kwargs["name"] = body.name
    if "quantity_text" in fields:
        kwargs["quantity_text"] = body.quantity_text
    if "note" in fields:
        kwargs["note"] = body.note
    if "category" in fields and body.category is not None:
        kwargs["category"] = body.category
    if "urgency" in fields and body.urgency is not None:
        kwargs["urgency"] = body.urgency
    if "assigned_to_member_id" in fields:
        kwargs["assigned_to_member_id"] = body.assigned_to_member_id

    item = await container.update_item.execute(
        household_id=household.id,
        actor=member,
        item_id=item_id,
        **kwargs,
    )
    return ItemOut.from_domain(item)


@router.post("/{item_id}/status", response_model=ItemOut)
async def set_item_status(
    item_id: str,
    body: SetStatusRequest,
    auth: AuthDep,
    container: ContainerDep,
) -> ItemOut:
    member, household = auth
    item = await container.set_status.execute(
        household_id=household.id,
        item_id=item_id,
        actor=member,
        status=body.status,
    )
    return ItemOut.from_domain(item)


@router.post("/{item_id}/assign", response_model=ItemOut)
async def assign_item(
    item_id: str,
    body: AssignItemRequest,
    auth: AuthDep,
    container: ContainerDep,
) -> ItemOut:
    member, household = auth
    item = await container.assign_item.execute(
        household_id=household.id,
        item_id=item_id,
        actor=member,
        assignee_member_id=body.member_id,
    )
    return ItemOut.from_domain(item)


@router.delete("/{item_id}/assign", response_model=ItemOut)
async def unassign_item(
    item_id: str,
    auth: AuthDep,
    container: ContainerDep,
) -> ItemOut:
    member, household = auth
    item = await container.assign_item.execute(
        household_id=household.id,
        item_id=item_id,
        actor=member,
        assignee_member_id=None,
    )
    return ItemOut.from_domain(item)


@router.delete("/{item_id}", response_model=ItemOut)
async def delete_item(
    item_id: str,
    auth: AuthDep,
    container: ContainerDep,
) -> ItemOut:
    member, household = auth
    item = await container.soft_delete_item.execute(
        household_id=household.id,
        item_id=item_id,
        actor=member,
    )
    return ItemOut.from_domain(item)


@router.post("/{item_id}/restore", response_model=ItemOut)
async def restore_item(
    item_id: str,
    auth: AuthDep,
    container: ContainerDep,
) -> ItemOut:
    member, household = auth
    item = await container.restore_item.execute(
        household_id=household.id,
        item_id=item_id,
        actor=member,
    )
    return ItemOut.from_domain(item)


@router.post("/clear-bought", response_model=ClearBoughtResponse)
async def clear_bought(
    auth: AuthDep,
    container: ContainerDep,
    body: ClearBoughtRequest | None = None,
) -> ClearBoughtResponse:
    member, household = auth
    older_than_hours = body.older_than_hours if body is not None else 0
    count = await container.archive_bought.execute(
        household_id=household.id,
        actor=member,
        older_than_hours=older_than_hours,
    )
    return ClearBoughtResponse(archived_count=count)
