# -*- coding: utf-8 -*-
"""
电力现货电厂数据分析纯计算辅助模块。

严格对齐前端 `SpotElectricityView.vue` / `spotCurveAlignment.js` 与后端 `spot_electricity.py` 的口径：
1. 市场大盘均价/极值/价差/负电价时点与天数统计；
2. 北海（#1~#3机）与香海（#1~#4机）售电量、现货电费（实时账单与日前测算）、合约差价电费、电量电费收入、加权均价及浮动率；
3. 两厂上网电量对日前/实时电价的全局与多日日内去均值波形相关系数 (Pearson r)；
4. 现货单价区间（<0 / [0,200) / [200,400) / >=400）上网电量分布与加权均价统计。
"""

from __future__ import annotations

import math
from datetime import date
from typing import Any, Collection, Dict, List, Optional, Sequence, Tuple

PRICE_INTERVAL_SPECS: List[Tuple[str, str, str]] = [
    ("neg", "[-100, 0)", "负电价 (<0)"),
    ("low", "[0, 200)", "低电价 [0, 200)"),
    ("mid", "[200, 400)", "常规基准 [200, 400)"),
    ("high", ">= 400", "高电价 (>=400)"),
]

PLANT_UNITS: Dict[str, Tuple[str, int]] = {
    "beihai": ("北海热电厂", 3),
    "xianghai": ("香海热电厂", 4),
}


def to_opt_float(val: Any) -> Optional[float]:
    """安全转为有限 float，空值或非有限数返回 None。"""
    if val is None or val == "":
        return None
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def sum_non_null(vals: Sequence[Any]) -> Optional[float]:
    """将序列中非空数值相加；全部为空返回 None。"""
    nums = [to_opt_float(v) for v in vals]
    valid = [n for n in nums if n is not None]
    if not valid:
        return None
    return round(sum(valid), 4)


def compute_pearson_correlation(xs: Sequence[float], ys: Sequence[float]) -> Optional[float]:
    """计算两组等长序列的皮尔逊相关系数 r（样本点不足 3 个或零方差返回 None）。"""
    n = len(xs)
    if n < 3 or len(ys) != n:
        return None
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    sum_xy = 0.0
    sum_x2 = 0.0
    sum_y2 = 0.0
    for x, y in zip(xs, ys):
        dx = x - mean_x
        dy = y - mean_y
        sum_xy += dx * dy
        sum_x2 += dx * dx
        sum_y2 += dy * dy
    if sum_x2 <= 1e-12 or sum_y2 <= 1e-12:
        return None
    r = sum_xy / math.sqrt(sum_x2 * sum_y2)
    return max(-1.0, min(1.0, r))


def evaluate_curve_alignment(
    rows: Sequence[Dict[str, Any]],
    sales_key: str,
    price_key: str,
) -> Dict[str, Any]:
    """计算电厂上网电量曲线与指定电价曲线的全局及多日日内去均值波形相关系数。"""
    qs: List[float] = []
    ps: List[float] = []
    day_map: Dict[str, List[Tuple[float, float]]] = {}

    for row in rows:
        q = to_opt_float(row.get(sales_key))
        p = to_opt_float(row.get(price_key))
        if q is None or p is None:
            continue
        day_key = str(row.get("trade_date") or "__single__")
        qs.append(q)
        ps.append(p)
        day_map.setdefault(day_key, []).append((q, p))

    if not qs:
        return {"valid_points": 0, "day_count": 0, "correlation": None, "intraday_correlation": None}

    global_corr = compute_pearson_correlation(qs, ps)
    intraday_corr: Optional[float] = None
    if len(day_map) > 1:
        q_dev: List[float] = []
        p_dev: List[float] = []
        for items in day_map.values():
            if len(items) < 2:
                continue
            mean_q = sum(x[0] for x in items) / len(items)
            mean_p = sum(x[1] for x in items) / len(items)
            for q_val, p_val in items:
                q_dev.append(q_val - mean_q)
                p_dev.append(p_val - mean_p)
        intraday_corr = compute_pearson_correlation(q_dev, p_dev)

    return {
        "valid_points": len(qs),
        "day_count": len(day_map),
        "correlation": round(global_corr, 4) if global_corr is not None else None,
        "intraday_correlation": round(intraday_corr, 4) if intraday_corr is not None else None,
    }


def _plant_all_units_sales(row: Dict[str, Any], plant: str, unit_count: int) -> Optional[float]:
    """与 spot_electricity.py 一致：仅当该厂全部机组售电量字段非空时才返回严密合计。"""
    vals = [to_opt_float(row.get(f"{plant}_unit{i}_sales")) for i in range(1, unit_count + 1)]
    if any(v is None for v in vals):
        return None
    return sum(v for v in vals if v is not None)


