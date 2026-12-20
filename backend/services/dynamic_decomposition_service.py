# -*- coding: utf-8 -*-
"""
动态计划月度日分解核心计算服务 (Dynamic Decomposition Service)。

基于 HDD20 供热度日与优化后建议 k 模型，将月度计划指标科学、动态地分解到每日。
算法规则严格对齐：
1. HDD20 = max(20 - 日平均气温, 0)
2. 全月平均 HDD20 = 1/N * sum(HDD20_d)
3. 具备 k 值的指标：日权重 W_d = max(0, 1 + k * (当日HDD20 - 当月平均HDD20))
4. 没有纳入 k 值范畴的指标：k 视为 0，日权重均为 1.0，各日均摊呈现水平直线 (每天无差别)
5. 初始日计划 P_daily(d) = 月计划 * W_d / sum(W)，尾差按分厘调整保持全月分毫不差
6. 聚合口径（集团全口径、主城区）在各子口径分解后按既定算法进行聚合显示：
   - 总量指标优先使用本口径直报月计划（含内部抵消），无直报时汇总子口径；有本口径 k 则使用该模型，无 k 的直报按日均摊
   - 单耗指标（热单耗、电单耗）：按聚合口径专属建议 k 与月计划分解
7. 全月气温门禁校验：需数据库（calc_temperature_data）全月每日气温齐全方可分解。
"""

from __future__ import annotations

import calendar
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import text

# 汇总口径下属实体映射
ROLLUP_HIERARCHY: Dict[str, List[str]] = {
    "Group": ["BeiHai", "XiangHai", "GongRe", "JinZhou", "BeiFang", "JinPu", "ZhuangHe", "YanJiuYuan"],
    "ZhuChengQu": ["BeiHai", "XiangHai", "GongRe"],
}

# 单位中文名映射
COMPANY_CN_MAP = {
    "Group": "集团全口径",
    "ZhuChengQu": "主城区",
    "BeiHai": "北海热电厂",
    "XiangHai": "香海热电厂",
    "GongRe": "供热公司",
    "JinZhou": "金州热电",
    "BeiFang": "北方热电",
    "JinPu": "金普热电",
    "ZhuangHe": "庄河环海",
    "YanJiuYuan": "研究院",
}


def check_temperature_completeness(
    year_month: str,
    session,
) -> Tuple[bool, List[Dict[str, Any]], List[str], int]:
    """
    核对指定月份（形如 '2026-11'）在 calc_temperature_data 中是否存在全月每日气温。
    
    返回:
      (has_full_month, temp_rows, missing_dates, total_days_in_month)
    """
    parts = year_month.strip().split("-")
    if len(parts) != 2:
        return False, [], [], 0

    year, month = int(parts[0]), int(parts[1])
    total_days = calendar.monthrange(year, month)[1]

    # 查询 calc_temperature_data 该月所有日期记录
    stmt = text("""
        SELECT date, aver_temp, max_temp, min_temp
        FROM calc_temperature_data
        WHERE to_char(date, 'YYYY-MM') = :ym
        ORDER BY date ASC
    """)
    rows = session.execute(stmt, {"ym": year_month}).fetchall()

    row_map: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        d_str = r[0].strftime("%Y-%m-%d") if hasattr(r[0], "strftime") else str(r[0])
        avg_t = float(r[1]) if r[1] is not None else None
        max_t = float(r[2]) if r[2] is not None else None
        min_t = float(r[3]) if r[3] is not None else None
        row_map[d_str] = {
            "date": d_str,
            "aver_temp": avg_t,
            "max_temp": max_t,
            "min_temp": min_t,
        }

    # 检查从 1 到 total_days 是否每日都存在有效日均温
    missing_dates = []
    temp_rows = []
    for day_num in range(1, total_days + 1):
        d_str = f"{year:04d}-{month:02d}-{day_num:02d}"
        if d_str in row_map and row_map[d_str]["aver_temp"] is not None:
            temp_rows.append(row_map[d_str])
        else:
            missing_dates.append(d_str)

    has_full_month = (len(missing_dates) == 0 and len(temp_rows) == total_days)
    return has_full_month, temp_rows, missing_dates, total_days


