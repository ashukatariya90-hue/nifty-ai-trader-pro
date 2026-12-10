"""Independent GTI-inspired descriptive market-structure research."""
from __future__ import annotations
from collections import defaultdict
from datetime import datetime, timezone
from math import isfinite
from statistics import median
from typing import Any

def _stamp(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z","+00:00"))
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
    except (TypeError,ValueError):
        try:
            return datetime.strptime(value[:10],"%Y-%m-%d").replace(tzinfo=timezone.utc)
        except (TypeError,ValueError): raise ValueError("timestamps must be ISO-8601 or YYYY-MM-DD")

def _num(row: dict[str,Any], key: str, index: int) -> float:
    try: value=float(row[key])
    except (KeyError,TypeError,ValueError): raise ValueError(f"row {index}: {key} must be numeric")
    if not isfinite(value): raise ValueError(f"row {index}: {key} must be finite")
    return value

def _profiles(rows: list[dict], tick: float, weekly: bool) -> list[dict]:
    groups=defaultdict(lambda:defaultdict(float))
    for row in rows:
        stamp=_stamp(row["timestamp"])
        if weekly:
            iso=stamp.isocalendar(); period=f"{iso.year}-W{iso.week:02d}"
        else: period=stamp.date().isoformat()
        typical=(row["high"]+row["low"]+row["close"])/3
        groups[period][round(round(typical/tick)*tick,6)]+=row["volume"]
    out=[]
    for period,profile in sorted(groups.items()):
        if not profile or sum(profile.values())<=0: out.append({"period":period,"poc":None,"status":"UNAVAILABLE_ZERO_VOLUME"})
        else:
            price,vol=max(profile.items(),key=lambda x:(x[1],-x[0]))
            out.append({"period":period,"poc":round(price,4),"volume_at_poc":round(vol,2),"status":"OHLCV_TYPICAL_PRICE_PROXY"})
    return out

def analyze_ghost_trade_research(rows: list[dict[str,Any]]) -> dict[str,Any]:
    if len(rows)<30: raise ValueError("at least 30 timestamped OHLCV candles are required")
    clean=[]; prior=None
    for i,raw in enumerate(rows):
        if not isinstance(raw,dict): raise ValueError(f"row {i}: expected an object")
        stamp=str(raw.get("timestamp") or raw.get("date") or "")
        if not stamp: raise ValueError(f"row {i}: timestamp is required")
        parsed=_stamp(stamp)
        if prior is not None and parsed<prior: raise ValueError("rows must be in chronological order")
        prior=parsed
        o,h,l,c=(_num(raw,k,i) for k in ("open","high","low","close")); v=_num(raw,"volume",i)
        if min(o,h,l,c)<=0 or v<0: raise ValueError(f"row {i}: prices must be positive and volume non-negative")
        if l>min(o,c) or h<max(o,c) or l>h: raise ValueError(f"row {i}: invalid OHLC relationship")
        clean.append({"timestamp":stamp,"open":o,"high":h,"low":l,"close":c,"volume":v})
    ranges=[r["high"]-r["low"] for r in clean]; tr=[]
    for i,r in enumerate(clean):
        prev=clean[i-1]["close"] if i else r["close"]
        tr.append(max(r["high"]-r["low"],abs(r["high"]-prev),abs(r["low"]-prev)))
    atr=sum(tr[-14:])/min(14,len(tr)); tick=max(.05,atr*.08); width=max(.05,atr*.22)
    zones=[]
    for i in range(2,len(clean)-2):
        r=clean[i]; win=clean[i-2:i+3]
        demand=r["low"]<=min(x["low"] for x in win) and any(clean[j]["close"]>r["high"] for j in range(i+1,min(i+4,len(clean))))
        supply=r["high"]>=max(x["high"] for x in win) and any(clean[j]["close"]<r["low"] for j in range(i+1,min(i+4,len(clean))))
        if demand: kind,lo,hi="DEMAND",r["low"],r["low"]+width
        elif supply: kind,lo,hi="SUPPLY",r["high"]-width,r["high"]
        else: continue
        z=next((z for z in zones if z["type"]==kind and not(hi<z["lower"] or lo>z["upper"])),None)
        if z: z["lower"]=min(z["lower"],lo); z["upper"]=max(z["upper"],hi); z["indices"].append(i)
        else: zones.append({"type":kind,"lower":lo,"upper":hi,"indices":[i]})
    for z in zones:
        idx=max(z["indices"]); touches=sum(1 for r in clean if r["low"]<=z["upper"] and r["high"]>=z["lower"])
        z.update({"lower":round(z["lower"],4),"upper":round(z["upper"],4),"touches":touches,
          "retests_after_creation":sum(1 for r in clean[idx+1:] if r["low"]<=z["upper"] and r["high"]>=z["lower"]),
          "last_pivot_at":clean[idx]["timestamp"],"available_index":idx,"strength":"STRONG" if touches>=4 else "MODERATE" if touches>=2 else "FRESH"})
        del z["indices"]
    zones=sorted(zones,key=lambda z:z["last_pivot_at"],reverse=True)[:10]
    events=[]
    for i,r in enumerate(clean):
        if i<20: continue
        bv=median(x["volume"] for x in clean[i-20:i]); br=median(ranges[i-20:i])
        vr=r["volume"]/bv if bv>0 else None; rr=ranges[i]/br if br>0 else None
        body=abs(r["close"]-r["open"]); uw=r["high"]-max(r["open"],r["close"]); lw=min(r["open"],r["close"])-r["low"]
        ad=any(z.get("available_index",-1)<i and z["type"]=="DEMAND" and r["low"]<=z["upper"] and r["high"]>=z["lower"] for z in zones)
        su=any(z.get("available_index",-1)<i and z["type"]=="SUPPLY" and r["low"]<=z["upper"] and r["high"]>=z["lower"] for z in zones)
        tags=[]
        if vr is not None and rr is not None and vr>=1.8 and rr>=1.25: tags.append("YELLOW_UNUSUAL_ACTIVITY")
        if ad and r["close"]>r["open"] and lw>=max(body,tick): tags.append("BLUE_DEMAND_RESPONSE")
        if su and r["close"]<r["open"] and uw>=max(body,tick): tags.append("BLACK_SUPPLY_RESPONSE")
        if tags: events.append({"timestamp":r["timestamp"],"close":round(r["close"],4),"tags":tags,
          "volume_vs_prior_20_median":round(vr,3) if vr is not None else None,
          "range_vs_prior_20_median":round(rr,3) if rr is not None else None})
    for z in zones: z.pop("available_index",None)
    last=clean[-1]
    d=any(z["type"]=="DEMAND" and z["lower"]<=last["close"] for z in zones)
    s=any(z["type"]=="SUPPLY" and z["upper"]>=last["close"] for z in zones)
    context="BETWEEN_DEMAND_AND_SUPPLY_ZONES" if d and s else "PRICE_ABOVE_DEMAND_ZONE" if d else "PRICE_BELOW_SUPPLY_ZONE" if s else "STRUCTURE_UNCLEAR"
    return {"engine":"V9_INDEPENDENT_GTI_INSPIRED_RESEARCH","classification":"DESCRIPTIVE_OHLCV_RESEARCH_ONLY",
      "data_basis":"CALLER_SUPPLIED_TIMESTAMPED_OHLCV","observations":len(clean),"latest_close":round(last["close"],4),
      "structure_context":context,"demand_supply_zones":zones,"activity_events":events[-30:],
      "daily_poc":_profiles(clean,tick,False)[-10:],"weekly_poc":_profiles(clean,tick,True)[-10:],
      "poc_method":"CANDLE_TYPICAL_PRICE_WEIGHTED_BY_REPORTED_VOLUME; APPROXIMATE, NOT TRUE TICK-LEVEL VOLUME-AT-PRICE",
      "activity_method":"BLUE=INDEPENDENT_DEMAND_REJECTION; BLACK=INDEPENDENT_SUPPLY_REJECTION; YELLOW=VOLUME_AND_RANGE_EXPANSION",
      "limitations":["Independent educational implementation; not the proprietary Ghost Trade Indicator.",
      "Zones and activity tags are heuristic descriptions, not validated predictive signals.",
      "POC is an OHLCV typical-price proxy; true volume-at-price requires granular trades or a volume profile.",
      "Caller-supplied data origin, licensing and freshness are not authenticated.",
      "PCR and options OI cannot be inferred from index OHLCV.",
      "No forecast, BUY/SELL instruction, order or real-money action is produced."],
      "is_forecast":False,"is_trade_signal":False,"real_orders_enabled":False,"paper_only":True}
