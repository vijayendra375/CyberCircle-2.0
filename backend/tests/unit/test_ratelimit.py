"""Unit tests for the in-memory sliding-window rate limiter."""

import pytest

from app.core.ratelimit import SlidingWindowLimiter


@pytest.fixture
def clock(monkeypatch):
    state = {"now": 1000.0}
    monkeypatch.setattr("app.core.ratelimit.time.monotonic", lambda: state["now"])
    return state


def test_allows_requests_up_to_the_limit_then_blocks(clock):
    limiter = SlidingWindowLimiter()
    assert [limiter.hit("auth:client", 3)[0] for _ in range(3)] == [True, True, True]

    allowed, retry_after = limiter.hit("auth:client", 3)
    assert allowed is False
    assert retry_after > 0


def test_blocked_requests_do_not_extend_the_window(clock):
    limiter = SlidingWindowLimiter()
    for _ in range(3):
        limiter.hit("k", 3)
    clock["now"] += 10
    allowed, retry_after = limiter.hit("k", 3)
    assert allowed is False
    assert retry_after == pytest.approx(50.0)


def test_window_slides_and_allows_again_after_oldest_event_expires(clock):
    limiter = SlidingWindowLimiter()
    for _ in range(3):
        assert limiter.hit("k", 3)[0] is True
    clock["now"] += 61
    allowed, retry_after = limiter.hit("k", 3)
    assert allowed is True
    assert retry_after == 0.0


def test_partial_window_expiry_frees_one_slot_per_old_event(clock):
    limiter = SlidingWindowLimiter()
    for _ in range(3):
        assert limiter.hit("k", 3)[0] is True
    clock["now"] += 61
    assert limiter.hit("k", 3)[0] is True
    assert limiter.hit("k", 3)[0] is True
    assert limiter.hit("k", 3)[0] is True
    assert limiter.hit("k", 3)[0] is False


def test_keys_are_isolated(clock):
    limiter = SlidingWindowLimiter()
    for _ in range(2):
        limiter.hit("auth:alice", 2)
    assert limiter.hit("auth:alice", 2)[0] is False
    assert limiter.hit("auth:bob", 2)[0] is True
    assert limiter.hit("scan:alice", 2)[0] is True


def test_reset_clears_state(clock):
    limiter = SlidingWindowLimiter()
    for _ in range(2):
        limiter.hit("k", 2)
    assert limiter.hit("k", 2)[0] is False
    limiter.reset()
    assert limiter.hit("k", 2)[0] is True



def test_persistent_hit_shares_counter_across_database_sessions():
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session

    from app.core.ratelimit import persistent_hit
    from app.models.security import RateLimitBucket

    engine = create_engine("sqlite://")
    RateLimitBucket.__table__.create(engine)
    try:
        with Session(engine) as first:
            assert persistent_hit(first, "auth:hashed-client", 2) == (True, 0.0)
            first.commit()
        with Session(engine) as second:
            assert persistent_hit(second, "auth:hashed-client", 2) == (True, 0.0)
            second.commit()
        with Session(engine) as third:
            allowed, retry_after = persistent_hit(third, "auth:hashed-client", 2)
            assert allowed is False
            assert retry_after > 0
            third.commit()
        with Session(engine) as inspect_session:
            rows = inspect_session.scalars(select(RateLimitBucket)).all()
            assert len(rows) == 1
            assert rows[0].key_hash != "auth:hashed-client"
            assert rows[0].hit_count == 3
    finally:
        engine.dispose()



def test_persistent_login_lockout_is_shared_and_scoped():
    from app.core.ratelimit import (
        persistent_login_failure,
        persistent_login_is_blocked,
        persistent_login_success,
    )
    from app.db.base import Database
    from app.models.security import RateLimitBucket

    database = Database("sqlite://")
    RateLimitBucket.__table__.create(database.engine)
    try:
        for _ in range(2):
            persistent_login_failure(database, "account-hash", "client-hash")
        assert persistent_login_is_blocked(database, "account-hash", "client-hash") is False

        persistent_login_failure(database, "account-hash", "client-hash")
        assert persistent_login_is_blocked(database, "account-hash", "client-hash") is True
        assert persistent_login_is_blocked(database, "another-account", "another-client") is False

        persistent_login_success(database, "account-hash", "client-hash")
        assert persistent_login_is_blocked(database, "account-hash", "client-hash") is False
    finally:
        database.dispose()


def test_persistent_login_global_client_threshold_spans_accounts():
    from app.core.ratelimit import persistent_login_failure, persistent_login_is_blocked
    from app.db.base import Database
    from app.models.security import RateLimitBucket

    database = Database("sqlite://")
    RateLimitBucket.__table__.create(database.engine)
    try:
        for index in range(499):
            persistent_login_failure(database, f"account-{index}", "same-client")
        assert persistent_login_is_blocked(database, "new-account", "same-client") is False
        persistent_login_failure(database, "five-hundredth-account", "same-client")
        assert persistent_login_is_blocked(database, "new-account", "same-client") is True
    finally:
        database.dispose()



def test_persistent_ai_quota_reservation_rolls_back_when_either_cap_is_reached():
    from app.core.ratelimit import persistent_ai_quota_check
    from app.db.base import Database
    from app.models.security import RateLimitBucket

    database = Database("sqlite://")
    RateLimitBucket.__table__.create(database.engine)
    try:
        with database.session() as session:
            assert persistent_ai_quota_check(session, 101, 2, 1) == (True, True)
        with database.session() as session:
            # User 101 is capped. The failed reservation must not consume
            # the global daily slot for another user.
            assert persistent_ai_quota_check(session, 101, 2, 1) == (True, False)
        with database.session() as session:
            assert persistent_ai_quota_check(session, 202, 2, 1) == (True, True)
        with database.session() as session:
            assert persistent_ai_quota_check(session, 303, 2, 1) == (False, True)
    finally:
        database.dispose()