def decompose_single_series(
    month_plan: float,
    k_value: float,
    hdd20_series: List[float],
    avg_hdd20: float,
    precision: int = 2,
) -> Tuple[List[float], List[float]]:
    """
    对单个指标进行日分解，并进行尾差平差保证日计划合计严格等于月计划。
    
    返回: (daily_plans, daily_weights)
    """
    n_days = len(hdd20_series)
    if n_days == 0:
        return [], []

    if month_plan <= 0:
        return [0.0] * n_days, [1.0] * n_days

    # 若 k 值为 0 或没有 k 模型，按天数严格均摊，形成水平直线
    if abs(k_value) < 1e-9:
        weights = [1.0] * n_days
        raw_val = month_plan / n_days
        rounded = [round(raw_val, precision) for _ in range(n_days)]
        diff = round(month_plan - sum(rounded), precision)
        rounded[-1] = round(rounded[-1] + diff, precision)
        return rounded, weights

    # 根据日 HDD20 计算日权重：W_d = max(0, 1 + k * (HDD20_d - avg_HDD20))
    weights = [max(0.0, 1.0 + k_value * (hdd - avg_hdd20)) for hdd in hdd20_series]
    sum_w = sum(weights)

    # 异常保护：若权重全为 0，退化为均摊
    if sum_w <= 1e-9:
        raw_val = month_plan / n_days
        rounded = [round(raw_val, precision) for _ in range(n_days)]
        diff = round(month_plan - sum(rounded), precision)
        rounded[-1] = round(rounded[-1] + diff, precision)
        return rounded, [1.0] * n_days

    # 按权重初始分解
    raw_plans = [month_plan * (w / sum_w) for w in weights]
    rounded = [round(v, precision) for v in raw_plans]

    # 尾差平差：调整到最后一日，保证 sum(rounded) == month_plan
    diff = round(month_plan - sum(rounded), precision)
    rounded[-1] = round(rounded[-1] + diff, precision)

    # 格式化权重保留 4 位小数
    formatted_weights = [round(w, 4) for w in weights]
    return rounded, formatted_weights


