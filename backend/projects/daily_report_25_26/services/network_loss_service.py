# -*- coding: utf-8 -*-
"""主城区近 7 日热网损耗（汽网 / 高温水网）看板专题卡数据服务。

业务口径规范：
1. 仅统计主城区汇总（ZhuChengQu）口径，不受北部三家单位切换影响；
2. 直接复用 HeatingAnalysisEngine 既有口径：
   - 汽网网损率 = 供热公司「汽网网损量」 /（北海热电联产表「供汽量」 + 香海热电厂「供汽量」）
   - 高温水网网损率 = 供热公司「高温水网网损量」 /（北海全厂「首站供热量」[联产+水炉] + 香海热电厂「首站供热量」）
3. 近 7 日期间平均水平（period_rate）严格按「7 日分子累计 ÷ 7 日分母累计」计算，而非简单日均。
"""

from __future__ import annotations

import datetime
from datetime import timedelta
from typing import Any, Dict, List, Optional

from backend.db.database_daily_report_25_26 import SessionLocal
from backend.services.dashboard_expression import load_default_push_date
from backend.services.heating_metrics.analysis_engine import HeatingAnalysisEngine
from backend.services.heating_metrics.season_utils import get_peer_date, parse_date

LOSS_QUERY_KEYS: List[str] = [
    "amount_steam_network_loss",
    "amount_steam_supply",
    "rate_steam_network_loss",
    "amount_high_temp_water_network_loss",
    "amount_first_station_heat_supply",
    "rate_high_temp_water_network_loss",
]

LOSS_SPECS: List[Dict[str, str]] = [
    {
        "key": "steam",
        "title": "汽网网损",
        "short_title": "汽网",
        "loss_item": "amount_steam_network_loss",
        "supply_item": "amount_steam_supply",
        "rate_item": "rate_steam_network_loss",
        "loss_unit": "吨",
        "supply_label": "供汽量",
    },
    {
        "key": "high_temp",
        "title": "高温水网网损",
        "short_title": "高温水网",
        "loss_item": "amount_high_temp_water_network_loss",
        "supply_item": "amount_first_station_heat_supply",
        "rate_item": "rate_high_temp_water_network_loss",
        "loss_unit": "GJ",
        "supply_label": "首站供热量",
    },
]


def _round_num(value: Any, digits: int = 2) -> Optional[float]:
    if value is None:
        return None
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return None


def _round_pct(ratio_value: Any, digits: int = 2) -> Optional[float]:
    """将引擎返回的小数比率（如 0.191）转换为百分数数值（如 19.10）。"""
    if ratio_value is None:
        return None
    try:
        return round(float(ratio_value) * 100.0, digits)
    except (TypeError, ValueError):
        return None


def _diff_pp(curr_pct: Optional[float], peer_pct: Optional[float]) -> Optional[float]:
    if curr_pct is None or peer_pct is None:
        return None
    return round(curr_pct - peer_pct, 2)