def _plant_contract_fee(row: Dict[str, Any], plant: str, unit_count: int) -> Optional[float]:
    """计算单时点电厂各机组中长期合约差价电费之和，任一机组缺量或缺价则返回 None。"""
    total = 0.0
    for i in range(1, unit_count + 1):
        qty = to_opt_float(row.get(f"{plant}_unit{i}_contract_quantity"))
        prc = to_opt_float(row.get(f"{plant}_unit{i}_contract_price"))
        if qty is None or prc is None:
            return None
        total += qty * prc
    return total


def normalize_spot_row(
    raw: Dict[str, Any],
    capped_dates: Optional[Collection[str]] = None,
) -> Dict[str, Any]:
    """将数据库记录标准化为统一字典，附带两厂严密合计、非空合计、价差及二级限价替换信息。"""
    trade_date_str = str(raw.get("trade_date") or "")
    da = to_opt_float(raw.get("day_ahead_price"))
    raw_rt = to_opt_float(raw.get("real_time_price"))
    bill_rt = to_opt_float(raw.get("bill_real_time_price"))
    is_capped = bool(capped_dates and trade_date_str in capped_dates and bill_rt is not None)
    rt = bill_rt if is_capped else raw_rt
    spread = round(rt - da, 4) if (da is not None and rt is not None) else None

    bh_strict = _plant_all_units_sales(raw, "beihai", 3)
    xh_strict = _plant_all_units_sales(raw, "xianghai", 4)
    bh_disp = sum_non_null([raw.get(f"beihai_unit{i}_sales") for i in range(1, 4)])
    xh_disp = sum_non_null([raw.get(f"xianghai_unit{i}_sales") for i in range(1, 5)])

    out = dict(raw)
    out.update({
        "trade_date_str": trade_date_str,
        "day_ahead_price": da,
        "real_time_price": rt,
        "raw_real_time_price": raw_rt,
        "is_price_capped": is_capped,
        "bill_real_time_price": bill_rt,
        "price_spread": spread,
        "beihai_total_sales": bh_strict,
        "xianghai_total_sales": xh_strict,
        "beihai_display_sales": bh_disp,
        "xianghai_display_sales": xh_disp,
        "total_display_sales": sum_non_null((bh_disp, xh_disp)),
        "beihai_contract_fee_pt": _plant_contract_fee(raw, "beihai", 3),
        "xianghai_contract_fee_pt": _plant_contract_fee(raw, "xianghai", 4),
    })
    return out


