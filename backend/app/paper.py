from datetime import datetime, timezone
from uuid import uuid4
import json
import os
import sqlite3
from pathlib import Path
import math


class PaperLedger:
    """Educational paper ledger; never routes broker orders."""

    def __init__(self, initial_balance=500000, fee_bps=10, max_order_notional_fraction=0.20,
                 max_position_exposure_fraction=0.50, daily_loss_limit_fraction=0.02, db_path=None):
        if initial_balance <= 0:
            raise ValueError("initial_balance must be positive")
        if fee_bps < 0 or fee_bps > 1000:
            raise ValueError("fee_bps must be between 0 and 1000")
        if not 0 < max_order_notional_fraction <= 1:
            raise ValueError("max_order_notional_fraction must be in (0, 1]")
        if not 0 < max_position_exposure_fraction <= 1:
            raise ValueError("max_position_exposure_fraction must be in (0, 1]")
        if not 0 < daily_loss_limit_fraction <= 1:
            raise ValueError("daily_loss_limit_fraction must be in (0, 1]")
        self.initial_balance = float(initial_balance)
        self.fee_bps = float(fee_bps)
        self.max_order_notional = self.initial_balance * max_order_notional_fraction
        self.max_position_exposure_fraction = float(max_position_exposure_fraction)
        self.daily_loss_limit_fraction = float(daily_loss_limit_fraction)
        self.max_total_position_exposure = self.initial_balance * self.max_position_exposure_fraction
        self.daily_loss_limit = self.initial_balance * self.daily_loss_limit_fraction
        self.cash = float(initial_balance)
        self.orders, self.positions, self.fills = [], {}, []
        self.realized_pnl = 0.0
        self.daily_realized_pnl = {}
        self.market_prices = {}
        self.market_price_metadata = {}
        self._client_order_ids = {}
        configured_path = db_path if db_path is not None else os.getenv("PAPER_LEDGER_DB_PATH", ":memory:")
        self.db_path = str(configured_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.db_path, check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS paper_ledger_state (id INTEGER PRIMARY KEY CHECK (id=1), payload TEXT NOT NULL, updated_at TEXT NOT NULL)")
        self._db.commit()
        self._load_state()

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _today_key():
        return datetime.now(timezone.utc).date().isoformat()

    def _today_realized_pnl(self):
        return float(self.daily_realized_pnl.get(self._today_key(), 0.0))

    def _state_payload(self):
        return {
            "initial_balance": self.initial_balance, "fee_bps": self.fee_bps,
            "max_order_notional": self.max_order_notional,
            "max_position_exposure_fraction": self.max_position_exposure_fraction,
            "daily_loss_limit_fraction": self.daily_loss_limit_fraction,
            "cash": self.cash, "orders": self.orders, "positions": self.positions,
            "fills": self.fills, "realized_pnl": self.realized_pnl,
            "daily_realized_pnl": self.daily_realized_pnl,
            "market_prices": self.market_prices,
            "market_price_metadata": self.market_price_metadata,
            "client_order_ids": self._client_order_ids,
        }

    def _persist(self):
        payload = json.dumps(self._state_payload(), separators=(",", ":"), allow_nan=False)
        self._db.execute(
            "INSERT INTO paper_ledger_state (id, payload, updated_at) VALUES (1, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at",
            (payload, self._now()))
        self._db.commit()

    def _load_state(self):
        row = self._db.execute("SELECT payload FROM paper_ledger_state WHERE id=1").fetchone()
        if not row:
            self._persist()
            return
        state = json.loads(row[0])
        if float(state["initial_balance"]) != self.initial_balance or float(state["fee_bps"]) != self.fee_bps:
            raise ValueError("stored paper ledger configuration differs from configured initial balance or fee policy")
        if float(state.get("max_position_exposure_fraction", self.max_position_exposure_fraction)) != self.max_position_exposure_fraction or float(state.get("daily_loss_limit_fraction", self.daily_loss_limit_fraction)) != self.daily_loss_limit_fraction:
            raise ValueError("stored paper ledger risk configuration differs from configured risk policy")
        self.max_order_notional = float(state["max_order_notional"])
        self.cash = float(state["cash"])
        self.orders, self.positions, self.fills = list(state["orders"]), dict(state["positions"]), list(state["fills"])
        self.realized_pnl = float(state["realized_pnl"])
        self.daily_realized_pnl = dict(state.get("daily_realized_pnl", {}))
        self.market_prices = dict(state.get("market_prices", {}))
        self.market_price_metadata = dict(state.get("market_price_metadata", {}))
        self._client_order_ids = dict(state["client_order_ids"])

    def submit(self, side, quantity, reference_price, symbol="NIFTY", client_order_id=None):
        side, symbol = str(side).upper(), str(symbol).upper().strip()
        if side not in {"BUY", "SELL"}:
            raise ValueError("side must be BUY or SELL")
        if not symbol or len(symbol) > 40:
            raise ValueError("symbol must contain 1 to 40 characters")
        if isinstance(quantity, bool) or int(quantity) != quantity or quantity <= 0 or quantity > 100000:
            raise ValueError("quantity must be a positive integer no greater than 100000")
        if isinstance(reference_price, bool) or not math.isfinite(float(reference_price)) or float(reference_price) <= 0:
            raise ValueError("reference_price must be a finite positive number")
        if int(quantity) * float(reference_price) > self.max_order_notional:
            raise ValueError("order exceeds configured paper notional limit")
        if client_order_id:
            client_order_id = str(client_order_id).strip()
            if len(client_order_id) > 80:
                raise ValueError("client_order_id must be at most 80 characters")
            existing = self._client_order_ids.get(client_order_id)
            if existing:
                return dict(self._get_order(existing))
        order = {
            "order_id": str(uuid4()), "client_order_id": client_order_id, "symbol": symbol,
            "side": side, "quantity": int(quantity), "reference_price": float(reference_price),
            "status": "ACCEPTED", "created_at": self._now(), "updated_at": self._now(),
            "filled_quantity": 0, "average_fill_price": None, "fees": 0.0,
            "message": "Accepted for paper simulation only."
        }
        self.orders.append(order)
        if client_order_id:
            self._client_order_ids[client_order_id] = order["order_id"]
        self._persist()
        return dict(order)

    def _get_order(self, order_id):
        for order in self.orders:
            if order["order_id"] == order_id:
                return order
        raise KeyError("paper order not found")

    def fill(self, order_id, fill_price=None):
        order = self._get_order(order_id)
        if order["status"] != "ACCEPTED":
            raise ValueError("only ACCEPTED paper orders can be filled")
        price = float(fill_price if fill_price is not None else order["reference_price"])
        if not math.isfinite(price) or price <= 0:
            raise ValueError("fill_price must be a finite positive number")
        qty, symbol, side = order["quantity"], order["symbol"], order["side"]
        gross, fee = qty * price, qty * price * self.fee_bps / 10000.0
        # Recheck the actual execution value: a fill price can differ from the
        # submitted reference price and must not bypass the order cap.
        if gross > self.max_order_notional + 1e-9:
            raise ValueError("actual fill exceeds configured paper order notional limit")
        position = self.positions.get(symbol, {"quantity": 0, "average_price": 0.0})
        if side == "BUY":
            if self._today_realized_pnl() <= -self.daily_loss_limit:
                raise ValueError("daily paper loss limit reached; new BUY fills are paused")
            exposure = sum(float(p["quantity"]) * float(p["average_price"]) for p in self.positions.values())
            if exposure + gross > self.max_total_position_exposure + 1e-9:
                raise ValueError("maximum total paper position exposure would be exceeded")
            if gross + fee > self.cash + 1e-9:
                raise ValueError("insufficient virtual cash for fill including fees")
            new_qty = position["quantity"] + qty
            avg = (position["quantity"] * position["average_price"] + gross + fee) / new_qty
            self.cash -= gross + fee
            position = {"quantity": new_qty, "average_price": avg}
        else:
            if qty > position["quantity"]:
                raise ValueError("insufficient paper position quantity to sell")
            self.cash += gross - fee
            realized = (price - position["average_price"]) * qty - fee
            self.realized_pnl += realized
            key = self._today_key()
            self.daily_realized_pnl[key] = round(float(self.daily_realized_pnl.get(key, 0.0)) + realized, 8)
            new_qty = position["quantity"] - qty
            position = {"quantity": new_qty, "average_price": position["average_price"] if new_qty else 0.0}
        self.positions[symbol] = position
        # A fill changes quantity/cost basis; an earlier mark must not be reused.
        self.market_prices.pop(symbol, None)
        self.market_price_metadata.pop(symbol, None)
        order.update({"status": "FILLED", "filled_quantity": qty, "average_fill_price": price,
                      "fees": round(fee, 2), "updated_at": self._now(),
                      "message": "Filled in paper ledger; no broker order was sent."})
        self.fills.append({"fill_id": str(uuid4()), "order_id": order_id, "symbol": symbol,
                           "side": side, "quantity": qty, "price": price, "gross_value": round(gross, 2),
                           "fees": round(fee, 2), "timestamp": self._now(),
                           "classification": "SIMULATED_PAPER_FILL"})
        self._persist()
        return dict(order)

    def cancel(self, order_id):
        order = self._get_order(order_id)
        if order["status"] != "ACCEPTED":
            raise ValueError("only ACCEPTED paper orders can be cancelled")
        order.update({"status": "CANCELLED", "updated_at": self._now(),
                      "message": "Cancelled in paper ledger; no broker order was sent."})
        self._persist()
        return dict(order)

    def record(self, side, quantity, reference_price):
        order = self.submit(side, quantity, reference_price)
        if order["status"] == "ACCEPTED":
            self.fill(order["order_id"])
        result = dict(self._get_order(order["order_id"]))
        result["status"] = "SIMULATED_ONLY"
        return result

    def update_market_prices(self, prices, source, timestamp):
        """Record externally supplied marks with provenance and timestamp.

        No feed is fetched here. Marks older than 120 seconds or timestamped
        in the future are rejected. A fill invalidates the symbol's prior mark.
        """
        if not isinstance(prices, dict) or not prices:
            raise ValueError("prices must be a non-empty symbol-to-price dictionary")
        source = str(source or "").strip()
        if not source or len(source) > 80:
            raise ValueError("source must contain 1 to 80 characters")
        try:
            marked_at = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            raise ValueError("timestamp must be an ISO-8601 timestamp with timezone")
        if marked_at.tzinfo is None:
            raise ValueError("timestamp must include a timezone")
        now = datetime.now(timezone.utc)
        age = (now - marked_at.astimezone(timezone.utc)).total_seconds()
        if age < -5:
            raise ValueError("timestamp cannot be in the future")
        if age > 120:
            raise ValueError("market mark is stale; timestamp must be within 120 seconds")
        updated = {}
        for symbol, raw_price in prices.items():
            key = str(symbol).upper().strip()
            if not key or len(key) > 40 or isinstance(raw_price, bool):
                raise ValueError("each mark must have a valid symbol and finite positive price")
            price = float(raw_price)
            if not math.isfinite(price) or price <= 0:
                raise ValueError("each mark must have a valid symbol and finite positive price")
            if key not in self.positions or self.positions[key]["quantity"] <= 0:
                raise ValueError(f"cannot mark symbol without an open paper position: {key}")
            updated[key] = price
        for key, price in updated.items():
            self.market_prices[key] = price
            self.market_price_metadata[key] = {
                "source": source,
                "timestamp": marked_at.astimezone(timezone.utc).isoformat(),
            }
        self._persist()
        return {key: {"price": self.market_prices[key], **self.market_price_metadata[key]} for key in updated}

    def snapshot(self):
        exposure = sum(float(p["quantity"]) * float(p["average_price"]) for p in self.positions.values())
        today_pnl = self._today_realized_pnl()
        open_positions = {k: dict(v) for k, v in self.positions.items() if v["quantity"] != 0}
        unrealized_pnl = 0.0
        for symbol, position in open_positions.items():
            metadata = self.market_price_metadata.get(symbol, {})
            mark = self.market_prices.get(symbol)
            marked_at_text = metadata.get("timestamp")
            fresh = False
            if mark is not None and marked_at_text:
                try:
                    marked_at = datetime.fromisoformat(marked_at_text.replace("Z", "+00:00"))
                    age = (datetime.now(timezone.utc) - marked_at.astimezone(timezone.utc)).total_seconds()
                    fresh = 0 <= age <= 120
                except (TypeError, ValueError):
                    fresh = False
            if fresh:
                unrealized_pnl += (float(mark) - float(position["average_price"])) * int(position["quantity"])
        marked_positions = {}
        for symbol, position in open_positions.items():
            marked = dict(position)
            metadata = self.market_price_metadata.get(symbol, {})
            marked_at_text = metadata.get("timestamp")
            mark = self.market_prices.get(symbol)
            fresh = False
            if mark is not None and marked_at_text:
                try:
                    marked_at = datetime.fromisoformat(marked_at_text.replace("Z", "+00:00"))
                    age = (datetime.now(timezone.utc) - marked_at.astimezone(timezone.utc)).total_seconds()
                    fresh = 0 <= age <= 120
                except (TypeError, ValueError):
                    fresh = False
            marked["mark_price"] = mark if fresh else None
            marked["mark_source"] = metadata.get("source") if fresh else None
            marked["mark_timestamp"] = marked_at_text if fresh else None
            marked["unrealized_pnl"] = (round((float(mark) - float(position["average_price"])) * int(position["quantity"]), 2)
                                         if fresh else None)
            marked_positions[symbol] = marked
        return {
            "mode": "PAPER_ONLY", "classification": "SIMULATED_NOT_BROKER_EXECUTION",
            "initial_virtual_balance": self.initial_balance, "virtual_balance": round(self.cash, 2),
            "available_cash": round(self.cash, 2), "realized_pnl": round(self.realized_pnl, 2),
            "unrealized_pnl": round(unrealized_pnl, 2),
            "unrealized_pnl_complete": all(marked_positions[k]["mark_price"] is not None for k in open_positions),
            "fee_bps": self.fee_bps, "max_order_notional": round(self.max_order_notional, 2),
            "risk_controls": {
                "max_total_position_exposure": round(self.max_total_position_exposure, 2),
                "current_position_exposure_at_cost": round(exposure, 2),
                "daily_loss_limit": round(self.daily_loss_limit, 2),
                "daily_loss_limit_basis": "REALIZED_PNL_ONLY_UTC",
                "today_realized_pnl_utc": round(today_pnl, 2),
                "new_buy_fills_paused": today_pnl <= -self.daily_loss_limit,
                "classification": "SIMULATED_PAPER_RISK_LIMITS"},
            "positions": marked_positions,
            "orders": [dict(o) for o in self.orders], "fills": [dict(f) for f in self.fills],
            "real_orders_enabled": False,
            "persistence": {"engine": "SQLite", "enabled": self.db_path != ":memory:",
                            "database_path_configured": self.db_path != ":memory:",
                            "durability_note": "Survives process restarts when database_path is on a mounted persistent disk."}
        }