def get_dynamic_daily_decomposition(
    company: str,
    year_month: str,
    session,
    *,
    north_three_scope: Optional[str] = None,
) -> Dict[str, Any]:
    """
    获取指定单位在指定计划月份的动态日分解计划与气温分布。
    
    支持实体子口径直接分解与聚合口径（Group、ZhuChengQu）多级向上聚合。
    未纳入 k 值的指标按均摊计算（水平直线）。
    """
    # 1. 气温门禁校验
    has_full_month, temp_rows, missing_dates, total_days = check_temperature_completeness(year_month, session)
    if not has_full_month:
        return {
            "ok": True,
            "has_full_month": False,
            "company": company,
            "company_cn": COMPANY_CN_MAP.get(company, company),
            "year_month": year_month,
            "total_days": total_days,
            "available_days": len(temp_rows),
            "missing_dates": missing_dates,
            "message": f"{year_month} 气温数据不完整（已录入 {len(temp_rows)}/{total_days} 天），缺少全月气温，无法进行逐日测算。请先点击【导入35天预报】补全气温。",
        }

    # 2. 计算日均温序列与 HDD20 序列
    dates = [r["date"] for r in temp_rows]
    day_labels = [d.split("-", 1)[1] for d in dates]  # MM-DD
    temps = [r["aver_temp"] for r in temp_rows]
    hdd20_series = [max(20.0 - t, 0.0) for t in temps]
    avg_temp = round(sum(temps) / len(temps), 2)
    avg_hdd20 = round(sum(hdd20_series) / len(hdd20_series), 4)

    # 解析月份整数，如 '2026-11' -> 11
    from backend.services.heating_metrics.unit_scope import resolve_scope_policy
    policy = resolve_scope_policy(north_three_scope=north_three_scope)
    month_int = int(year_month.split("-")[1])
    is_rollup = company in ROLLUP_HIERARCHY
    sub_companies = ROLLUP_HIERARCHY.get(company, [])
    if company == "Group" and policy.should_use_retained_coal_plan_sum(date.fromisoformat(f"{year_month}-01")):
        sub_companies = [c for c in sub_companies if not policy.is_north_three(c)]

    # 3. 如果是聚合口径：分别对各子口径全量指标分解，再向上汇总结算
    if is_rollup:
        sub_decompositions: Dict[str, Dict[str, Any]] = {}
        for sub_c in sub_companies:
            sub_res = _decompose_entity_company(sub_c, month_int, year_month, hdd20_series, avg_hdd20, session)
            sub_decompositions[sub_c] = sub_res

        # 查询该聚合口径自身的建议 k 值与 m 缩放系数表
        k_rows = session.execute(
            text("""
                SELECT item, item_cn, unit, k_value, COALESCE(m_value, 1.0) as m_value
                FROM dynamic_month_plan_k
                WHERE company = :comp AND month = :m
                ORDER BY id
            """),
            {"comp": company, "m": month_int},
        ).fetchall()
        k_map = {
            kr[0]: (
                float(kr[3]) if kr[3] is not None else 0.0,
                kr[1],
                kr[2],
                float(kr[4]) if len(kr) > 4 and kr[4] is not None else 1.0,
            )
            for kr in k_rows
        }

        # 查询聚合口径直报的所有指标
        direct_rows = session.execute(
            text("""
                SELECT item, item_cn, unit, value
                FROM paln_and_real_month_data
                WHERE company = :comp AND period LIKE :ym_like AND type = 'plan'
                ORDER BY id
            """),
            {"comp": company, "ym_like": f"{year_month}%"},
        ).fetchall()
        direct_map = {dr[0]: (float(dr[3]) if dr[3] is not None else 0.0, dr[1], dr[2]) for dr in direct_rows}

        # 收集所有出现过的指标键
        all_item_keys = []
        for dr in direct_rows:
            if dr[0] not in all_item_keys:
                all_item_keys.append(dr[0])
        for kr in k_rows:
            if kr[0] not in all_item_keys:
                all_item_keys.append(kr[0])
        for sub_c in sub_companies:
            for it in sub_decompositions[sub_c]["metrics_map"].keys():
                if it not in all_item_keys:
                    all_item_keys.append(it)

        rollup_metrics: List[Dict[str, Any]] = []

        for item_key in all_item_keys:
            # 获取中文名和单位
            it_cn = ""
            unit = ""
            if item_key in direct_map:
                it_cn = direct_map[item_key][1]
                unit = direct_map[item_key][2] or ""
            elif item_key in k_map:
                it_cn = k_map[item_key][1]
                unit = k_map[item_key][2] or ""
            else:
                for sub_c in sub_companies:
                    sub_m = sub_decompositions[sub_c]["metrics_map"].get(item_key)
                    if sub_m:
                        it_cn = sub_m["item_cn"]
                        unit = sub_m["unit"]
                        break

            k_info = k_map.get(item_key)
            k_val = k_info[0] if k_info else 0.0
            m_val = k_info[3] if k_info else 1.0
            effective_k = k_val * m_val
            has_k = (k_info is not None and abs(k_val) > 1e-9)

            is_rate_metric = "单耗" in it_cn
            precision = 4 if is_rate_metric else 2

            if not is_rate_metric:
                # 总量严格由子口径逐日分解汇总，不再用聚合口径的 k/m 二次分解。
                children = [sub_decompositions[c]["metrics_map"][item_key]
                            for c in sub_companies if item_key in sub_decompositions[c]["metrics_map"]]
                daily_plans = [round(sum(m["daily_plans"][i] for m in children), precision)
                               for i in range(len(dates))]
                total_month_plan = round(sum(m["month_plan"] for m in children), precision)
                daily_weights = [round(v / total_month_plan * len(dates), 4)
                                 if total_month_plan else 1.0 for v in daily_plans]
                reported_plan = direct_map.get(item_key, (None,))[0]
                rollup_metrics.append({
                    "item": item_key, "item_cn": it_cn, "unit": unit,
                    "k_value": 0.0, "m_value": 1.0, "effective_k": 0.0, "has_k": False,
                    "aggregation_method": "sum_children",
                    "month_plan": total_month_plan,
                    "reported_month_plan": reported_plan,
                    "month_plan_difference": round(total_month_plan - reported_plan, precision) if reported_plan is not None else None,
                    "daily_plans": daily_plans, "daily_weights": daily_weights,
                    "is_ratio": False, "is_rate": False, "is_rollup": True,
                })
            else:
                # 单耗指标：使用聚合口径专属月计划与建议 k 分解（无 k 则水平直线）
                month_plan = direct_map.get(item_key, (0.0,))[0]
                daily_plans, daily_weights = decompose_single_series(
                    month_plan=month_plan,
                    k_value=effective_k,
                    hdd20_series=hdd20_series,
                    avg_hdd20=avg_hdd20,
                    precision=precision,
                )

                rollup_metrics.append({
                    "item": item_key,
                    "item_cn": it_cn,
                    "unit": unit,
                    "k_value": k_val,
                    "m_value": m_val,
                    "effective_k": effective_k,
                    "has_k": has_k,
                    "month_plan": month_plan,
                    "daily_plans": daily_plans,
                    "daily_weights": daily_weights,
                    "is_ratio": True,
                    "is_rate": True,
                    "is_rollup": True,
                })

        return {
            "ok": True,
            "has_full_month": True,
            "company": company,
            "company_cn": COMPANY_CN_MAP.get(company, company),
            "year_month": year_month,
            "is_rollup": True,
            "dates": dates,
            "day_labels": day_labels,
            "temperatures": [round(t, 2) for t in temps],
            "hdd20_series": [round(h, 2) for h in hdd20_series],
            "avg_temperature": avg_temp,
            "avg_hdd20": avg_hdd20,
            "metrics": rollup_metrics,
            "sub_companies": sub_companies,
        }

    else:
        # 4. 普通实体子口径直接分解
        entity_res = _decompose_entity_company(company, month_int, year_month, hdd20_series, avg_hdd20, session)
        return {
            "ok": True,
            "has_full_month": True,
            "company": company,
            "company_cn": COMPANY_CN_MAP.get(company, company),
            "year_month": year_month,
            "is_rollup": False,
            "dates": dates,
            "day_labels": day_labels,
            "temperatures": [round(t, 2) for t in temps],
            "hdd20_series": [round(h, 2) for h in hdd20_series],
            "avg_temperature": avg_temp,
            "avg_hdd20": avg_hdd20,
            "metrics": entity_res["metrics_list"],
        }


