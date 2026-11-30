import os

from fastapi.testclient import TestClient

from app.main import app, ledger

client = TestClient(app)
TOKEN = "test-only-token-that-is-at-least-32-characters-long"
PAYLOAD = {
    "prices": {"NIFTY": 25000.0},
    "source": "AUTHORIZED_TEST_FEED",
    "timestamp": "2999-01-01T00:00:00+00:00",
}


def setup_function():
    os.environ.pop("PAPER_MARKS_API_TOKEN", None)
    os.environ.pop("PAPER_MARKS_ALLOWED_SOURCES", None)


def teardown_function():
    os.environ.pop("PAPER_MARKS_API_TOKEN", None)
    os.environ.pop("PAPER_MARKS_ALLOWED_SOURCES", None)


def test_v753_market_marks_disabled_without_server_token():
    response = client.post("/api/paper/market-marks", json=PAYLOAD)
    assert response.status_code == 503
    assert "token is not configured" in response.json()["detail"]


def test_v753_market_marks_rejects_missing_or_wrong_token():
    os.environ["PAPER_MARKS_API_TOKEN"] = TOKEN
    os.environ["PAPER_MARKS_ALLOWED_SOURCES"] = "AUTHORIZED_TEST_FEED"
    missing = client.post("/api/paper/market-marks", json=PAYLOAD)
    wrong = client.post("/api/paper/market-marks", json=PAYLOAD,
                        headers={"X-Paper-Market-Mark-Token": "wrong-token"})
    assert missing.status_code == 401
    assert wrong.status_code == 401


def test_v753_market_marks_require_configured_source_allowlist():
    os.environ["PAPER_MARKS_API_TOKEN"] = TOKEN
    response = client.post("/api/paper/market-marks", json=PAYLOAD,
                           headers={"X-Paper-Market-Mark-Token": TOKEN})
    assert response.status_code == 503
    assert "no approved sources" in response.json()["detail"]


def test_v753_market_marks_reject_unapproved_source():
    os.environ["PAPER_MARKS_API_TOKEN"] = TOKEN
    os.environ["PAPER_MARKS_ALLOWED_SOURCES"] = "REAL_AUTHORIZED_FEED"
    response = client.post("/api/paper/market-marks", json=PAYLOAD,
                           headers={"X-Paper-Market-Mark-Token": TOKEN})
    assert response.status_code == 403
    assert "not allowlisted" in response.json()["detail"]


def test_v753_source_allowlist_is_case_insensitive():
    os.environ["PAPER_MARKS_API_TOKEN"] = TOKEN
    os.environ["PAPER_MARKS_ALLOWED_SOURCES"] = "authorized_test_feed"
    response = client.post("/api/paper/market-marks", json=PAYLOAD,
                           headers={"X-Paper-Market-Mark-Token": TOKEN})
    # Authentication and allowlist pass; the test payload's future timestamp is
    # rejected by the ledger, proving the request reached ledger validation.
    assert response.status_code == 400
    assert "future" in response.json()["detail"]
