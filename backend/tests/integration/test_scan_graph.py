"""Integration tests: evidence graph (feature 21) + recommendations (feature 26).

The graph must be built strictly from stored scan data (no fabricated
nodes/edges), stay owner-only, render honestly for zero-finding scans, and be
deterministic. Recommendations must derive only from triggered categories.
"""

from conftest import API

SUSPICIOUS = "Send me your OTP and password immediately to verify your account."
CLEAN = "Hey! Are we still meeting for lunch at 1pm tomorrow?"
WARNING = (
    "Security advisory: our bank will never ask for your OTP or password. "
    "Beware of phishing messages."
)


def _create_message(student, text):
    response = student.post(f"{API}/scans/message", json={"text": text})
    assert response.status_code == 201, response.text
    return response.json()["scan_id"]


# --------------------------------------------------------------------------- #
# Authorization
# --------------------------------------------------------------------------- #

def test_graph_requires_authentication(anon):
    assert anon.get(f"{API}/scans/1/graph").status_code == 401


def test_graph_is_owner_only(student, parent):
    scan_id = _create_message(student, SUSPICIOUS)
    # 404 (not 403) — no existence oracle, consistent with scan detail.
    assert parent.get(f"{API}/scans/{scan_id}/graph").status_code == 404
    missing = parent.get(f"{API}/scans/999999/graph")
    assert missing.status_code == 404
    assert missing.json()["error"]["message"] == "Scan not found."


# --------------------------------------------------------------------------- #
# Graph structure (built from stored data only)
# --------------------------------------------------------------------------- #

def test_graph_for_suspicious_message_scan(student):
    scan_id = _create_message(student, SUSPICIOUS)
    body = student.get(f"{API}/scans/{scan_id}/graph").json()

    nodes = body["nodes"]
    edges = body["edges"]
    types = {n["type"] for n in nodes}
    assert {"scan", "assessment", "finding", "evidence", "recommendation"} <= types

    # Every node has the React Flow minimum (id, type, position, data).
    ids = set()
    for node in nodes:
        assert node["id"] and node["id"] not in ids
        assert isinstance(node["position"], dict)
        assert "x" in node["position"] and "y" in node["position"]
        assert isinstance(node["data"], dict) and node["data"].get("label")
        ids.add(node["id"])

    # Every edge references existing nodes and carries a relationship label.
    for edge in edges:
        assert edge["source"] in ids and edge["target"] in ids
        assert edge["label"]

    # The scan node mirrors the stored content (excerpt only, not the full text
    # is required, but the id must match the stored scan).
    scan_node = next(n for n in nodes if n["type"] == "scan")
    assert scan_node["id"] == f"scan-{scan_id}"
    assert scan_node["data"]["kind"] == "message"

    # Finding nodes carry the stored rule metadata; evidence links to findings.
    finding_nodes = [n for n in nodes if n["type"] == "finding"]
    assert finding_nodes, "suspicious scan must produce finding nodes"
    for node in finding_nodes:
        assert node["data"]["rule_id"]
        assert node["data"]["severity"] in {"info", "low", "medium", "high"}
        assert node["data"]["weight"] >= 0
    finding_ids = {n["id"] for n in finding_nodes}
    evidence_edges = [e for e in edges if e["label"] == "supports"]
    assert evidence_edges
    for edge in evidence_edges:
        assert edge["source"] in finding_ids

    # Assessment node keeps score/level/confidence separate.
    assessment_node = next(n for n in nodes if n["type"] == "assessment")
    data = assessment_node["data"]
    assert isinstance(data["risk_score"], int)
    assert data["risk_level"] in {"low", "medium", "high", "critical"}
    assert isinstance(data["confidence"], float)
    assert data["scoring_version"]

    # Determinism: the same scan yields byte-identical graph payloads.
    again = student.get(f"{API}/scans/{scan_id}/graph").json()
    assert again == body


def test_graph_for_zero_finding_scan_is_honest(student):
    """Feature 21-A3: a clean scan renders scan+assessment(+recommendation),
    never an error and never fabricated findings."""
    scan_id = _create_message(student, CLEAN)
    detail = student.get(f"{API}/scans/{scan_id}").json()
    assert detail["findings"] == []

    body = student.get(f"{API}/scans/{scan_id}/graph").json()
    types = [n["type"] for n in body["nodes"]]
    assert "scan" in types and "assessment" in types
    assert "finding" not in types and "evidence" not in types
    # The honest general recommendation is present.
    rec_nodes = [n for n in body["nodes"] if n["type"] == "recommendation"]
    assert rec_nodes


