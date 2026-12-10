"""Read-only Angel One SmartAPI market-data adapter.

Credentials are read only from server environment variables. No order API is
implemented or called. The adapter subscribes only to the NIFTY 50 index feed.
"""
from __future__ import annotations

import asyncio
import json
import os
import struct
import ipaddress
from datetime import datetime, timezone
from typing import Awaitable, Callable

import httpx

from .contracts import parse_tick


LOGIN_URL = "https://apiconnect.angelone.in/rest/auth/angelbroking/user/v1/loginByPassword"
STREAM_URL = "wss://smartapisocket.angelone.in/smart-stream"
NIFTY_50_TOKEN = "99926000"  # Angel One instrument master: Nifty 50, NSE index.
NSE_CM = 1
QUOTE_MODE = 2


class AngelOneMarketDataAdapter:
    provider = "Angel One SmartAPI"

    def __init__(self, publish: Callable[[object], Awaitable[bool]] | None = None):
        self._publish = publish
        self._task: asyncio.Task | None = None
        self._ws = None
        self._connected = False
        self._last_event_at: str | None = None
        self._last_error: str | None = None
        self._latest: dict | None = None
        self._started = False

    def _settings(self) -> dict[str, str]:
        return {
            "api_key": os.getenv("ANGEL_ONE_API_KEY", "").strip(),
            "client_code": os.getenv("ANGEL_ONE_CLIENT_CODE", "").strip(),
            "pin": os.getenv("ANGEL_ONE_PIN", "").strip(),
            "totp_secret": os.getenv("ANGEL_ONE_TOTP_SECRET", "").replace(" ", "").strip(),
            "client_local_ip": os.getenv("ANGEL_ONE_CLIENT_LOCAL_IP", "127.0.0.1").strip(),
            "client_public_ip": os.getenv("ANGEL_ONE_CLIENT_PUBLIC_IP", "").strip(),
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

    async def start(self):
        if self._started:
            return
        self._started = True
        if self._missing_settings():
            self._last_error = "Server-side Angel One configuration is incomplete."
            return
        self._task = asyncio.create_task(self._run(), name="angel-one-readonly-feed")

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
        self._ws = None

    async def _discover_public_ipv4(self) -> str:
        """Resolve the current egress IPv4 for the required SmartAPI login header."""
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.get("https://api.ipify.org")
        response.raise_for_status()
        value = response.text.strip()
        try:
            if ipaddress.ip_address(value).version != 4:
                raise ValueError("IPv4 required")
        except ValueError as exc:
            raise RuntimeError("Could not determine a valid public IPv4 for SmartAPI login") from exc
        return value

    async def _login(self) -> dict:
        s = self._settings()
        try:
            import pyotp
        except ImportError as exc:
            raise RuntimeError("pyotp dependency is not installed") from exc

        try:
            totp = pyotp.TOTP(s["totp_secret"]).now()
        except Exception as exc:
            raise RuntimeError("Angel One TOTP secret is invalid") from exc

        public_ip = s["client_public_ip"] or await self._discover_public_ipv4()
        try:
            if ipaddress.ip_address(public_ip).version != 4:
                raise ValueError("IPv4 required")
        except ValueError as exc:
            raise RuntimeError("Angel One client public IP must be a valid IPv4 address") from exc

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-UserType": "USER",
            "X-SourceID": "WEB",
            "X-ClientLocalIP": s["client_local_ip"],
            "X-ClientPublicIP": public_ip,
            "X-MACAddress": s["mac_address"],
            "X-PrivateKey": s["api_key"],
        }
        body = {
            "clientcode": s["client_code"],
            "password": s["pin"],
            "totp": totp,
        }
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(LOGIN_URL, json=body, headers=headers)
        if response.status_code != 200:
            raise RuntimeError(f"Angel One login HTTP {response.status_code}")
        payload = response.json()
        data = payload.get("data") or {}
        if not payload.get("status") or not all(data.get(k) for k in ("jwtToken", "feedToken")):
            code = str(payload.get("errorcode") or "LOGIN_REJECTED")[:40]
            raise RuntimeError(f"Angel One login rejected ({code})")
        return {
            "jwt": data["jwtToken"],
            "feed": data["feedToken"],
            "api_key": s["api_key"],
            "client_code": s["client_code"],
            "nifty_token": s["nifty_token"],
        }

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
        while self._started:
            try:
                session = await self._login()
                import websockets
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
                    self._ws = ws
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
                            if message.lower() in ("pong", "ping"):
                                continue
                            # Control/error text is not interpreted as a market tick.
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
                # Do not retain or log response bodies, tokens, or credential values.
                self._connected = False
                self._ws = None
                self._last_error = str(exc)[:180]
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)
            finally:
                self._connected = False
                self._ws = None

    async def status(self):
        missing = self._missing_settings()
        configured = not missing
        return {
            "provider": self.provider,
            "connected": self._connected,
            "configured": configured,
            "mode": "LIVE_READ_ONLY" if self._connected else "CONNECTING" if configured and self._started else "OFFLINE_NOT_CONFIGURED" if not configured else "OFFLINE",
            "read_only": True,
            "real_orders_enabled": False,
            "subscribed_symbols": ["NIFTY"] if self._connected else [],
            "instrument_token": self._settings()["nifty_token"] if configured else None,
            "last_event_at": self._last_event_at,
            "last_error": self._last_error,
            "missing_server_settings": missing,
            "message": "Angel One live feed connected; market data only." if self._connected else "No verified live tick received yet.",
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

    async def latest_quote(self, symbol: str):
        if symbol.upper() != "NIFTY" or not self._latest:
            return None
        return dict(self._latest)
