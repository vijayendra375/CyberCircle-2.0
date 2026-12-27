"""Integration tests for the public, stateless, no-login demo scanner."""

from sqlalchemy import func, select

from app.models.scan import Scan

from conftest import API


def test_public_message_demo_scan_needs_no_login_and_does_not_persist(client, app):
    with app.state.db.session() as db:
        baseline_count = db.scalar(select(func.count(Scan.id)))
    response = client.post(
        f"{API}/scans/demo/message",
        json={
            "text": (
                "SBI says my account will be blocked. Complete KYC immediately, "
                "share your OTP, and open https://sbi-kyc-update.xyz/login"
            )
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["kind"] == "message"
    assert result["risk_level"] in {"high", "critical"}
    assert result["findings"]
    assert "sbi-kyc-update.xyz" not in response.text
    assert "share your OTP" not in response.text

    with app.state.db.session() as db:
        assert db.scalar(select(func.count(Scan.id))) == baseline_count


def test_public_url_demo_scan_needs_no_login_and_does_not_persist(client, app):
    with app.state.db.session() as db:
        baseline_count = db.scalar(select(func.count(Scan.id)))
    response = client.post(
        f"{API}/scans/demo/url",
        json={"url": "https://paytm-kyc-update.xyz/login"},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["kind"] == "url"
    assert result["risk_level"] in {"high", "critical"}
    assert any(item["rule_id"] == "URL.LOOKALIKE.BRAND_TOKEN_WITH_LURE" for item in result["findings"])
    assert "paytm-kyc-update.xyz" not in response.text

    with app.state.db.session() as db:
        assert db.scalar(select(func.count(Scan.id))) == baseline_count


def test_public_demo_scan_rejects_empty_message(client):
    response = client.post(f"{API}/scans/demo/message", json={"text": "   "})
    assert response.status_code == 422
