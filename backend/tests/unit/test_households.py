"""Unit tests for household use cases and join rate limiting."""

import pytest

from app.application.households import (
    INVITE_CODE_ALPHABET,
    CreateHousehold,
    GetMe,
    JoinHousehold,
    RemoveMember,
    RotateInviteCode,
    hash_token,
)
from app.domain.enums import MEMBER_COLORS, MemberRole
from app.domain.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitedError,
    ValidationError,
)
from app.infrastructure.rate_limit import InMemoryRateLimiter
from tests.unit.fakes import FakeClock, FakeEventBus, FakeHouseholdRepo, FakeMemberRepo


async def test_create_household_stores_hashed_token_and_unambiguous_code() -> None:
    hh_repo = FakeHouseholdRepo()
    mem_repo = FakeMemberRepo()
    clock = FakeClock()
    use_case = CreateHousehold(hh_repo, mem_repo, clock)

    res = await use_case.execute(
        household_name="  بيت أبو أحمد  ",
        display_name="  أمي  ",
        color=MEMBER_COLORS[0],
    )

    assert res.household.name == "بيت أبو أحمد"
    assert res.member.display_name == "أمي"
    assert res.member.role == MemberRole.ADMIN
    assert len(res.invite_code) == 8
    assert all(ch in INVITE_CODE_ALPHABET for ch in res.invite_code)
    assert res.member.token_hash == hash_token(res.member_token)
    assert res.member.token_hash != res.member_token


async def test_create_household_validates_color_and_display_name() -> None:
    use_case = CreateHousehold(FakeHouseholdRepo(), FakeMemberRepo(), FakeClock())

    with pytest.raises(ValidationError):
        await use_case.execute(household_name="بيتنا", display_name="   ", color=MEMBER_COLORS[0])

    with pytest.raises(ValidationError):
        await use_case.execute(
            household_name="بيتنا", display_name="أ" * 31, color=MEMBER_COLORS[0]
        )

    with pytest.raises(ValidationError):
        await use_case.execute(household_name="بيتنا", display_name="أمي", color="#000000")


async def test_join_household_normalizes_code_and_publishes_event() -> None:
    hh_repo = FakeHouseholdRepo()
    mem_repo = FakeMemberRepo()
    clock = FakeClock()
    limiter = InMemoryRateLimiter(clock)
    bus = FakeEventBus()

    created = await CreateHousehold(hh_repo, mem_repo, clock).execute(
        household_name="بيت أبو أحمد",
        display_name="أمي",
        color=MEMBER_COLORS[0],
    )
    dashed_code = f"{created.invite_code[:4].lower()}-{created.invite_code[4:].lower()}"

    joined = await JoinHousehold(hh_repo, mem_repo, limiter, clock, bus).execute(
        invite_code=dashed_code,
        display_name="يونس",
        color=MEMBER_COLORS[1],
        client_ip="10.0.0.1",
    )

    assert joined.household.id == created.household.id
    assert joined.member.display_name == "يونس"
    assert joined.member.role == MemberRole.MEMBER
    assert len(bus.events) == 1
    assert bus.events[0][1] == "member.joined"

    me = await GetMe(mem_repo).execute(member=joined.member, household=joined.household)
    assert len(me.members) == 2


async def test_join_throttling_per_ip_and_per_code_expires_after_15_minutes() -> None:
    hh_repo = FakeHouseholdRepo()
    mem_repo = FakeMemberRepo()
    clock = FakeClock()
    limiter = InMemoryRateLimiter(clock, max_failures=5, lock_seconds=900)

    created = await CreateHousehold(hh_repo, mem_repo, clock).execute(
        household_name="بيت أبو أحمد",
        display_name="أمي",
        color=MEMBER_COLORS[0],
    )
    join_uc = JoinHousehold(hh_repo, mem_repo, limiter, clock)

    # 5 failed attempts on the same IP (different codes) -> IP gets locked
    for i in range(5):
        with pytest.raises(NotFoundError):
            await join_uc.execute(
                invite_code=f"BADCODE{i}",
                display_name="يونس",
                color=MEMBER_COLORS[1],
                client_ip="192.168.1.50",
            )

    with pytest.raises(RateLimitedError):
        await join_uc.execute(
            invite_code=created.invite_code,
            display_name="يونس",
            color=MEMBER_COLORS[1],
            client_ip="192.168.1.50",
        )

    # 5 failed attempts on the same code from different IPs -> code gets locked
    for i in range(5):
        with pytest.raises(NotFoundError):
            await join_uc.execute(
                invite_code="TARGET99",
                display_name="يونس",
                color=MEMBER_COLORS[1],
                client_ip=f"10.0.0.{i + 1}",
            )

    with pytest.raises(RateLimitedError):
        await join_uc.execute(
            invite_code="TARGET99",
            display_name="يونس",
            color=MEMBER_COLORS[1],
            client_ip="10.0.0.99",
        )

    # Advance 15 minutes -> IP lock is lifted and valid join succeeds
    clock.advance(minutes=15)
    res = await join_uc.execute(
        invite_code=created.invite_code,
        display_name="يونس",
        color=MEMBER_COLORS[1],
        client_ip="192.168.1.50",
    )
    assert res.member.display_name == "يونس"