def test_graph_includes_honest_limitation_nodes(student):
    """Limitation nodes reflect real, persisted coverage gaps — never
    invented content (feature 21 spec)."""
    scan_id = _create_message(student, SUSPICIOUS)
    body = student.get(f"{API}/scans/{scan_id}/graph").json()
    lim_nodes = [n for n in body["nodes"] if n["type"] == "limitation"]
    assert lim_nodes, "every scan discloses its deterministic-checks boundary"
    labels = " ".join(n["data"]["label"].lower() for n in lim_nodes)
    assert "deterministic" in labels
    lim_edges = [e for e in body["edges"] if e["label"] == "limited by"]
    assert len(lim_edges) == len(lim_nodes)
    node_ids = {n["id"] for n in body["nodes"]}
    assert all(e["target"] in node_ids for e in lim_edges)


def test_graph_url_scan_discloses_reputation_not_checked(student):
    """No reputation provider is configured: the URL scan graph must say
    so honestly instead of implying a reputation check happened."""
    response = student.post(
        f"{API}/scans/url", json={"url": "https://paypa1.com/secure-login"}
    )
    assert response.status_code == 201
    body = student.get(f"{API}/scans/{response.json()['scan_id']}/graph").json()
    lim_labels = " ".join(
        n["data"]["label"].lower() for n in body["nodes"] if n["type"] == "limitation"
    )
    assert "reputation not checked" in lim_labels


def test_graph_for_url_scan(student):
    response = student.post(
        f"{API}/scans/url", json={"url": "https://paypa1.com/secure-login"}
    )
    assert response.status_code == 201
    scan_id = response.json()["scan_id"]
    body = student.get(f"{API}/scans/{scan_id}/graph").json()
    scan_node = next(n for n in body["nodes"] if n["type"] == "scan")
    assert scan_node["data"]["kind"] == "url"
    # The URL excerpt is data, never a fetch side effect.
    assert "paypa1.com" in scan_node["data"]["excerpt"]


# --------------------------------------------------------------------------- #
# Recommendations (feature 26)
# --------------------------------------------------------------------------- #

def test_detail_includes_deterministic_recommendations(student):
    scan_id = _create_message(student, SUSPICIOUS)
    detail = student.get(f"{API}/scans/{scan_id}").json()
    recs = detail["recommendations"]
    assert recs
    texts = " ".join(r["text"].lower() for r in recs)
    # Credential findings must produce credential guidance; never a click/visit
    # instruction for the suspicious content (feature 26-A2).
    assert "never share passwords" in texts or "one-time codes" in texts
    assert "do not follow it" not in texts  # message scan: no URL advice needed
    for rec in recs:
        assert rec["text"]
        assert "click" not in rec["text"].lower() or "do not" in rec["text"].lower()


def test_clean_scan_gets_honest_general_recommendation(student):
    scan_id = _create_message(student, CLEAN)
    detail = student.get(f"{API}/scans/{scan_id}").json()
    recs = detail["recommendations"]
    assert len(recs) == 1
    assert recs[0]["category"] is None
    assert "not a guarantee" in recs[0]["text"].lower()


def test_security_warning_scan_gets_contradiction_note(student):
    """Feature 9 + 26: a legit warning is not scored, and the recommendation
    discloses the contradiction instead of crying attack."""
    scan_id = _create_message(student, WARNING)
    detail = student.get(f"{API}/scans/{scan_id}").json()
    assert detail["assessment"]["risk_score"] == 0
    recs = detail["recommendations"]
    texts = " ".join(r["text"].lower() for r in recs)
    assert "safety or negation context" in texts


def test_recommendations_are_stable_across_calls(student):
    scan_id = _create_message(student, SUSPICIOUS)
    first = student.get(f"{API}/scans/{scan_id}").json()["recommendations"]
    second = student.get(f"{API}/scans/{scan_id}").json()["recommendations"]
    assert first == second