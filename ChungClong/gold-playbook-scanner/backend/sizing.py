"""Position sizing per the creator's 3-stage money management framework."""
from __future__ import annotations
from typing import Dict, Optional


def size_position(entry: float, stop: float, capital: float,
                  risk_pct: float, contract_oz: float = 1.0) -> Dict:
    """
    1R = capital * risk_pct. Position = 1R / risk_distance.
    For gold spot, 1 price point = $1 per oz.
    """
    risk_per_unit = abs(entry - stop)
    one_r = capital * risk_pct / 100.0
    if risk_per_unit == 0:
        return {"error": "risk distance is zero"}
    units_oz = one_r / risk_per_unit / contract_oz
    return {
        "risk_pct": risk_pct,
        "one_r_usd": round(one_r, 2),
        "risk_distance": round(risk_per_unit, 2),
        "position_oz": round(units_oz, 3),
        "position_lots": round(units_oz / 100, 4),  # 1 std lot = 100oz
    }


def sizing_table(entry: float, stop: float, target1: float,
                 capital: float) -> Dict:
    """Return sizing across the 3 money-management stages."""
    rows = {}
    plans = {
        "2% (階段二/穩陣)": 2.0,
        "5% (中性)": 5.0,
        "10% (階段一/進取)": 10.0,
    }
    rr = None
    if entry and stop and target1:
        rd = abs(entry - stop)
        if rd:
            rr = round(abs(target1 - entry) / rd, 2)
    for label, pct in plans.items():
        s = size_position(entry, stop, capital, pct)
        if "error" not in s and target1:
            s["target_profit_usd"] = round(abs(target1 - entry) * s["position_oz"], 2)
            s["stop_loss_usd"] = round(s["one_r_usd"], 2)
        rows[label] = s
    return {"capital": capital, "rr1": rr, "plans": rows}

