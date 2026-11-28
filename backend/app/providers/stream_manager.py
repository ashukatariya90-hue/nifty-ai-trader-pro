
"""Read-only WebSocket fan-out, latest-event cache and diagnostics."""
import asyncio
from datetime import datetime, timezone


class MarketStreamManager:
    def __init__(self):
        self.clients = set()
        self.latest = {}
        self._lock = asyncio.Lock()
        self._metrics = {
            "accepted_events": 0,
            "rejected_out_of_order_events": 0,
            "rejected_stale_events": 0,
            "broadcast_failures": 0,
            "heartbeat_messages_sent": 0,
        }
        self._last_event = None
        self._client_connected_at = {}

    @staticmethod
    def _current_freshness(event, now):
        """Calculate freshness consistently from the current UTC clock."""
        if event.get("delayed"):
            return "DELAYED"

        try:
            stamp = datetime.fromisoformat(
                event["exchange_timestamp"].replace("Z", "+00:00")
            )
            if stamp.tzinfo is None:
                return "UNKNOWN_TIMESTAMP"

            age = (now - stamp.astimezone(timezone.utc)).total_seconds()

            if age < -60:
                return "CLOCK_SKEW"
            if age <= 15:
                return "FRESH"
            return "STALE"
        except (KeyError, TypeError, ValueError):
            return "UNKNOWN_TIMESTAMP"

    async def connect(self, websocket):
        await websocket.accept()
        async with self._lock:
            self.clients.add(websocket)
            self._client_connected_at[websocket] = datetime.now(timezone.utc)

    async def disconnect(self, websocket):
        async with self._lock:
            self.clients.discard(websocket)
            self._client_connected_at.pop(websocket, None)

    async def publish(self, tick):
        """Reject stale live ticks; allow explicitly delayed historical replay."""
        async with self._lock:
            if tick.freshness == "CLOCK_SKEW" or (
                tick.freshness == "STALE" and not tick.delayed
            ):
                self._metrics["rejected_stale_events"] += 1
                return False

            previous = self.latest.get(tick.symbol)
            if previous and tick.exchange_timestamp <= previous.exchange_timestamp:
                self._metrics["rejected_out_of_order_events"] += 1
                return False

            self.latest[tick.symbol] = tick
            self._metrics["accepted_events"] += 1

            self._last_event = {
                "symbol": tick.symbol,
                "source": tick.source,
                "exchange_timestamp": tick.exchange_timestamp.isoformat(),
                "received_timestamp": tick.received_timestamp.isoformat(),
                "delayed": bool(tick.delayed),
                "freshness": tick.freshness,
                "data_classification": getattr(
                    tick, "data_classification", "UNKNOWN_SOURCE"
                ),
            }
            clients = list(self.clients)

        payload = {
            "type": "market_tick",
            "symbol": tick.symbol,
            "last_price": tick.last_price,
            "exchange_timestamp": tick.exchange_timestamp.isoformat(),
            "received_timestamp": tick.received_timestamp.isoformat(),
            "source": tick.source,
            "delayed": tick.delayed,
            "freshness": tick.freshness,
            "data_classification": getattr(
                tick, "data_classification", "UNKNOWN_SOURCE"
            ),
            "read_only": True,
            "real_orders_enabled": False,
        }

        for ws in clients:
            try:
                await ws.send_json(payload)
            except Exception:
                async with self._lock:
                    self._metrics["broadcast_failures"] += 1
                    self.clients.discard(ws)
                    self._client_connected_at.pop(ws, None)

        return True

    async def clear(self, symbol=None):
        async with self._lock:
            if symbol is None:
                self.latest.clear()
                self._last_event = None
            else:
                key = symbol.upper()
                self.latest.pop(key, None)
                if self._last_event and self._last_event["symbol"] == key:
                    self._last_event = None

            self._metrics["heartbeat_messages_sent"] = 0

    def latest_snapshot(self, symbol=None):
        now = datetime.now(timezone.utc)

        selected = (
            {symbol.upper(): self.latest[symbol.upper()]}
            if symbol and symbol.upper() in self.latest
            else self.latest
        )

        events = {}
        for key, tick in selected.items():
            event = {
                "symbol": tick.symbol,
                "last_price": tick.last_price,
                "exchange_timestamp": tick.exchange_timestamp.isoformat(),
                "received_timestamp": tick.received_timestamp.isoformat(),
                "source": tick.source,
                "delayed": bool(tick.delayed),
            }

            events[key] = {
                "symbol": tick.symbol,
                "last_price": tick.last_price,
                "exchange_timestamp": tick.exchange_timestamp.isoformat(),
                "received_timestamp": tick.received_timestamp.isoformat(),
                "source": tick.source,
                "freshness": self._current_freshness(event, now),
                "data_classification": getattr(
                    tick, "data_classification", "UNKNOWN_SOURCE"
                ),
                "read_only": True,
            }

        return {
            "status": "AVAILABLE" if events else "OFFLINE_NO_EVENTS",
            "events": events,
            "read_only": True,
            "real_orders_enabled": False,
        }

    def status(self):
        now = datetime.now(timezone.utc)
        latest_age = None
        last_event = None

        if self._last_event:
            last_event = dict(self._last_event)
            try:
                stamp = datetime.fromisoformat(
                    last_event["exchange_timestamp"].replace("Z", "+00:00")
                )
                if stamp.tzinfo is not None:
                    latest_age = round(
                        (now - stamp.astimezone(timezone.utc)).total_seconds(), 3
                    )
            except (TypeError, ValueError):
                pass

            last_event["freshness"] = self._current_freshness(
                last_event, now
            )

        return {
            "connected_clients": len(self.clients),
            "symbols_cached": len(self.latest),
            "heartbeat_interval_seconds": 20,
            "oldest_client_connection_age_seconds": (
                round(
                    min(
                        (now - stamp).total_seconds()
                        for stamp in self._client_connected_at.values()
                    ),
                    3,
                )
                if self._client_connected_at
                else None
            ),
            "metrics": dict(self._metrics),
            "last_event": last_event,
            "latest_event_age_seconds": latest_age,
            "diagnostics_scope": "IN_PROCESS_READ_ONLY_STREAM",
            "real_orders_enabled": False,
        }
