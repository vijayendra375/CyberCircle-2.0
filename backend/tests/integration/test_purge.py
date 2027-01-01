"""Integration tests: maintenance purge (H3) â€” sessions + retention."""

from datetime import timedelta

from sqlalchemy import select, update

from app.core.time import utcnow
from app.maintenance.purge import run_purge
from app.models.scan import Scan
from app.models.user import PrivacySettings, UserSession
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
  ¶»§q«^