def compute_spot_window_summary(
    norm_rows: Sequence[Dict[str, Any]],
    window_start: date,
    window_end: date,
) -> Dict[str, Any]:
    """
    计算指定起止日期窗口内的市场大盘统计及北海/香海两厂结算指标与波形相关性。
    严格对齐 `spot_electricity.py /summary`：仅当完整覆盖预期 96*天数 点位且点位量价齐备时输出电费。
    """
    expected_points = max(0, (window_end - window_start).days + 1) * 96
    pt_count = len(norm_rows)

    da_list = [r["day_ahead_price"] for r in norm_rows if r["day_ahead_price"] is not None]
    rt_list = [r["real_time_price"] for r in norm_rows if r["real_time_price"] is not None]
    sp_list = [r["price_spread"] for r in norm_rows if r["price_spread"] is not None]

    da_neg_pts = sum(1 for v in da_list if v < 0)
    rt_neg_pts = sum(1 for v in rt_list if v < 0)
    da_neg_days = len({r["trade_date_str"] for r in norm_rows if r["day_ahead_price"] is not None and r["day_ahead_price"] < 0})
    rt_neg_days = len({r["trade_date_str"] for r in norm_rows if r["real_time_price"] is not None and r["real_time_price"] < 0})
    day_count = len({r["trade_date_str"] for r in norm_rows if r["trade_date_str"]})

    avg_da = round(sum(da_list) / len(da_list), 2) if da_list else None
    avg_rt = round(sum(rt_list) / len(rt_list), 2) if rt_list else None
    avg_spread = round(sum(sp_list) / len(sp_list), 2) if sp_list else None

    full_points = expected_points > 0 and pt_count == expected_points

    plants: Dict[str, Dict[str, Any]] = {}
    for plant, (plant_cn, _) in PLANT_UNITS.items():
        sales_key = f"{plant}_total_sales"
        disp_key = f"{plant}_display_sales"
        contract_key = f"{plant}_contract_fee_pt"

        strict_sales_pts = [r[sales_key] for r in norm_rows if r[sales_key] is not None]
        disp_sales_pts = [r[disp_key] for r in norm_rows if r[disp_key] is not None]
        # 账单完整对齐校验优先使用严密口径；若有非空分厂售电也供展示参考
        sales_complete = pt_count > 0 and len(strict_sales_pts) == pt_count
        sales_sum = sum(strict_sales_pts) if sales_complete else (sum(disp_sales_pts) if disp_sales_pts else None)

        bill_rt_ok = full_points and sales_complete and all(r["bill_real_time_price"] is not None for r in norm_rows)
        da_ok = full_points and sales_complete and all(r["day_ahead_price"] is not None for r in norm_rows)
        contract_ok = full_points and all(r[contract_key] is not None for r in norm_rows)

        spot_fee = sum(r[sales_key] * r["bill_real_time_price"] for r in norm_rows) if bill_rt_ok else None
        da_spot_fee = sum(r[sales_key] * r["day_ahead_price"] for r in norm_rows) if da_ok else None
        contract_fee = sum(r[contract_key] for r in norm_rows) if contract_ok else None

        revenue_fee = (spot_fee + contract_fee) if (spot_fee is not None and contract_fee is not None) else None
        da_revenue_fee = (da_spot_fee + contract_fee) if (da_spot_fee is not None and contract_fee is not None) else None
        da_spot_fee_diff = (da_spot_fee - spot_fee) if (da_spot_fee is not None and spot_fee is not None) else None

        avg_spot_price = (spot_fee / sales_sum) if (spot_fee is not None and sales_sum) else None
        avg_da_spot_price = (da_spot_fee / sales_sum) if (da_spot_fee is not None and sales_sum) else None
        avg_da_price_diff = (avg_da_spot_price - avg_spot_price) if (avg_da_spot_price is not None and avg_spot_price is not None) else None

        diff_rate = (
            (avg_spot_price - (sum(rt_list) / len(rt_list))) / (sum(rt_list) / len(rt_list))
            if (avg_spot_price is not None and rt_list and abs(sum(rt_list)) > 1e-9)
            else None
        )

        # 波形相关性（优先使用严密口径，若未全齐则退回 display_sales）
        corr_sales_key = sales_key if sales_complete else disp_key
        corr_da = evaluate_curve_alignment(norm_rows, corr_sales_key, "day_ahead_price")
        corr_rt = evaluate_curve_alignment(norm_rows, corr_sales_key, "real_time_price")

        plants[plant] = {
            "plant": plant,
            "plant_cn": plant_cn,
            "sales": round(sales_sum, 2) if sales_sum is not None else None,
            "spot_fee": round(spot_fee, 2) if spot_fee is not None else None,
            "da_spot_fee": round(da_spot_fee, 2) if da_spot_fee is not None else None,
            "da_spot_fee_diff": round(da_spot_fee_diff, 2) if da_spot_fee_diff is not None else None,
            "contract_fee": round(contract_fee, 2) if contract_fee is not None else None,
            "revenue_fee": round(revenue_fee, 2) if revenue_fee is not None else None,
            "da_revenue_fee": round(da_revenue_fee, 2) if da_revenue_fee is not None else None,
            "avg_spot_price": round(avg_spot_price, 2) if avg_spot_price is not None else None,
            "avg_da_spot_price": round(avg_da_spot_price, 2) if avg_da_spot_price is not None else None,
            "avg_da_price_diff": round(avg_da_price_diff, 2) if avg_da_price_diff is not None else None,
            "diff_rate": round(diff_rate, 4) if diff_rate is not None else None,
            "corr_da_global": corr_da["correlation"],
            "corr_da_intraday": corr_da["intraday_correlation"],
            "corr_rt_global": corr_rt["correlation"],
            "corr_rt_intraday": corr_rt["intraday_correlation"],
        }

    return {
        "point_count": pt_count,
        "expected_points": expected_points,
        "day_count": day_count,
        "capped_dates_applied": sorted({r["trade_date_str"] for r in norm_rows if r.get("is_price_capped")}),
        "avg_da": avg_da,
        "max_da": round(max(da_list), 2) if da_list else None,
        "min_da": round(min(da_list), 2) if da_list else None,
        "avg_rt": avg_rt,
        "max_rt": round(max(rt_list), 2) if rt_list else None,
        "min_rt": round(min(rt_list), 2) if rt_list else None,
        "avg_spread": avg_spread,
        "max_spread": round(max(sp_list), 2) if sp_list else None,
        "min_spread": round(min(sp_list), 2) if sp_list else None,
        "da_neg_points": da_neg_pts,
        "da_neg_ratio": round(da_neg_pts / pt_count, 4) if pt_count else None,
        "rt_neg_points": rt_neg_pts,
        "rt_neg_ratio": round(rt_neg_pts / pt_count, 4) if pt_count else None,
        "da_neg_days": da_neg_days,
        "rt_neg_days": rt_neg_days,
        "plants": plants,
    }