async def test_rotate_invite_code_invalidates_old_code() -> None:
    hh_repo = FakeHouseholdRepo()
    mem_repo = FakeMemberRepo()
    clock = FakeClock()

    created = await CreateHousehold(hh_repo, mem_repo, clock).execute(
        household_name="بيت أبو أحمد",
        display_name="أمي",
        color=MEMBER_COLORS[0],
    )
    new_code = await RotateInviteCode(hh_repo).execute(
        household_id=created.household.id,
        actor=created.member,
    )

    assert new_code != created.invite_code
    assert await hh_repo.get_by_invite_code(created.invite_code) is None
    assert await hh_repo.get_by_invite_code(new_code) is not None


async def test_non_admin_cannot_rotate_invite_code_or_remove_member() -> None:
    hh_repo = FakeHouseholdRepo()
    mem_repo = FakeMemberRepo()
    clock = FakeClock()
    limiter = InMemoryRateLimiter(clock)

    created = await CreateHousehold(hh_repo, mem_repo, clock).execute(
        household_name="بيت أبو أحمد",
        display_name="أمي",
        color=MEMBER_COLORS[0],
    )
    joined = await JoinHousehold(hh_repo, mem_repo, limiter, clock).execute(
        invite_code=created.invite_code,
        display_name="يونس",
        color=MEMBER_COLORS[1],
        client_ip="127.0.0.1",
    )

    with pytest.raises(ForbiddenError):
        await RotateInviteCode(hh_repo).execute(
            household_id=created.household.id,
            actor=joined.member,
        )

    with pytest.raises(ForbiddenError):
        await RemoveMember(mem_repo).execute(
            household_id=created.household.id,
            actor=joined.member,
            target_member_id=created.member.id,
        )


async def test_join_with_existing_display_name_is_rejected() -> None:
    hh_repo = FakeHouseholdRepo()
    mem_repo = FakeMemberRepo()
    clock = FakeClock()
    limiter = InMemoryRateLimiter(clock)

    created = await CreateHousehold(hh_repo, mem_repo, clock).execute(
        household_name="بيت أبو أحمد",
        display_name="أمي",
        color=MEMBER_COLORS[0],
    )
    join_uc = JoinHousehold(hh_repo, mem_repo, limiter, clock)

    with pytest.raises(ConflictError) as exc_info:
        await join_uc.execute(
            invite_code=created.invite_code,
            display_name="امي",
            color=MEMBER_COLORS[1],
            client_ip="127.0.0.1",
        )
    assert exc_info.value.code == "member_name_exists"
    members = await mem_repo.list_by_household(created.household.id)
    assert len(members) == 1
    assert members[0].token_hash == created.member.token_hash


async def test_remove_member_validates_self_and_cross_household() -> None:
    hh_repo = FakeHouseholdRepo()
    mem_repo = FakeMemberRepo()
    clock = FakeClock()
    limiter = InMemoryRateLimiter(clock)

    hh1 = await CreateHousehold(hh_repo, mem_repo, clock).execute(
        household_name="بيت 1",
        display_name="أمي",
        color=MEMBER_COLORS[0],
    )
    joined = await JoinHousehold(hh_repo, mem_repo, limiter, clock).execute(
        invite_code=hh1.invite_code,
        display_name="يونس",
        color=MEMBER_COLORS[1],
        client_ip="127.0.0.1",
    )
    hh2 = await CreateHousehold(hh_repo, mem_repo, clock).execute(
        household_name="بيت 2",
        display_name="خالد",
        color=MEMBER_COLORS[2],
    )

    remove_uc = RemoveMember(mem_repo)

    with pytest.raises(ValidationError) as self_err:
        await remove_uc.execute(
            household_id=hh1.household.id,
            actor=hh1.member,
            target_member_id=hh1.member.id,
        )
    assert self_err.value.code == "cannot_remove_self"

    with pytest.raises(NotFoundError):
        await remove_uc.execute(
            household_id=hh2.household.id,
            actor=hh2.member,
            target_member_id=joined.member.id,
        )

    await remove_uc.execute(
        household_id=hh1.household.id,
        actor=hh1.member,
        target_member_id=joined.member.id,
    )
    assert await mem_repo.get_by_id(joined.member.id) is None
