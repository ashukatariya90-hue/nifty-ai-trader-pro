import asyncio
import struct
import pytest
from app.providers.angel_one import AngelOneMarketDataAdapter

def packet(token="99926000", price=24567.89, exchange_ms=1760000000000):
    p=bytearray(123)
    struct.pack_into("<B",p,0,2); struct.pack_into("<B",p,1,1)
    p[2:2+len(token)]=token.encode("ascii")
    struct.pack_into("<q",p,27,100); struct.pack_into("<q",p,35,exchange_ms)
    struct.pack_into("<q",p,43,int(price*100)); struct.pack_into("<q",p,51,2)
    struct.pack_into("<q",p,59,int(price*100)); struct.pack_into("<q",p,67,0)
    struct.pack_into("<d",p,75,0.0); struct.pack_into("<d",p,83,0.0)
    struct.pack_into("<q",p,91,2440000); struct.pack_into("<q",p,99,2460000)
    struct.pack_into("<q",p,107,2430000); struct.pack_into("<q",p,115,2445000)
    return bytes(p)

def test_quote_packet_decodes_ltp_and_ohlc():
    result=AngelOneMarketDataAdapter.parse_quote_packet(packet())
    assert result["symbol"]=="NIFTY" and result["last_price"]==24567.89
    assert result["high"]==24600 and result["low"]==24300
    assert result["read_only"] is True and result["real_orders_enabled"] is False

def test_quote_packet_rejects_wrong_token():
    with pytest.raises(ValueError,match="token"):
        AngelOneMarketDataAdapter.parse_quote_packet(packet(token="99926009"))

def test_quote_packet_rejects_short_packet():
    with pytest.raises(ValueError,match="shorter"):
        AngelOneMarketDataAdapter.parse_quote_packet(b"short")

def test_quote_packet_rejects_wrong_exchange():
    p=bytearray(packet()); p[1]=2
    with pytest.raises(ValueError,match="exchange"):
        AngelOneMarketDataAdapter.parse_quote_packet(bytes(p))

def test_startup_is_safe_before_publisher_authorization(monkeypatch):
    monkeypatch.delenv("ANGEL_ONE_API_KEY", raising=False)
    monkeypatch.delenv("ANGEL_ONE_CLIENT_CODE", raising=False)
    adapter = AngelOneMarketDataAdapter()

    result = asyncio.run(adapter.start())

    assert result["connected"] is False
    assert result["real_orders_enabled"] is False
    assert adapter._task is None
    assert adapter._started is False


def test_status_is_unconfigured_without_secrets(monkeypatch):
    for name in ("ANGEL_ONE_API_KEY","ANGEL_ONE_CLIENT_CODE","ANGEL_ONE_PIN","ANGEL_ONE_TOTP_SECRET","ANGEL_ONE_CLIENT_PUBLIC_IP"):
        monkeypatch.delenv(name,raising=False)
    result=asyncio.run(AngelOneMarketDataAdapter().status())
    assert result["connected"] is False and result["configured"] is False
    assert result["real_orders_enabled"] is False
    assert "ANGEL_ONE_API_KEY" in result["missing_server_settings"]

def test_publisher_login_url_uses_registered_redirect_and_state(monkeypatch):
    from urllib.parse import urlparse, parse_qs
    monkeypatch.setenv("ANGEL_ONE_API_KEY", "test-api-key")
    monkeypatch.setenv("ANGEL_ONE_CLIENT_CODE", "TESTCLIENT")
    monkeypatch.setenv("ANGEL_ONE_REDIRECT_URL", "https://nifty-ai-trader-pro.onrender.com")
    adapter = AngelOneMarketDataAdapter()
    result = adapter.publisher_login_url()
    parsed = urlparse(result["login_url"])
    query = parse_qs(parsed.query)
    assert parsed.netloc == "smartapi.angelone.in"
    assert query["api_key"] == ["test-api-key"]
    assert query["redirect_url"] == ["https://nifty-ai-trader-pro.onrender.com"]
    assert query["state"] == [adapter._pending_state]
    assert result["real_orders_enabled"] is False


def test_publisher_callback_rejects_invalid_state(monkeypatch):
    monkeypatch.setenv("ANGEL_ONE_API_KEY", "test-api-key")
    monkeypatch.setenv("ANGEL_ONE_CLIENT_CODE", "TESTCLIENT")
    monkeypatch.setenv("ANGEL_ONE_REDIRECT_URL", "https://nifty-ai-trader-pro.onrender.com")
    adapter = AngelOneMarketDataAdapter()
    adapter.publisher_login_url()
    with pytest.raises(ValueError, match="state"):
        asyncio.run(adapter.accept_publisher_callback("jwt", "feed", "wrong-state"))