def _decompose_entity_company(
    company: str,
    month_int: int,
    year_month: str,
    hdd20_series: List[float],
    avg_hdd20: float,
    session,
) -> Dict[str, Any]:
    """计算单个实体单位全量指标的日分解明细（有k值动态波动，无k值水平均摊）。"""
    # 1. 查询该单位配置的 k 值与 m 缩放系数字典
    k_rows = session.execute(
        text("""
            SELECT item, item_cn, unit, k_value, COALESCE(m_value, 1.0) as m_value
            FROM dynamic_month_plan_k
            WHERE company = :comp AND month = :m
            ORDER BY id
        """),
        {"comp": company, "m": month_int},
    ).fetchall()
    k_map = {
        kr[0]: (
            float(kr[3]) if kr[3] is not None else 0.0,
            kr[1],
            kr[2],
            float(kr[4]) if len(kr) > 4 and kr[4] is not None else 1.0,
        )
        for kr in k_rows
    }

    # 2. 查询该单位在当月的所有月计划指标
    p_rows = session.execute(
        text("""
            SELECT item, item_cn, unit, value
            FROM paln_and_real_month_data
            WHERE company = :comp AND period LIKE :ym_like AND type = 'plan'
            ORDER BY id
        """),
        {"comp": company, "ym_like": f"{year_month}%"},
    ).fetchall()

    metrics_list = []
    metrics_map = {}
    seen_items = set()

    # 先处理在 paln_and_real_month_data 出现的指标
    for pr in p_rows:
        item_key = pr[0]
        item_cn = pr[1]
        unit = pr[2] or ""
        month_plan = float(pr[3]) if pr[3] is not None else 0.0
        seen_items.add(item_key)

        k_info = k_map.get(item_key)
        k_val = k_info[0] if k_info else 0.0
        m_val = k_info[3] if k_info else 1.0
        effective_k = k_val * m_val
        has_k = (k_info is not None and abs(k_val) > 1e-9)

        is_rate_metric = "单耗" in item_cn
        precision = 4 if is_rate_metric else 2

        daily_plans, daily_weights = decompose_single_series(
            month_plan=month_plan,
            k_value=effective_k,
            hdd20_series=hdd20_series,
            avg_hdd20=avg_hdd20,
            precision=precision,
        )

        m_data = {
            "item": item_key,
            "item_cn": item_cn,
            "unit": unit,
            "k_value": k_val,
            "m_value": m_val,
            "effective_k": effective_k,
            "has_k": has_k,
            "month_plan": month_plan,
            "daily_plans": daily_plans,
            "daily_weights": daily_weights,
            "is_ratio": is_rate_metric,
            "is_rate": is_rate_metric,
            "is_rollup": False,
        }
        metrics_list.append(m_data)
        metrics_map[item_key] = m_data

    # 对齐 HeatingAnalysisEngine 与日报导出服务：当特殊主体未直报站内耗热量月计划时，
    # 自动按（供热量 - 高温水销售量）推导月计划并参与动态日分解（庄河、研究院无高温水销售计划即等于供热量）。
    from backend.services.heating_metrics.daily_engine import SPECIAL_STATION_HEAT_PLANTS
    if (
        company in SPECIAL_STATION_HEAT_PLANTS
        and "consumption_station_heat" not in seen_items
        and "amount_heat_supply" in metrics_map
    ):
        heat_plan = float(metrics_map["amount_heat_supply"]["month_plan"] or 0.0)
        hot_water_plan = float(metrics_map.get("amount_hot_water_sales", {}).get("month_plan") or 0.0)
        derived_month_plan = max(0.0, round(heat_plan - hot_water_plan, 2))
        k_info = k_map.get("consumption_station_heat") or k_map.get("amount_heat_supply")
        k_val = k_info[0] if k_info else 0.0
        item_cn = (k_info[1] if k_map.get("consumption_station_heat") else None) or "站内耗热量"
        unit = (k_info[2] if k_map.get("consumption_station_heat") else None) or metrics_map["amount_heat_supply"]["unit"] or "GJ"
        m_val = k_info[3] if k_info else 1.0
        effective_k = k_val * m_val
        has_k = (k_info is not None and abs(k_val) > 1e-9)
        daily_plans, daily_weights = decompose_single_series(
            month_plan=derived_month_plan,
            k_value=effective_k,
            hdd20_series=hdd20_series,
            avg_hdd20=avg_hdd20,
            precision=2,
        )
        m_data = {
            "item": "consumption_station_heat",
            "item_cn": item_cn,
            "unit": unit,
            "k_value": k_val,
            "m_value": m_val,
            "effective_k": effective_k,
            "has_k": has_k,
            "month_plan": derived_month_plan,
            "daily_plans": daily_plans,
            "daily_weights": daily_weights,
            "is_ratio": False,
            "is_rate": False,
            "is_rollup": False,
            "derived_from": "amount_heat_supply" if hot_water_plan == 0.0 else "amount_heat_supply-amount_hot_water_sales",
        }
        seen_items.add("consumption_station_heat")
        metrics_list.append(m_data)
        metrics_map["consumption_station_heat"] = m_data

    # 若 k_rows 还有尚未包含的项，也补全
    for kr in k_rows:
        item_key = kr[0]
        if item_key not in seen_items:
            k_val = float(kr[3]) if kr[3] is not None else 0.0
            m_val = float(kr[4]) if len(kr) > 4 and kr[4] is not None else 1.0
            effective_k = k_val * m_val
            has_k = abs(k_val) > 1e-9
            is_rate_metric = "单耗" in kr[1]
            precision = 4 if is_rate_metric else 2
            daily_plans, daily_weights = decompose_single_series(
                month_plan=0.0,
                k_value=effective_k,
                hdd20_series=hdd20_series,
                avg_hdd20=avg_hdd20,
                precision=precision,
            )
            m_data = {
                "item": item_key,
                "item_cn": kr[1],
                "unit": kr[2] or "",
                "k_value": k_val,
                "m_value": m_val,
                "effective_k": effective_k,
                "has_k": has_k,
                "month_plan": 0.0,
                "daily_plans": daily_plans,
                "daily_weights": daily_weights,
                "is_ratio": is_rate_metric,
                "is_rate": is_rate_metric,
                "is_rollup": False,
            }
            metrics_list.append(m_data)
            metrics_map[item_key] = m_data

    return {"metrics_list": metrics_list, "metrics_map": metrics_map}


