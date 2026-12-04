"""V8.0 educational candlestick pattern detection for completed OHLCV candles."""
from __future__ import annotations
from datetime import datetime
from math import isfinite
from typing import Any

TIMEFRAMES = {
    "1m": 60, "5m": 300, "10m": 600, "15m": 900,
    "30m": 1800, "60m": 3600,
}

def _parse_time(value: Any) -> datetime:
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("timestamp must include a timezone offset")
    return dt

def _validated(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(rows) < 3:
        raise ValueError("at least 3 OHLC rows are required")
    result = []
    previous = None
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"row {index} must be an object")
        missing = [k for k in ("timestamp", "open", "high", "low", "close") if k not in row]
        if missing:
            raise ValueError(f"row {index}: missing fields: {', '.join(missing)}")
        dt = _parse_time(row["timestamp"])
        if previous is not None and dt <= previous:
            raise ValueError("timestamps must be strictly increasing without duplicates")
        previous = dt
        o,h,l,c = (float(row[k]) for k in ("open","high","low","close"))
        if not all(isfinite(v) and v > 0 for v in (o,h,l,c)):
            raise ValueError(f"row {index}: OHLC values must be finite and positive")
        if h < max(o,c) or l > min(o,c) or h < l:
            raise ValueError(f"row {index}: invalid OHLC relationship")
        volume = row.get("volume")
        if volume is not None and (not isfinite(float(volume)) or float(volume) < 0):
            raise ValueError(f"row {index}: volume must be finite and non-negative")
        result.append({"timestamp": dt, "open":o,"high":h,"low":l,"close":c,
                       "volume": float(volume) if volume is not None else None})
    return result

def _aggregate(rows: list[dict[str, Any]], base_seconds: int, target_seconds: int):
    if target_seconds < base_seconds or target_seconds % base_seconds:
        raise ValueError("requested timeframe must be an integer multiple of base interval")
    buckets: dict[int, list[dict[str, Any]]] = {}
    for row in rows:
        epoch = int(row["timestamp"].timestamp())
        key = epoch - epoch % target_seconds
        buckets.setdefault(key, []).append(row)
    output = []
    expected = target_seconds // base_seconds
    for key, group in sorted(buckets.items()):
        # Never fabricate missing bars or label a partial bucket as a completed candle.
        if len(group) != expected:
            continue
        if any(int(group[i]["timestamp"].timestamp()) - int(group[i-1]["timestamp"].timestamp()) != base_seconds
               for i in range(1, len(group))):
            continue
        volume_values = [x["volume"] for x in group]
        output.append({
            "timestamp": group[0]["timestamp"].isoformat(),
            "open": group[0]["open"], "high": max(x["high"] for x in group),
            "low": min(x["low"] for x in group), "close": group[-1]["close"],
            "volume": sum(volume_values) if all(v is not None for v in volume_values) else None,
        })
    return output

def _candle(c):
    rng = max(c["high"] - c["low"], 1e-12)
    body = abs(c["close"] - c["open"])
    return {"body": body, "range": rng, "upper": c["high"] - max(c["open"],c["close"]),
            "lower": min(c["open"],c["close"]) - c["low"], "bull": c["close"] > c["open"],
            "bear": c["close"] < c["open"], "body_ratio": body/rng}

