"""Unit tests: rate-limit route-class mapping for the Phase 5 paths.

Unsafe requests to /community/** (reports, moderation decisions) and
/threats/** (refresh) must fall into the "community" rate-limit class;
existing classes must be unchanged.
"""

from app.core.middleware import _route_class


def test_community_and_moderation_paths_map_to_community_class():
    assert _route_class("/api/v1/community/reports") == "community"
    assert _route_class("/api/v1/community/reports/mine") == "community"
    assert _route_class("/api/v1/community/moderation/queue") == "community"
    assert _route_class("/api/v1/community/moderation/5/decision") == "community"


def test_threats_paths_map_to_community_class():
    assert _route_class("/api/v1/threats/items") == "community"
    assert _route_class("/api/v1/threats/status") == "community"
    assert _route_class("/api/v1/threats/refresh") == "community"


def test_existing_classes_unchanged():
    assert _route_class("/api/v1/auth/login") == "auth"
    assert _route_class("/api/v1/auth/register") == "auth"
    assert _route_class("/api/v1/scans/message") == "scan"
    assert _route_class("/api/v1/scans/compare/messages") == "scan"
    assert _route_class("/api/v1/academy/quiz") == "quiz"
    assert _route_class("/api/v1/health") is None
    assert _route_class("/api/v1/dashboard/summary") is None
