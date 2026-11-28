"""Web Push notification endpoints."""

from fastapi import APIRouter, status

from app.interfaces.api.deps import AuthDep, ContainerDep
from app.interfaces.schemas import (
    PushSubscribeRequest,
    PushSubscribeResponse,
    PushTestResponse,
    PushUnsubscribeRequest,
    PushUnsubscribeResponse,
    PushVapidKeyResponse,
)

router = APIRouter(prefix="/push", tags=["push"])


@router.get("/vapid-public-key", response_model=PushVapidKeyResponse)
async def get_vapid_public_key(container: ContainerDep) -> PushVapidKeyResponse:
    public_key = container.vapid_public_key
    configured = bool(public_key and container.push_notifier.is_configured)
    return PushVapidKeyResponse(
        configured=configured,
        public_key=public_key if configured else None,
    )


@router.post(
    "/subscribe", response_model=PushSubscribeResponse, status_code=status.HTTP_201_CREATED
)
async def subscribe_push(
    body: PushSubscribeRequest,
    auth: AuthDep,
    container: ContainerDep,
) -> PushSubscribeResponse:
    member, household = auth
    await container.subscribe_push.execute(
        household_id=household.id,
        member_id=member.id,
        endpoint=body.endpoint,
        p256dh=body.keys.p256dh,
        auth=body.keys.auth,
    )
    return PushSubscribeResponse(subscribed=True)


@router.delete("/subscribe", response_model=PushUnsubscribeResponse)
async def unsubscribe_push(
    body: PushUnsubscribeRequest,
    auth: AuthDep,
    container: ContainerDep,
) -> PushUnsubscribeResponse:
    member, household = auth
    removed = await container.unsubscribe_push.execute(
        household_id=household.id,
        member_id=member.id,
        endpoint=body.endpoint,
    )
    return PushUnsubscribeResponse(unsubscribed=removed)


@router.post("/test", response_model=PushTestResponse)
async def send_test_push(
    auth: AuthDep,
    container: ContainerDep,
) -> PushTestResponse:
    member, household = auth
    sent = await container.notify_household.execute(
        household_id=household.id,
        title="إشعار تجريبي من مقاضي",
        body=f"مرحباً {member.display_name}، الإشعارات تعمل بنجاح!",
        url="/list.html",
        exclude_member_id=None,
    )
    return PushTestResponse(sent_count=sent)
