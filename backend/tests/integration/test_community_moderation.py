"""Integration tests: moderation queue and decisions (feature 36).

Role enforcement (403 + audit on denial), redacted-only queue content,
idempotent/approval-conflict semantics, alert publication rules, note
validation and the rule that moderation notes NEVER appear publicly.
Synthetic seed data only.
"""

import json
import threading
from unittest import mock

from sqlalchemy import func, select

from app.models.community import CommunityAlert, CommunityReport
from app.models.user import AuditLog, User
from app.services import community as community_service
from app.services.community import SEVERITY_BY_CATEGORY
from app.services.content_safety import (
    ALLOWED,
    FLAGGED,
    ContentSafetyError,
    ScreeningResult,
)
from conftest import API, MODERATOR_EMAIL, MODERATOR_PASSWORD, ApiClient

SCREEN_MODULE = "app.services.community.screen_text"


def _queue(client, **params):
    return client.get(f"{API}/community/moderation/queue", params=params)


def _decide(client, report_id: int, action: str, note=None, csrf=True):
    return client.post(
        f"{API}/community/moderation/{report_id}/decision",
        json={"action": action, "note": note},
        csrf=csrf,
    )


# --------------------------------------------------------------------------- #
# Authorization
# --------------------------------------------------------------------------- #


def test_queue_requires_moderator_role(anon, student, parent, moderator, app):
    assert anon.get(f"{API}/community/mod¶»§q«^