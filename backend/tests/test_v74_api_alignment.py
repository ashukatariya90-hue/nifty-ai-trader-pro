from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_v74_health_is_paper_only():
    response = client.get('/api/health')
    assert response.status_code == 200
    body = response.json()
    assert body['version'] == '7.4.0-alpha1'
    assert body['mode'] == 'EDUCATIONAL_PAPER_ONLY'
    assert body['real_orders_enabled'] is False
    assert body['virtual_capital'] == 500000


def test_v74_analysis_lab_sample_and_endpoints():
    sample = client.get('/api/simulation/historical-sample?count=80')
    assert sample.status_code == 200
    body = sample.json()
    assert len(body['candles']) == 80
    assert body['data_type'] == 'SYNTHETIC_NOT_HISTORICAL_MARKET_DATA'
    candles = body['candles']
    payload = {key: [row[key] for row in candles] for key in ('high', 'low', 'close', 'volume')}
    assert client.post('/api/analysis/market-context', json=payload).status_code == 200
    assert client.post('/api/analysis/multi-factor', json=payload).status_code == 200
    rows = [{**row, 'timestamp': row['date']} for row in candles]
    assert client.post('/api/analysis/validate-dataset', json={'rows': rows}).status_code == 200
    closes = [row['close'] for row in candles]
    assert client.post('/api/research/walk-forward', json={'close_prices': closes, 'min_history': 30}).status_code == 200


def test_v74_provider_remains_explicitly_offline():
    response = client.get('/api/providers/angel-one')
    assert response.status_code == 200
    body = response.json()
    assert body['connected'] is False
    assert body['configured'] is False
    assert body['real_orders_enabled'] is False