def compute_price_interval_distribution(
    norm_rows: Sequence[Dict[str, Any]],
    plant_mode: str,
    price_basis: str,
) -> List[Dict[str, Any]]:
    """
    统计电厂在负电价/低电价/常规基准/高电价四个区间的上网电量分布与加权均价。
    plant_mode: 'all' | 'beihai' | 'xianghai'
    price_basis: 'real_time' | 'day_ahead'
    说明：实时口径下统一采用辽宁省统一结算点实时电价（real_time_price），确保区间划分与市场负电价点数公允一致。
    """
    buckets: Dict[str, Dict[str, Any]] = {
        key: {"key": key, "label": label, "name": name, "sales": 0.0, "revenue": 0.0, "point_count": 0}
        for key, label, name in PRICE_INTERVAL_SPECS
    }
    total_sales = 0.0
    total_valid_points = 0

    for pt in norm_rows:
        price = pt["day_ahead_price"] if price_basis == "day_ahead" else pt["real_time_price"]
        if price is None:
            continue
        total_valid_points += 1

        if price < 0:
            b_key = "neg"
        elif price < 200:
            b_key = "low"
        elif price < 400:
            b_key = "mid"
        else:
            b_key = "high"

        buckets[b_key]["point_count"] += 1

        if plant_mode == "all":
            pt_sales = pt.get("total_display_sales") or 0.0
        elif plant_mode == "beihai":
            pt_sales = pt.get("beihai_display_sales") or 0.0
        else:
            pt_sales = pt.get("xianghai_display_sales") or 0.0

        if pt_sales > 0:
            total_sales += pt_sales
            buckets[b_key]["sales"] += pt_sales
            buckets[b_key]["revenue"] += pt_sales * price

    out: List[Dict[str, Any]] = []
    for key, _, _ in PRICE_INTERVAL_SPECS:
        b = buckets[key]
        s_val = round(b["sales"], 2)
        s_ratio = round(b["sales"] / total_sales, 4) if total_sales > 0 else 0.0
        p_ratio = round(b["point_count"] / total_valid_points, 4) if total_valid_points > 0 else 0.0
        avg_p = round(b["revenue"] / b["sales"], 2) if b["sales"] > 0 else None
        out.append({
            "key": key,
            "label": b["label"],
            "name": b["name"],
            "sales": s_val,
            "sales_ratio": s_ratio,
            "point_count": b["point_count"],
            "point_ratio": p_ratio,
            "avg_price": avg_p,
        })
    return out


def compute_spot_daily_series(norm_rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """按交易日期逐日聚合现货电价及北海/香海两厂电量、电费与加权均价。"""
    by_day: Dict[str, List[Dict[str, Any]]] = {}
    for r in norm_rows:
        d_str = r.get("trade_date_str") or ""
        if d_str:
            by_day.setdefault(d_str, []).append(r)

    daily_list: List[Dict[str, Any]] = []
    for d_str in sorted(by_day.keys()):
        d_rows = by_day[d_str]
        d_obj = date.fromisoformat(d_str)
        summary = compute_spot_window_summary(d_rows, d_obj, d_obj)
        bh = summary["plants"]["beihai"]
        xh = summary["plants"]["xianghai"]
        total_sales = sum_non_null((bh["sales"], xh["sales"]))
        raw_rt_list = [r["raw_real_time_price"] for r in d_rows if r.get("raw_real_time_price") is not None]
        raw_avg_rt = round(sum(raw_rt_list) / len(raw_rt_list), 2) if raw_rt_list else None
        daily_list.append({
            "trade_date": d_str,
            "is_price_capped": any(r.get("is_price_capped") for r in d_rows),
            "raw_avg_rt": raw_avg_rt,
            "point_count": summary["point_count"],
            "avg_da": summary["avg_da"],
            "max_da": summary["max_da"],
            "min_da": summary["min_da"],
            "avg_rt": summary["avg_rt"],
            "max_rt": summary["max_rt"],
            "min_rt": summary["min_rt"],
            "avg_spread": summary["avg_spread"],
            "da_neg_points": summary["da_neg_points"],
            "rt_neg_points": summary["rt_neg_points"],
            "beihai": bh,
            "xianghai": xh,
            "total_sales": round(total_sales, 2) if total_sales is not None else None,
        })
    return daily_list
