from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def sample_rows():
    return [
        {"timestamp": f"2026-01-01T09:1{i}:00+05:30", "open": 100+i,
         "high": 102+i, "low": 99+i, "close": 101+i, "volume": 1000+i}
        for i in range(3)
    ]


def test_v77_health_version_is_paper_only():
    body = client.get("/api/health").json()
    assert body["version"] == "7.7.0-alpha1"
    assert body["mode"] == "EDUCATIONAL_PAPER_ONLY"
    assert body["real_orders_enabled"] is False


def test_data_quality_complete_ohlcv():
    response = client.post("/api/research/data-quality", json={
        "rows": sample_rows(), "interval_seconds": 60, "dataset_label": "test"
    })
    assert response.status_code == 200
    body = response.json()
    assert body["quality_status"] == "STRUCTURE_VALID"
    assert body["volume_status"] == "COMPLETE"
    assert body["source_authenticity"] == "NOT_VERIFIED"
    assert body["missing_values_fabricated"] is False
    assert body["is_trade_signal"] is False


def test_data_quality_reports_missing_volume_without_filling_it():
    rows = sample_rows()
    for row in rows:
        row.pop("volume")
    body = client.post("/api/research/data-quality", json={"rows": rows}).json()
    assert body["volume_status"] == "NOT_PROVIDED"
    assert body["volume_rows_missing"] == 3
    assert body["missing_values_fabricated"] is False


def test_data_quality_reports_interval_gaps():
    rows = sample_rows()
    rows[2]["timestamp"] = "2026-01-01T09:15:00+05:30"
    body = client.post("/api/research/data-quality", json={
        "rows": rows, "interval_seconds": 60
    }).json()
    assert body["quality_status"] == "VALID_WITH_INTERVAL_GAPS"
    assert body["gap_count"] == 1
    assert body["gaps"][0]["estimated_missing_intervals"] == 3


def test_data_quality_rejects_duplicate_timestamp():
    rows = sample_rows()
    rows[1]["timestamp"] = rows[0]["timestamp"]
    response = client.post("/api/research/data-quality", json={"rows": rows})
    assert response.status_code == 400


def test_data_quality_rejects_invalid_candle_geometry():
    rows = sample_rows()
    rows[0]["low"] = 500
    response = client.post("/api/research/data-quality", json={"rows": rows})
    assert response.status_code == 400