def _detect(rows):
    if not rows: return []
    out=[]
    def add(name, bias, count, explanation):
        out.append({"name":name,"bias":bias,"candles":count,"status":"COMPLETED",
                    "explanation":explanation,"is_trade_signal":False})
    a=_candle(rows[-1])
    last=rows[-1]
    if a["body_ratio"] <= .12:
        add("Doji","NEUTRAL",1,"Small real body relative to the full candle range; indicates indecision.")
    elif a["lower"] >= max(a["body"]*2, a["range"]*.45) and a["upper"] <= a["range"]*.2:
        add("Hammer-shaped candle","POTENTIALLY_BULLISH",1,"Long lower shadow and small upper shadow; context is required.")
    elif a["upper"] >= max(a["body"]*2, a["range"]*.45) and a["lower"] <= a["range"]*.2:
        add("Shooting-star-shaped candle","POTENTIALLY_BEARISH",1,"Long upper shadow and small lower shadow; context is required.")
    if len(rows)>=2:
        p=rows[-2]; b=_candle(p)
        if b["bear"] and a["bull"] and last["open"] <= p["close"] and last["close"] >= p["open"]:
            add("Bullish Engulfing","POTENTIALLY_BULLISH",2,"Latest bullish real body engulfs the previous bearish real body.")
        if b["bull"] and a["bear"] and last["open"] >= p["close"] and last["close"] <= p["open"]:
            add("Bearish Engulfing","POTENTIALLY_BEARISH",2,"Latest bearish real body engulfs the previous bullish real body.")
        if a["body"] < b["body"]*.6 and min(last["open"],last["close"]) > min(p["open"],p["close"]) and max(last["open"],last["close"]) < max(p["open"],p["close"]):
            add("Harami-shaped formation","NEUTRAL",2,"Latest real body is inside the previous real body.")
    if len(rows)>=3:
        x,y,z=rows[-3:]
        cx,cy,cz=map(_candle,(x,y,z))
        midpoint=(x["open"]+x["close"])/2
        if cx["bear"] and cx["body_ratio"]>.5 and cy["body"]<cx["body"]*.6 and cz["bull"] and z["close"]>midpoint:
            add("Morning Star","POTENTIALLY_BULLISH",3,"Three-candle reversal-shaped formation; prior trend and confirmation matter.")
        if cx["bull"] and cx["body_ratio"]>.5 and cy["body"]<cx["body"]*.6 and cz["bear"] and z["close"]<midpoint:
            add("Evening Star","POTENTIALLY_BEARISH",3,"Three-candle reversal-shaped formation; prior trend and confirmation matter.")
        if all(_candle(r)["bull"] for r in (x,y,z)) and x["close"]<y["close"]<z["close"]:
            add("Three White Soldiers","POTENTIALLY_BULLISH",3,"Three consecutive rising bullish candles.")
        if all(_candle(r)["bear"] for r in (x,y,z)) and x["close"]>y["close"]>z["close"]:
            add("Three Black Crows","POTENTIALLY_BEARISH",3,"Three consecutive declining bearish candles.")
    return out

def analyze_candlestick_timeframes(rows: list[dict[str, Any]], base_interval_seconds: int,
                                   requested_timeframes: list[str] | None = None) -> dict[str, Any]:
    if base_interval_seconds not in TIMEFRAMES.values():
        raise ValueError("base_interval_seconds must be one of 60, 300, 600, 900, 1800 or 3600")
    clean=_validated(rows)
    selected=requested_timeframes or ["1m","5m","10m","15m","30m","60m"]
    if not selected or any(tf not in TIMEFRAMES for tf in selected):
        raise ValueError("timeframes must be selected from 1m, 5m, 10m, 15m, 30m, 60m")
    results={}
    for tf in selected:
        seconds=TIMEFRAMES[tf]
        if seconds < base_interval_seconds or seconds % base_interval_seconds:
            results[tf]={"status":"UNAVAILABLE_FROM_BASE_INTERVAL","candles_analyzed":0,"patterns":[]}
            continue
        bars=_aggregate(clean,base_interval_seconds,seconds)
        results[tf]={"status":"READY" if len(bars)>=3 else "INSUFFICIENT_COMPLETED_CANDLES",
                     "candles_analyzed":len(bars),"latest_candle_timestamp":bars[-1]["timestamp"] if bars else None,
                     "patterns":_detect(bars) if len(bars)>=3 else []}
    return {
        "engine":"V8.0_CANDLESTICK_PATTERN_RESEARCH",
        "timeframes":results,
        "data_basis":"USER_SUPPLIED_OHLCV",
        "incomplete_buckets_discarded":True,
        "missing_candles_fabricated":False,
        "source_authenticity":"NOT_VERIFIED",
        "classification":"EDUCATIONAL_PATTERN_DETECTION_ONLY",
        "is_trade_signal":False,"investment_advice":False,"real_orders_enabled":False,"paper_only":True,
        "limitations":["Patterns are descriptive formations, not predictions or trade instructions.",
                      "Prior trend, volume and subsequent confirmation require separate context.",
                      "Only complete aggregated candles are evaluated; missing intervals are not filled.",
                      "Input source and exchange authenticity are not verified."]
    }
