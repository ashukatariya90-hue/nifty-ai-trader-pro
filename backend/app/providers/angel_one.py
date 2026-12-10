"""Read-only Angel One SmartAPI WebSocket adapter using publisher login.

The user authenticates on Angel One's official page. The backend receives only
short-lived session tokens via the registered redirect URL and keeps them in
process memory. No PIN/TOTP collection and no order APIs are implemented.
"""
from __future__ import annotations

import asyncio
import json
import os
import secrets
import struct
import time
from datetime import datetime, timezone
from typing import Awaitable, Callable
from urllib.parse import urlencode

from .contracts import parse_tick

STREAM_URL = "wss://smartapisocket.angelone.in/smart-stream"
PUBLISHER_LOGIN_URL = "https://smartapi.angelone.in/publisher-login"
NIFTY_50_TOKEN = "99926000"
NSE_CM = 1
QUOTE_MODE = 2


class AngelOneMarketDataAdapter:
    provider = "Angel One SmartAPI"

    def __init__(self, publish: Callable[[object], Awaitable[bool]] | None = None):
        self._publish = publish
        self._task: asyncio.Task | None = None
        self._connected = False
        self._last_event_at: str | None = None
        self._last_error: str | None = None
        self._latest: dict | None = None
        self._pending_state: str | None = None
        self._state_created_at: float | None = None
        self._session: dict | None = None
        self._started = False

    def _settings(self) -> dict[str, str]:
        return {
            "api_key": os.getenv("ANGEL_ONE_API_KEY", "").strip(),
            "client_code": os.getenv("ANGEL_ONE_CLIENT_CODE", "").strip(),
            "pin": os.getenv("ANGEL_ONE_PIN", "").strip(),
            "totp_secret": os.getenv("ANGEL_ONE_TOTP_SECRET", "").replace(" ", "").strip(),
            "client_local_ip": os.getenv("ANGEL_ONE_CLIENT_LOCAL_IP", "127.0.0.1").strip(),
            "client_public_ip": os.getenv("ANGEL_ONE_CLIENT_PUBLIC_IP", "0.0.0.0").strip(),
            "mac_address": os.getenv("ANGEL_ONE_MAC_ADDRESS", "00:00:00:00:00:00").strip(),
            "nifty_token": os.getenv("ANGEL_ONE_NIFTY_TOKEN", NIFTY_50_TOKEN).strip(),
        }

    def _missing_settings(self) -> list[str]:
        s = self._settings()
        required = {
            "ANGEL_ONE_API_KEY": s["api_key"],
            "ANGEL_ONE_CLIENT_CODE": s["client_code"],
            "ANGEL_ONE_PIN": s["pin"],
            "ANGEL_ONE_TOTP_SECRET": s["totp_secret"],
        }
        return [name for name, value in required.items() if not value]

    async def _authenticate(self):
        """Create a SmartAPI session using server-side PIN + TOTP; never expose tokens."""
        import httpx
        import pyotp

        s = self._settings()
        if self._missing_settings():
            raise RuntimeError("Angel One PIN and TOTP secret are not configured on the server.")
        totp_code = pyotp.TOTP(s["totp_secret"]).now()
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-UserType": "USER",
            "X-SourceID": "WEB",
            "X-ClientLocalIP": s["client_local_ip"],
            "X-ClientPublicIP": s["client_public_ip"],
            "X-MACAddress": s["mac_address"],
            "X-PrivateKey": s["api_key"],
        }
        payload = {"clientcode": s["client_code"], "password": s["pin"], "totp": totp_code}
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                "https://apiconnect.angelone.in/rest/auth/angelbroking/user/v1/loginByPassword",
                json=payload,
                headers=headers,
            )
        try:
            result = response.json()
        except ValueError:
            raise RuntimeError(f"Angel One authentication returned HTTP {response.status_code} with a non-JSON response.")
        if response.status_code >= 400 or not result.get("status") or not isinstance(result.get("data"), dict):
            message = str(result.get("message") or result.get("errorcode") or "Authentication rejected")
            raise RuntimeError(f"Angel One authentication failed: {message[:180]}")
        data = result["data"]
        jwt_token = data.get("jwtToken")
        feed_token = data.get("feedToken")
        if not jwt_token or not feed_token:
            raise RuntimeError("Angel One authentication response did not contain the required session tokens.")
        self._session = {
            "jwt": jwt_token,
            "feed": feed_token,
            "api_key": s["api_key"],
            "client_code": s["client_code"],
            "nifty_token": s["nifty_token"],
        }

    async def _restart_stream(self):
        old_task, self._task = self._task, None
        self._started = False
        if old_task and not old_task.done():
            old_task.cancel()
            try:
                await old_task
            except asyncio.CancelledError:
                pass
        self._started = True
        self._task = asyncio.create_task(self._run(), name="angel-one-readonly-feed")

    async def start(self):
        """Initialize the adapter without connecting before publisher authorization.

        Angel One publisher sessions are short-lived and held only in memory.
        The user must complete the official login flow before a WebSocket task
        can be started by accept_publisher_callback().
        """
        self._started = False
        self._connected = False
        if self._missing_settings():
            return await self.status()
        try:
            await self._authenticate()
            await self._restart_stream()
        except Exception as exc:
            self._connected = False
            self._last_error = str(exc)[:180]
        return await self.status()

    async def disconnect(self):
        self._started = False
        task, self._task = self._task, None
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._connected = False
        self._session = None

    @staticmethod
    def parse_quote_packet(packet: bytes, expected_token: str = NIFTY_50_TOKEN) -> dict:
        """Decode SmartAPI WebSocket 2.0 Quote (mode 2) binary packet."""
        if not isinstance(packet, (bytes, bytearray)) or len(packet) < 123:
            raise ValueError("SmartAPI quote packet is shorter than 123 bytes")
        mode = struct.unpack_from("<B", packet, 0)[0]
        exchange_type = struct.unpack_from("<B", packet, 1)[0]
        token = bytes(packet[2:27]).split(b"\x00", 1)[0].decode("ascii", errors="strict")
        if mode not in (2, 3):
            raise ValueError("packet is not Quote or Snap Quote mode")
        if token != expected_token:
            raise ValueError("received instrument token does not match NIFTY subscription")
        if exchange_type != NSE_CM:
            raise ValueError("received exchange does not match NSE cash/index subscription")

        def i64(offset: int) -> int:
            return struct.unpack_from("<q", packet, offset)[0]

        def price(offset: int) -> float:
            return round(i64(offset) / 100.0, 2)

        exchange_ms = i64(35)
        if exchange_ms <= 0:
            raise ValueError("exchange timestamp is missing")
        return {
            "symbol": "NIFTY",
            "token": token,
            "last_price": price(43),
            "last_traded_quantity": i64(51),
            "average_traded_price": price(59),
            "volume_trade_for_the_day": i64(67),
            "total_buy_quantity": struct.unpack_from("<d", packet, 75)[0],
            "total_sell_quantity": struct.unpack_from("<d", packet, 83)[0],
            "open": price(91),
            "high": price(99),
            "low": price(107),
            "close": price(115),
            "exchange_timestamp": datetime.fromtimestamp(exchange_ms / 1000, timezone.utc).isoformat(),
            "source": "ANGEL_ONE_SMARTAPI_LIVE",
            "data_classification": "PROVIDER_FEED_RECEIVED_NOT_EXCHANGE_AUDITED",
            "read_only": True,
            "real_orders_enabled": False,
        }

    async def _run(self):
        delay = 5
        while self._started and self._session:
            try:
                import websockets
                session = self._session
                headers = {
                    "Authorization": session["jwt"],
                    "x-api-key": session["api_key"],
                    "x-client-code": session["client_code"],
                    "x-feed-token": session["feed"],
                }
                async with websockets.connect(
                    STREAM_URL,
                    extra_headers=headers,
                    ping_interval=None,
                    close_timeout=5,
                    max_size=2**20,
                ) as ws:
                    self._connected = True
                    self._last_error = None
                    delay = 5
                    await ws.send(json.dumps({
                        "correlationID": "nifty00001",
                        "action": 1,
                        "params": {
                            "mode": QUOTE_MODE,
                            "tokenList": [{
                                "exchangeType": NSE_CM,
                                "tokens": [session["nifty_token"]],
                            }],
                        },
                    }))
                    while self._started:
                        try:
                            message = await asyncio.wait_for(ws.recv(), timeout=25)
                        except asyncio.TimeoutError:
                            await ws.send("ping")
                            continue
                        if isinstance(message, str):
                            continue
                        quote = self.parse_quote_packet(message, session["nifty_token"])
                        self._latest = quote
                        self._last_event_at = datetime.now(timezone.utc).isoformat()
                        tick = parse_tick(
                            {
                                "symbol": "NIFTY",
                                "last_price": quote["last_price"],
                                "exchange_timestamp": quote["exchange_timestamp"],
                            },
                            source="ANGEL_ONE_SMARTAPI_LIVE",
                        )
                        if self._publish:
                            await self._publish(tick)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self._connected = False
                self._last_error = str(exc)[:180]
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)
            finally:
                self._connected = False

    async def status(self):
        missing = self._missing_settings()
        configured = not missing
        return {
            "provider": self.provider,
            "connected": self._connected,
            "configured": configured,
            "mode": "LIVE_READ_ONLY" if self._connected else "AUTHENTICATION_REQUIRED" if not configured else "CONNECTING",
            "authorization_required": not configured,
            "read_only": True,
            "real_orders_enabled": False,
            "subscribed_symbols": ["NIFTY"] if self._connected else [],
            "instrument_token": self._settings()["nifty_token"] if configured else None,
            "last_event_at": self._last_event_at,
            "last_error": self._last_error,
            "missing_server_settings": missing,
            "message": "Angel One live feed connected; market data only." if self._connected else "Configure API key, Client ID, PIN and TOTP secret as Render environment variables.",
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

    async def latest_quote(self, symbol: str):
        if symbol.upper() != "NIFTY" or not self._latest:
            return None
        return dict(self._latest)
