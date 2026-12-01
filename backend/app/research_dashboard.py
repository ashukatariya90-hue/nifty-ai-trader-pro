"""V7.7 descriptive historical research dashboard; no forecasts or trade signals."""
from __future__ import annotations
from math import isfinite
from statistics import mean, median, pstdev
from typing import Any
from .data_quality import assess_dataset_quality

def build_research_dashboard(rows: list[dict[str, Any]], interval_seconds: int | None = None,
                             dataset_label: str | None = None) -> dict[str, Any]:
    """Summarize supplied OHLC(V) observations after structural validation."""
    quality = assess_dataset_quality(rows, interval_seconds=interval_seconds,
                                     dataset_label=dataset_label)
    closes = [float(row["close"]) for row in rows]
    highs = [float(row["high"]) for row in rows]
    lows = [float(row["low"]) for row in rows]
    opens = [float(row["open"]) for row in rows]
    changes = [(closes[i] / closes[i - 1] - 1.0) * 100.0
               for i in range(1, len(closes))]
    peak = closes[0]
    max_drawdown_pct = 0.0
    for value in closes:
        peak = max(peak, value)
        max_drawdown_pct = max(max_drawdown_pct, (peak - value) / peak * 100.0)
    ranges_pct = [(highs[i] - lows[i]) / opens[i] * 100.0
                  for i in range(len(rows))]
    volumes = [float(row["volume"]) for row in rows
               if row.get("volume") not in (None, "")]

    def rounded(value: float | None, digits: int = 4):
        return round(value, digits) if value is not None and isfinite(value) else None

    return {
        "engine": "V7.7_HISTORICAL_RESEARCH_DASHBOARD",
        "dataset_quality": quality,
        "price_statistics": {
            "first_close": rounded(closes[0]), "last_close": rounded(closes[-1]),
            "minimum_low": rounded(min(lows)), "maximum_high": rounded(max(highs)),
            "mean_close": rounded(mean(closes)), "median_close": rounded(median(closes)),
            "supplied_period_change_pct": rounded((closes[-1] / closes[0] - 1) * 100),
        },
        "observation_statistics": {
            "return_observations": len(changes),
            "mean_bar_change_pct": rounded(mean(changes)) if changes else None,
            "median_bar_change_pct": rounded(median(changes)) if changes else None,
            "bar_change_population_stddev_pct": rounded(pstdev(changes)) if changes else None,
            "largest_positive_bar_change_pct": rounded(max(changes)) if changes else None,
            "largest_negative_bar_change_pct": rounded(min(changes)) if changes else None,
            "maximum_close_to_prior_peak_decline_pct": rounded(max_drawdown_pct),
            "mean_high_low_range_pct_of_open": rounded(mean(ranges_pct)),
        },
        "volume_statistics": {
            "rows_with_volume": len(volumes),
            "mean_volume": rounded(mean(volumes)) if volumes else None,
            "median_volume": rounded(median(volumes)) if volumes else None,
            "volume_total": rounded(sum(volumes)) if volumes else None,
            "classification": quality["volume_status"],
        },
        "data_basis": "USER_SUPPLIED_HISTORICAL_ROWS",
        "classification": "DESCRIPTIVE_HISTORICAL_STATISTICS_ONLY",
        "is_forecast": False, "is_trade_signal": False,
        "real_orders_enabled": False, "paper_only": True,
        "limitations": [
            "Statistics describe only the rows supplied in this request.",
            "Structure validation does not authenticate exchange origin or licensing.",
            "No missing candles or values are fabricated.",
            "No forecast, BUY/SELL instruction, strategy recommendation or order is produced.",
        ],
    }