def get_coal_plan_comparison(
    company: str,
    biz_date_str: str,
    session,
    *,
    north_three_scope: Optional[str] = None,
) -> Dict[str, Any]:
    """
    专门计算指定口径在指定业务日期的标煤耗量动态分解计划对比数据。
    包含：
    1. 当日标煤动态计划 (daily plan)
    2. 供暖期截至当天的动态分解累计计划 (season cumulative plan)
    3. 全供暖期总计划 (season total plan)
    4. 气温完整性状态与降级标记
    """
    try:
        biz_dt = datetime.strptime(biz_date_str.strip(), "%Y-%m-%d").date()
    except Exception:
        return {"ok": False, "message": f"业务日期格式错误: {biz_date_str}，须为 YYYY-MM-DD"}

    target_year = biz_dt.year
    target_month = biz_dt.month
    target_day = biz_dt.day
    target_ym = f"{target_year:04d}-{target_month:02d}"

    # 动态分解机制自 26-27 供暖期正式加入，限定自 2026-11-01 开始启用展示
    DYNAMIC_PLAN_START_DATE = date(2026, 11, 1)
    if biz_dt < DYNAMIC_PLAN_START_DATE:
        return {
            "ok": True,
            "biz_date": biz_date_str,
            "company": company,
            "company_cn": COMPANY_CN_MAP.get(company, company),
            "in_plan_period": False,
            "reason": f"计划动态分解机制自 2026-11-01（26-27供暖期）正式加入，历史日期（{biz_date_str}）不展示动态计划对比",
            "daily": {
                "plan_value": None,
                "unit": "吨",
                "status": "out_of_period",
                "label": "非计划动态分解期间",
                "has_full_month_temp": False,
            },
            "season": {
                "cumulative_plan_value": None,
                "total_plan_value": None,
                "unit": "吨",
                "status": "out_of_period",
                "label": "非计划动态分解期间",
                "season_months": [],
            },
        }

    # 0. 期间合法性快速校验：夏季 5~9 月明确为非供暖期，不存在标煤计划动态分解
    if 5 <= target_month <= 9:
        return {
            "ok": True,
            "biz_date": biz_date_str,
            "company": company,
            "company_cn": COMPANY_CN_MAP.get(company, company),
            "in_plan_period": False,
            "reason": f"当前业务日期处于夏季非供暖期（{target_ym}），不在标煤计划动态分解期间内",
            "daily": {
                "plan_value": None,
                "unit": "吨",
                "status": "out_of_period",
                "label": "非计划动态分解期间",
                "has_full_month_temp": False,
            },
            "season": {
                "cumulative_plan_value": None,
                "total_plan_value": None,
                "unit": "吨",
                "status": "out_of_period",
                "label": "非计划动态分解期间",
                "season_months": [],
            },
        }

    # 1. 确定供暖期周期
    # 规则：10~12月属于当年开始的供暖期；1~4月属于上年开始的供暖期
    if target_month >= 10:
        heat_start_year = target_year
        heat_end_year = target_year + 1
    else:
        heat_start_year = target_year - 1
        heat_end_year = target_year

    # 供暖期标准月份序列 (11月~次年4月)
    heating_season_months = [
        f"{heat_start_year:04d}-11",
        f"{heat_start_year:04d}-12",
        f"{heat_end_year:04d}-01",
        f"{heat_end_year:04d}-02",
        f"{heat_end_year:04d}-03",
        f"{heat_end_year:04d}-04",
    ]
    # 若业务日在10月且存在10月计划，将10月纳入供暖期序列开头
    if target_month == 10:
        heating_season_months.insert(0, f"{heat_start_year:04d}-10")

    # 查询全供暖期各月 plan_and_real_month_data 标煤耗量计划
    from backend.services.heating_metrics.unit_scope import resolve_scope_policy
    policy = resolve_scope_policy(north_three_scope=north_three_scope)
    stmt = text("""
        SELECT period, value
        FROM paln_and_real_month_data
        WHERE company = :comp AND item = 'consumption_std_coal' AND type = 'plan'
        ORDER BY period
    """)
    rows = session.execute(stmt, {"comp": company}).fetchall()
    month_plan_map: Dict[str, float] = {}
    for r in rows:
        p_str = r[0].strftime("%Y-%m") if hasattr(r[0], "strftime") else str(r[0])[:7]
        val = float(r[1]) if r[1] is not None else 0.0
        if val > 0:
            month_plan_map[p_str] = val

    if company == "Group" and not policy.is_normal:
        retained_subs = tuple(c for c in ROLLUP_HIERARCHY["Group"] if not policy.is_north_three(c))
        sub_rows = session.execute(
            text("""
                SELECT period, SUM(value) AS total_val
                FROM paln_and_real_month_data
                WHERE company IN :subs AND item = 'consumption_std_coal' AND type = 'plan'
                GROUP BY period
                ORDER BY period
            """),
            {"subs": retained_subs},
        ).fetchall()
        retained_plan_map: Dict[str, float] = {}
        for r in sub_rows:
            p_str = r[0].strftime("%Y-%m") if hasattr(r[0], "strftime") else str(r[0])[:7]
            val = float(r[1]) if r[1] is not None else 0.0
            if val > 0:
                retained_plan_map[p_str] = val
        for p_str in set(month_plan_map) | set(retained_plan_map):
            month_dt = date.fromisoformat(f"{p_str}-01")
            if policy.should_use_retained_coal_plan_sum(month_dt):
                if p_str in retained_plan_map:
                    month_plan_map[p_str] = retained_plan_map[p_str]
                else:
                    month_plan_map.pop(p_str, None)

    # 检查当前月份是否属于配置了月度标煤计划的有效期间
    cur_month_plan = month_plan_map.get(target_ym, 0.0)
    if cur_month_plan <= 0:
        return {
            "ok": True,
            "biz_date": biz_date_str,
            "company": company,
            "company_cn": COMPANY_CN_MAP.get(company, company),
            "in_plan_period": False,
            "reason": f"月份 {target_ym} 未配置月度标煤计划，不在标煤计划动态分解期间内",
            "daily": {
                "plan_value": None,
                "unit": "吨",
                "status": "out_of_period",
                "label": "非计划动态分解期间",
                "has_full_month_temp": False,
            },
            "season": {
                "cumulative_plan_value": None,
                "total_plan_value": None,
                "unit": "吨",
                "status": "out_of_period",
                "label": "非计划动态分解期间",
                "season_months": heating_season_months,
            },
        }

    season_total_plan = sum(month_plan_map.get(m, 0.0) for m in heating_season_months)

    # 2. 计算当日动态分解计划
    daily_res = get_dynamic_daily_decomposition(
        company=company,
        year_month=target_ym,
        session=session,
        north_three_scope=north_three_scope,
    )
    has_full_month_temp = daily_res.get("has_full_month", False)

    # 核心铁律：动态分解计划以全月气温齐备、成功开展度日分解为绝对前提！
    # 若全月气温未录入齐全（例如尚未到来的未来月份，如 2026-12 及以后），严禁使用均摊兜底，直接判定为不在动态分解期间！
    if not has_full_month_temp:
        return {
            "ok": True,
            "biz_date": biz_date_str,
            "company": company,
            "company_cn": COMPANY_CN_MAP.get(company, company),
            "in_plan_period": False,
            "reason": f"月份 {target_ym} 气温数据尚未录入齐备，无法开展标煤计划动态分解",
            "daily": {
                "plan_value": None,
                "unit": "吨",
                "status": "out_of_period",
                "label": "非计划动态分解期间",
                "has_full_month_temp": False,
            },
            "season": {
                "cumulative_plan_value": None,
                "total_plan_value": None,
                "unit": "吨",
                "status": "out_of_period",
                "label": "非计划动态分解期间",
                "season_months": heating_season_months,
            },
        }

    coal_metric = next((m for m in daily_res.get("metrics", []) if m["item"] == "consumption_std_coal"), None)
    dates = daily_res.get("dates", [])
    if not coal_metric or biz_date_str not in dates:
        return {
            "ok": True,
            "biz_date": biz_date_str,
            "company": company,
            "company_cn": COMPANY_CN_MAP.get(company, company),
            "in_plan_period": False,
            "reason": f"未找到 {biz_date_str} 的标煤动态计划指标",
            "daily": {
                "plan_value": None,
                "unit": "吨",
                "status": "out_of_period",
                "label": "非计划动态分解期间",
                "has_full_month_temp": True,
            },
            "season": {
                "cumulative_plan_value": None,
                "total_plan_value": None,
                "unit": "吨",
                "status": "out_of_period",
                "label": "非计划动态分解期间",
                "season_months": heating_season_months,
            },
        }

    idx = dates.index(biz_date_str)
    daily_plan_val = coal_metric["daily_plans"][idx]
    daily_status = "dynamic"
    daily_label = "动态分解计划"

    # 3. 计算供暖期累计动态分解计划（从供暖期开始至 biz_date 当日）
    cumulative_plan_val = 0.0
    season_status = "dynamic"

    for m in heating_season_months:
        if m < target_ym:
            # 历史整月：累加该月全月计划
            cumulative_plan_val += month_plan_map.get(m, 0.0)
        elif m == target_ym:
            # 当前目标月：累加从1号至当天的动态分解计划值
            cur_month_cum = sum(coal_metric["daily_plans"][:idx + 1])
            cumulative_plan_val += cur_month_cum
            break
        else:
            break

    cumulative_plan_val = round(cumulative_plan_val, 2)
    season_total_plan = round(season_total_plan, 2)

    return {
        "ok": True,
        "biz_date": biz_date_str,
        "company": company,
        "company_cn": COMPANY_CN_MAP.get(company, company),
        "in_plan_period": True,
        "daily": {
            "plan_value": daily_plan_val,
            "unit": "吨",
            "status": daily_status,
            "label": daily_label,
            "has_full_month_temp": has_full_month_temp,
        },
        "season": {
            "cumulative_plan_value": cumulative_plan_val,
            "total_plan_value": season_total_plan,
            "unit": "吨",
            "status": season_status,
            "label": "供暖期累计动态计划" if season_status == "dynamic" else "供暖期累计计划(含均摊)",
            "season_months": heating_season_months,
        },
    }

