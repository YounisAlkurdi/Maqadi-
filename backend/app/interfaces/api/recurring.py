"""Recurring item template endpoints."""

from fastapi import APIRouter, Response, status

from app.interfaces.api.deps import AuthDep, ContainerDep
from app.interfaces.schemas import (
    ApplyRecurringRequest,
    ApplyRecurringResponse,
    CreateRecurringRequest,
    ItemOut,
    RecurringListResponse,
    RecurringTemplateOut,
    UpdateRecurringRequest,
)

router = APIRouter(prefix="/recurring", tags=["recurring"])


@router.get("", response_model=RecurringListResponse)
async def list_recurring(auth: AuthDep, container: ContainerDep) -> RecurringListResponse:
    _, household = auth
    templates = await container.list_recurring.execute(household_id=household.id)
    return RecurringListResponse(templates=[RecurringTemplateOut.from_domain(t) for t in templates])


@router.post("", response_model=RecurringTemplateOut, status_code=status.HTTP_201_CREATED)
async def create_recurring(
    body: CreateRecurringRequest,
    auth: AuthDep,
    container: ContainerDep,
) -> RecurringTemplateOut:
    member, household = auth
    tpl = await container.create_recurring.execute(
        household_id=household.id,
        actor=member,
        name=body.name,
        quantity_text=body.quantity_text,
        note=body.note,
        category=body.category,
        cadence=body.cadence,
        day_of_week=body.day_of_week,
        day_of_month=body.day_of_month,
    )
    return RecurringTemplateOut.from_domain(tpl)


@router.get("/due", response_model=RecurringListResponse)
async def list_due_recurring(auth: AuthDep, container: ContainerDep) -> RecurringListResponse:
    _, household = auth
    templates = await container.list_due_recurring.execute(household_id=household.id)
    return RecurringListResponse(templates=[RecurringTemplateOut.from_domain(t) for t in templates])


@router.post("/apply", response_model=ApplyRecurringResponse)
async def apply_recurring(
    body: ApplyRecurringRequest,
    auth: AuthDep,
    container: ContainerDep,
) -> ApplyRecurringResponse:
    member, household = auth
    items = await container.apply_recurring.execute(
        household_id=household.id,
        actor=member,
        template_ids=body.template_ids,
    )
    return ApplyRecurringResponse(items=[ItemOut.from_domain(i) for i in items])


@router.patch("/{template_id}", response_model=RecurringTemplateOut)
async def update_recurring(
    template_id: str,
    body: UpdateRecurringRequest,
    auth: AuthDep,
    container: ContainerDep,
) -> RecurringTemplateOut:
    member, household = auth
    fields = body.model_fields_set
    kwargs: dict[str, object] = {}
    for key in (
        "name",
        "quantity_text",
        "note",
        "category",
        "cadence",
        "day_of_week",
        "day_of_month",
        "active",
    ):
        if key in fields:
            val = getattr(body, key)
            if key in ("name", "category", "cadence", "active") and val is None:
                continue
            kwargs[key] = val

    tpl = await container.update_recurring.execute(
        household_id=household.id,
        actor=member,
        template_id=template_id,
        **kwargs,
    )
    return RecurringTemplateOut.from_domain(tpl)


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_recurring(
    template_id: str,
    auth: AuthDep,
    container: ContainerDep,
) -> Response:
    member, household = auth
    await container.delete_recurring.execute(
        household_id=household.id,
        actor=member,
        template_id=template_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