def get_network_loss_7d(
    project_key: str = "daily_report_25_26",
    show_date: Optional[str] = None,
    days: int = 7,
) -> Dict[str, Any]:
    """查询指定业务日往前近 N 日（默认 7 日）的主城区汽网与高温水网网损明细及期间加权汇总。"""
    target_date_str = (show_date or "").strip()
    if not target_date_str:
        target_date_str = load_default_push_date(project_key) or datetime.date.today().isoformat()

    biz_date = parse_date(target_date_str)
    safe_days = max(1, min(int(days or 7), 30))
    start_date = biz_date - timedelta(days=safe_days - 1)
    peer_start = get_peer_date(start_date)
    peer_end = get_peer_date(biz_date)

    with SessionLocal() as db:
        engine = HeatingAnalysisEngine(db)
        try:
            engine.preload_daily_range(
                [(start_date, biz_date), (peer_start, peer_end)],
                skip_complaint_counters=True,
            )
        except Exception:
            # 预加载失败时回退至引擎按需 SQL 查询，不影响数据正确性
            pass

        daily_results: List[tuple[datetime.date, Dict[str, Dict[str, Any]]]] = []
        cur = start_date
        while cur <= biz_date:
            day_rows = engine.compute_analysis_rows(
                "ZhuChengQu",
                LOSS_QUERY_KEYS,
                cur,
                cur,
                aggregate=True,
                clip_to_season=False,
            )
            daily_results.append((cur, day_rows))
            cur += timedelta(days=1)

        period_rows = engine.compute_analysis_rows(
            "ZhuChengQu",
            LOSS_QUERY_KEYS,
            start_date,
            biz_date,
            aggregate=True,
            clip_to_season=False,
        )

    items: List[Dict[str, Any]] = []
    for spec in LOSS_SPECS:
        loss_item = spec["loss_item"]
        supply_item = spec["supply_item"]
        rate_item = spec["rate_item"]

        daily_points: List[Dict[str, Any]] = []
        valid_losses: List[float] = []
        for day_date, day_map in daily_results:
            peer_day = get_peer_date(day_date)
            loss_row = day_map.get(loss_item) or {}
            supply_row = day_map.get(supply_item) or {}
            rate_row = day_map.get(rate_item) or {}

            loss_val = _round_num(loss_row.get("value_biz_date"), 2)
            peer_loss_val = _round_num(loss_row.get("value_peer_date"), 2)
            supply_val = _round_num(supply_row.get("value_biz_date"), 2)
            peer_supply_val = _round_num(supply_row.get("value_peer_date"), 2)
            rate_pct = _round_pct(rate_row.get("value_biz_date"), 2)
            peer_rate_pct = _round_pct(rate_row.get("value_peer_date"), 2)

            if loss_val is not None:
                valid_losses.append(loss_val)

            daily_points.append({
                "date": day_date.isoformat(),
                "label": day_date.strftime("%m-%d"),
                "peer_date": peer_day.isoformat() if peer_day else "",
                "loss": loss_val,
                "peer_loss": peer_loss_val,
                "supply": supply_val,
                "peer_supply": peer_supply_val,
                "rate": rate_pct,
                "peer_rate": peer_rate_pct,
            })

        latest = daily_points[-1] if daily_points else {}
        p_loss_row = period_rows.get(loss_item) or {}
        p_supply_row = period_rows.get(supply_item) or {}
        p_rate_row = period_rows.get(rate_item) or {}

        period_rate = _round_pct(p_rate_row.get("value_biz_date"), 2)
        period_peer_rate = _round_pct(p_rate_row.get("value_peer_date"), 2)
        period_daily_avg_loss = (
            round(sum(valid_losses) / len(valid_losses), 2) if valid_losses else None
        )

        items.append({
            "key": spec["key"],
            "title": spec["title"],
            "short_title": spec["short_title"],
            "loss_unit": spec["loss_unit"],
            "supply_label": spec["supply_label"],
            "daily": daily_points,
            "summary": {
                "latest_loss": latest.get("loss"),
                "latest_supply": latest.get("supply"),
                "latest_rate": latest.get("rate"),
                "latest_peer_rate": latest.get("peer_rate"),
                "latest_rate_diff_pp": _diff_pp(latest.get("rate"), latest.get("peer_rate")),
                "period_loss": _round_num(p_loss_row.get("value_biz_date"), 2),
                "period_supply": _round_num(p_supply_row.get("value_biz_date"), 2),
                "period_daily_avg_loss": period_daily_avg_loss,
                "period_rate": period_rate,
                "period_peer_rate": period_peer_rate,
                "period_rate_diff_pp": _diff_pp(period_rate, period_peer_rate),
            },
        })

    return {
        "ok": True,
        "project_key": project_key,
        "biz_date": biz_date.isoformat(),
        "start_date": start_date.isoformat(),
        "end_date": biz_date.isoformat(),
        "peer_start_date": peer_start.isoformat() if peer_start else "",
        "peer_end_date": peer_end.isoformat() if peer_end else "",
        "days": safe_days,
        "date_range_label": f"{start_date.strftime('%m-%d')} ~ {biz_date.strftime('%m-%d')}",
        "items": items,
    }
