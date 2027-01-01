"""Integration tests: maintenance purge (H3) — sessions + retention."""

from datetime import timedelta

from app.core.time import utcnow
from app.maintenance.purge import run_purge
from app.models.scan import Scan
from app.models.user import PrivacySettings, UserSession
from sqlalchemy import select, update

from conftest import API


def _add_session(db, user_id: str, token_hash: str, expires_at) -> None:
    db.add(
        UserSession(
            user_id=user_id,
            token_hash=token_hash,
            csrf_token="csrf-test",
            created_at=utcnow(),
            expires_at=expires_at,
        )
    )


def test_purge_deletes_expired_sessions_and_keeps_valid(student, app):
    user_id = student.user["id"]
    with app.state.db.session() as db:
        _add_session(db, user_id, "expired-hash-1", utcnow() - timedelta(hours=1))
        _add_session(db, user_id, "valid-hash-1", utcnow() + timedelta(hours=1))
        db.commit()
        counts = run_purge(db)

    assert counts["expired_sessions_deleted"] == 1
    with app.state.db.session() as db:
        hashes = {
            row.token_hash
            for row in db.scalars(
                select(UserSession).where(UserSession.user_id == user_id)
            )
        }
    assert "expired-hash-1" not in hashes
    assert "valid-hash-1" in hashes


def test_login_purges_expired_sessions(student, app, client):
    """The opportunistic login hook removes stale sessions."""
    user_id = student.user["id"]
    with app.state.db.session() as db:
        _add_session(db, user_id, "stale-on-login", utcnow() - timedelta(days=2))
        db.commit()

    # A fresh login (separate client, same app/DB) triggers the hook.
    from conftest import ApiClient

    fresh = ApiClient(client)
    fresh.login("student@demo.cybercircle.example", "DemoStudent!2026")

    with app.state.db.session() as db:
        hashes = {
            row.token_hash
            for row in db.scalars(
                select(UserSession).where(UserSession.user_id == user_id)
            )
        }
    assert "stale-on-login" not in hashes


def test_retention_purge_deletes_only_oversized_age_scans(student, app):
    response = student.post(
        f"{API}/scans/message", json={"text": "Hey! Lunch at 1pm tomorrow?"}
    )
    assert response.status_code == 201
    scan_id = response.json()["scan_id"]

    with app.state.db.session() as db:
        # Age the new scan beyond a 1-month retention window.
        db.execute(
            update(Scan)
            .where(Scan.id == scan_id)
            .values(created_at=utcnow() - timedelta(days=40))
        )
        privacy = db.scalar(
            select(PrivacySettings).where(
                PrivacySettings.user_id == student.user["id"]
            )
        )
        assert privacy is not None
        privacy.retention_months = 1
        db.commit()
        counts = run_purge(db)

    assert counts["retention_scans_deleted"] == 1
    # The aged scan is gone; recent seeded scans survive a 1-month window.
    assert student.get(f"{API}/scans/{scan_id}").status_code == 404
    assert student.get(f"{API}/privacy").json()["stored_scans"] == 6