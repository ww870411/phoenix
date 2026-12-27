# -*- coding: utf-8 -*-
"""
周期运行汇报多维生产经营数据 XLSX 导出服务。

功能：
1. 针对自选起止日期（start ~ end），提取全集团、主城区及下属各单位的生产、经营、单耗、客服与气温指标；
2. 忠实对齐系统底层物理字段，支持按天拆解的月度计划测算值（标煤耗量、供热量等）及全厂热效率、工商业售热量、热网补水量；
3. 严格排除非白名单及用户指定剔除的 9 项指标、瞬时工况与服务中心级细分；
4. 智能追溯同期值与上期值（支持整月自然月对标与非整月向前等长对标）；
5. 整合调度主设备运行状态、自供暖季 11 月 1 日起的电力现货 15 分钟 96 点电价与北海/香海分时上网电量走势及调度日志/抢修记录；
6. 生成标准 9 个 Sheet 的 XLSX 报表（含 43 项全口径指标、当月累计与月度计划对标、每日气温明细、历周精选指标趋势、每日宽表及电力现货电厂分析），支持直接下载与一键保存至【材料仓库】供 Agent 深度分析。
"""

from __future__ import annotations

import io
import os
import re
from calendar import monthrange
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import openpyxl
from openpyxl.styles import Alignment, Border, Font, NamedStyle, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.config import DATA_DIRECTORY
from backend.services.dynamic_decomposition_service import (
    check_temperature_completeness,
    get_dynamic_daily_decomposition,
)
from backend.services.project_settings import get_settings_section
from backend.services.heating_metrics.analysis_engine import HeatingAnalysisEngine
from backend.services.heating_metrics.daily_engine import (
    DailyDashboardEngine,
    SPECIAL_STATION_HEAT_PLANTS,
)
from backend.services.heating_metrics.season_utils import get_peer_date, get_season_period
from .daily_brief import number
from .complaint_statistics import calculate as calculate_complaint_statistics, normalize as normalize_complaint_text
from .kdocs_complaint_service import download_kdocs_workbook_bytes
from .period_report import compute_period_plans, compute_period_weather, report_value
from .period_report_files import format_beijing_time, format_file_size, sanitize_filename
from .spot_analytics_helper import (
    compute_price_interval_distribution,
    compute_spot_daily_series,
    compute_spot_window_summary,
    normalize_spot_row,
)

from backend.services.heating_metrics.unit_scope import (
    RETAINED_GROUP_COMPANIES,
    UnitScopePolicy,
    resolve_scope_policy,
)

# 10 家标准主体口径定义（顺序保持一致）
SUBJECTS: List[Tuple[str, str]] = [
    ("Group", "集团全口径汇总"),
    ("ZhuChengQu", "主城区汇总"),
    ("BeiHai", "北海热电厂"),
    ("XiangHai", "香海热电厂"),
    ("GongRe", "供热公司"),
    ("JinZhou", "金州热电"),
    ("BeiFang", "北方热电"),
    ("JinPu", "金普热电"),
    ("ZhuangHe", "庄河环海"),
    ("YanJiuYuan", "研究院"),
]

# 北海热电厂内部子口径（启用 split_beihai 时紧跟 BeiHai 输出，不影响主城区与集团汇总）
BEIHAI_SUB_SUBJECTS: List[Tuple[str, str]] = [
    ("BeiHai_co_generation_Sheet", "北海热电联产"),
    ("BeiHai_water_boiler_Sheet", "北海水炉"),
]
BEIHAI_SUB_CODES = frozenset(code for code, _ in BEIHAI_SUB_SUBJECTS)

# 各北海子口径实际拥有的生产指标键（其余生产、单耗、投诉指标在导出表中留空）
BEIHAI_SUB_SUPPORTED_PROD_KEYS: Dict[str, frozenset] = {
    "BeiHai_co_generation_Sheet": frozenset({
        "amount_heat_supply",
        "amount_power_generation",
        "amount_power_sales",
        "consumption_std_coal",
        "consumption_amount_raw_coal",
        "consumption_oil",
        "consumption_water",
        "consumption_purchased_power",
        "consumption_acid",
        "consumption_alkali",
        "consumption_limestone_powder",
        "consumption_ammonia_water",
    }),
    "BeiHai_water_boiler_Sheet": frozenset({
        "amount_heat_supply",
        "consumption_std_coal",
        "consumption_amount_raw_coal",
        "consumption_oil",
        "consumption_water",
        "consumption_purchased_power",
        "consumption_acid",
        "consumption_alkali",
        "consumption_limestone_powder",
        "consumption_ammonia_water",
    }),
}

# 调度设备与日志中识别北部三家单位的关键词
NORTH_THREE_DISPATCH_KEYWORDS: Tuple[str, ...] = ("金州", "北方", "金普")

# 可比/留存口径下需要按留存 5 家重算的集团单耗计划键
GROUP_RATE_PLAN_KEYS = frozenset({
    "rate_std_coal_per_heat",
    "rate_heat_per_10k_m2",
    "rate_power_per_10k_m2",
    "rate_water_per_10k_m2",
})


def _active_subjects(
    policy: Optional[UnitScopePolicy] = None,
    *,
    split_beihai: bool = False,
) -> List[Tuple[str, str]]:
    active_policy = policy or resolve_scope_policy()
    base = (
        [item for item in SUBJECTS if not active_policy.is_north_three(item[0])]
        if active_policy.hide_north_three_in_display
        else list(SUBJECTS)
    )
    if not split_beihai:
        return base
    expanded: List[Tuple[str, str]] = []
    for item in base:
        expanded.append(item)
        if item[0] == "BeiHai":
            expanded.extend(BEIHAI_SUB_SUBJECTS)
    return expanded


def _format_scope_desc(
    policy: UnitScopePolicy,
    subject_count: int,
    *,
    split_beihai: bool = False,
) -> Tuple[str, str]:
    """返回 (口径短文案, 口径完整说明文案)。"""
    split_suffix = "·含北海拆分" if split_beihai else ""
    if policy.is_comparable:
        short_label = "不含北部三家单位"
        detail_label = f"不含北部三家单位（可比模式，{subject_count}家主体{split_suffix}）"
    elif policy.is_stop_report:
        short_label = "含北部三家单位"
        cutoff_hint = f"，T={policy.cutoff_date.isoformat()}" if policy.cutoff_date else ""
        detail_label = f"含北部三家单位（停报模式{cutoff_hint}，{subject_count}家主体{split_suffix}）"
    else:
        short_label = "含北部三家单位"
        detail_label = f"含北部三家单位（正常模式，{subject_count}家主体{split_suffix}）"
    return short_label, detail_label


def _is_north_three_dispatch_name(value: Any) -> bool:
    """判断调度设备单位或责任单位名称是否属于北部三家单位（金州/北方/金普）。"""
    text_val = str(value or "").strip()
    if not text_val:
        return False
    return any(kw in text_val for kw in NORTH_THREE_DISPATCH_KEYWORDS)


def _fetch_retained_group_areas(db: Session, season_period: str) -> Tuple[float, float]:
    """读取指定供暖期留存 5 家供暖收费面积（万㎡）及剔除研究院后的净面积。"""
    rows = db.execute(text("""
        SELECT company, value
        FROM constant_data
        WHERE period = :period
          AND item = 'amount_heating_fee_area'
          AND company IN ('BeiHai', 'XiangHai', 'GongRe', 'ZhuangHe', 'YanJiuYuan')
    """), {"period": season_period}).mappings().all()
    area_map = {str(r["company"]): float(r["value"] or 0.0) for r in rows}
    area_5 = sum(area_map.get(c, 0.0) for c in RETAINED_GROUP_COMPANIES)
    area_5_net = max(0.0, area_5 - area_map.get("YanJiuYuan", 0.0))
    return area_5, area_5_net


def _compute_retained_group_rate_values(
    plan_map: Dict[Tuple[str, str], float],
    area_5: float,
    area_5_net: float,
) -> Dict[str, float]:
    """
    按留存 5 家分子计划值 ÷ 留存 5 家供暖收费面积重算集团 4 项单耗计划值。
    缺乏必要分子计划项或有效面积时跳过对应单耗项，由调用方保留为空。
    """
    out: Dict[str, float] = {}
    if area_5 <= 0:
        return out

    # 1. 供热标煤单耗 (吨/万㎡)：需至少具备北海与香海标煤计划
    if ("BeiHai", "consumption_std_coal") in plan_map and ("XiangHai", "consumption_std_coal") in plan_map:
        coal_sum = sum(plan_map.get((c, "consumption_std_coal"), 0.0) for c in RETAINED_GROUP_COMPANIES)
        out["rate_std_coal_per_heat"] = round(coal_sum / area_5, 4)

    # 2. 供暖热单耗 (GJ/万㎡)：供热公司站内耗热 + 庄河/研究院（供热量 - 高温水销售量）
    if ("GongRe", "consumption_station_heat") in plan_map and ("ZhuangHe", "amount_heat_supply") in plan_map:
        station_heat_sum = plan_map["GongRe", "consumption_station_heat"]
        for c in ("ZhuangHe", "YanJiuYuan"):
            if (c, "amount_heat_supply") in plan_map:
                station_heat_sum += plan_map[(c, "amount_heat_supply")] - plan_map.get((c, "amount_hot_water_sales"), 0.0)
        out["rate_heat_per_10k_m2"] = round(station_heat_sum / area_5, 4)

    # 3. 供暖电单耗 (kWh/万㎡)：剔除研究院，沿用 analysis_engine 集团口径
    if area_5_net > 0 and ("GongRe", "consumption_station_purchased_power") in plan_map and ("ZhuangHe", "consumption_station_purchased_power") in plan_map:
        power_net_sum = sum(
            plan_map.get((c, "consumption_station_purchased_power"), 0.0)
            for c in RETAINED_GROUP_COMPANIES
            if c != "YanJiuYuan"
        )
        out["rate_power_per_10k_m2"] = round(power_net_sum * 10000.0 / area_5_net, 4)

    # 4. 供暖水单耗 (吨/万㎡)：供热公司一次网+换热站补水 + 庄河/研究院热网补水
    has_gongre_water = (
        ("GongRe", "consumption_network_fill_water") in plan_map
        and ("GongRe", "consumption_station_fill_water") in plan_map
    )
    if has_gongre_water and ("ZhuangHe", "consumption_network_water") in plan_map:
        water_sum = (
            plan_map[("GongRe", "consumption_network_fill_water")]
            + plan_map[("GongRe", "consumption_station_fill_water")]
            + plan_map[("ZhuangHe", "consumption_network_water")]
            + plan_map.get(("YanJiuYuan", "consumption_network_water"), 0.0)
        )
        out["rate_water_per_10k_m2"] = round(water_sum / area_5, 4)

    return out


def _backfill_station_heat_plans(
    cur_m: Dict[Tuple[str, str], float],
    cur_p: Dict[Tuple[str, str], float],
    active_group_members: Sequence[str],
) -> None:
    """
    对齐 HeatingAnalysisEngine 的站内耗热量口径，补齐特殊主体（庄河、研究院及含三家口径下的金州/北方/金普）
    的月度与期间分解站内耗热量计划值，并同步重算集团全口径汇总值：
    - 庄河、研究院无高温水销售计划时，站内耗热量计划 = 供热量计划；
    - 金州、北方、金普（仅含三家口径存在）= 供热量计划 - 高温水销售量计划。
    """
    backfilled = False
    for comp in active_group_members:
        if comp not in SPECIAL_STATION_HEAT_PLANTS:
            continue
        if (comp, "consumption_station_heat") in cur_m:
            continue
        if (comp, "amount_heat_supply") not in cur_m:
            continue
        cur_m[(comp, "consumption_station_heat")] = round(
            cur_m[(comp, "amount_heat_supply")] - cur_m.get((comp, "amount_hot_water_sales"), 0.0),
            4,
        )
        if (comp, "amount_heat_supply") in cur_p:
            cur_p[(comp, "consumption_station_heat")] = round(
                cur_p[(comp, "amount_heat_supply")] - cur_p.get((comp, "amount_hot_water_sales"), 0.0),
                4,
            )
        backfilled = True

    if backfilled and any((c, "consumption_station_heat") in cur_m for c in active_group_members):
        grp_m = sum(cur_m.get((c, "consumption_station_heat"), 0.0) for c in active_group_members)
        grp_p = sum(cur_p.get((c, "consumption_station_heat"), 0.0) for c in active_group_members)
        if grp_m > 0:
            cur_m[("Group", "consumption_station_heat")] = round(grp_m, 4)
            cur_p[("Group", "consumption_station_heat")] = round(grp_p, 4)

# 蒸汽折算热量系数 (GJ/吨) 与派生指标依赖定义
STEAM_HEAT_FACTOR = 2.952
WATER_FILL_SOURCE_KEYS: Tuple[str, ...] = (
    "consumption_network_fill_water",
    "consumption_station_fill_water",
    "consumption_network_water",
)
DERIVED_EXPORT_KEYS = {
    "amount_industrial_commercial_heat_sales",
    "consumption_total_network_fill_water",
    "eco_total_cost",
}
CONSOLIDATED_ZERO_KEYS = {
    "eco_inner_heat_supply_income",
    "eco_inner_purchased_heat_cost",
}
NETWORK_LOSS_RATE_KEYS = frozenset({
    "rate_steam_network_loss",
    "rate_high_temp_water_network_loss",
    "rate_low_temp_water_network_loss",
})
PERCENT_VALUE_KEYS = {"rate_overall_efficiency", *NETWORK_LOSS_RATE_KEYS}

# 保留指标白名单（严格排除剔除项，指标名称忠实对齐系统定义，共 43 项）
# 格式: (类别, 字段键, 中文名称, 单位, 是否计算计划分解测算值, 小数位数)
METRICS_WHITELIST: List[Tuple[str, str, str, str, bool, int]] = [
    # 生产产销与耗用核心指标（均支持月计划值与期间计划分解测算）
    ("生产指标", "amount_heat_supply", "供热量", "GJ", True, 2),
    ("生产指标", "amount_power_generation", "发电量", "万kWh", True, 2),
    ("生产指标", "amount_power_sales", "售电量", "万kWh", True, 2),
    ("生产指标", "amount_hot_water_sales", "高温水销售量", "GJ", True, 2),
    ("生产指标", "amount_steam_sales", "售汽量", "吨", True, 2),
    ("生产指标", "amount_industrial_commercial_heat_sales", "工商业售热量", "GJ", False, 2),
    ("生产指标", "consumption_std_coal", "标煤耗量", "吨", True, 2),
    ("生产指标", "consumption_amount_raw_coal", "原煤耗量", "吨", True, 2),
    ("生产指标", "consumption_oil", "耗油量", "吨", True, 2),
    ("生产指标", "consumption_water", "耗水量", "吨", True, 2),
    ("生产指标", "consumption_total_network_fill_water", "热网补水量", "吨", False, 2),
    ("生产指标", "consumption_purchased_power", "耗电量", "万kWh", True, 2),
    ("生产指标", "consumption_outer_purchased_heat", "外购热量", "GJ", True, 2),
    ("生产指标", "consumption_station_heat", "站内耗热量", "GJ", True, 2),
    ("生产指标", "consumption_acid", "耗酸量", "吨", True, 2),
    ("生产指标", "consumption_alkali", "耗碱量", "吨", True, 2),
    ("生产指标", "consumption_limestone_powder", "耗石灰石粉量", "吨", True, 2),
    ("生产指标", "consumption_limestone", "耗石灰石量", "吨", True, 2),
    ("生产指标", "consumption_ammonia_water", "耗氨水量", "吨", True, 2),

    # 经营指标（合并口径下内售热收入与内购热成本按内部抵消置 0，确保全口径收支利润守恒）
    ("经营指标", "eco_direct_income", "直接收入", "万元", False, 2),
    ("经营指标", "eco_total_cost", "总成本", "万元", False, 2),
    ("经营指标", "eco_marginal_profit", "实际边际利润", "万元", False, 2),
    ("经营指标", "eco_comparable_marginal_profit", "可比煤价边际利润", "万元", False, 2),
    ("经营指标", "eco_power_supply_income", "售电收入", "万元", False, 2),
    ("经营指标", "eco_heating_supply_income", "供暖收入", "万元", False, 2),
    ("经营指标", "eco_hot_water_supply_income", "售高温水收入", "万元", False, 2),
    ("经营指标", "eco_steam_supply_income", "售汽收入", "万元", False, 2),
    ("经营指标", "eco_inner_heat_supply_income", "内售热收入", "万元", False, 2),
    ("经营指标", "eco_coal_cost", "煤成本", "万元", False, 2),
    ("经营指标", "eco_natural_gas_cost", "天然气成本", "万元", False, 2),
    ("经营指标", "eco_purchased_power_cost", "外购电成本", "万元", False, 2),
    ("经营指标", "eco_purchased_water_cost", "购水成本", "万元", False, 2),
    ("经营指标", "eco_measurable_auxiliary_materials", "可计量辅材成本", "万元", False, 2),
    ("经营指标", "eco_outer_heat_cost", "外购热成本", "万元", False, 2),
    ("经营指标", "eco_inner_purchased_heat_cost", "内购热成本", "万元", False, 2),

    # 单耗与能效指标（支持月度考核目标与期间基准）
    ("单耗指标", "rate_std_coal_per_heat", "供热标煤单耗", "吨/万㎡", True, 3),
    ("单耗指标", "rate_heat_per_10k_m2", "供暖热单耗", "GJ/万㎡", True, 2),
    ("单耗指标", "rate_power_per_10k_m2", "供暖电单耗", "kWh/万㎡", True, 2),
    ("单耗指标", "rate_water_per_10k_m2", "供暖水单耗", "吨/万㎡", True, 2),
    ("单耗指标", "rate_overall_efficiency", "全厂热效率", "%", False, 4),

    # 服务质量指标
    ("服务质量", "amount_daily_net_complaints", "当日净投诉量", "件", False, 0),
    ("服务质量", "amount_daily_service_complaints", "省市平台投诉量", "件", False, 0),
    ("服务质量", "amount_daily_net_complaints_per_10k_m2", "万平方米净投诉量", "件/万㎡", False, 4),
]

# 北海子口径在无值时需统一置 0 的指标（全部 16 项经营科目 + 全厂热效率）
BEIHAI_SUB_ZERO_FILL_KEYS = frozenset(
    {k for cat, k, _, _, _, _ in METRICS_WHITELIST if cat == "经营指标"} | {"rate_overall_efficiency"}
)

# 仅在主城区汇总 (ZhuChengQu) 口径展示的专属指标（9 项，按业务顺序排列）
ZHUCHENGQU_ONLY_METRICS: List[Tuple[str, str, str, str, bool, int]] = [
    ("生产指标", "amount_steam_supply", "供汽量", "吨", False, 2),
    ("生产指标", "amount_first_station_heat_supply", "首站供热量", "GJ", False, 2),
    ("生产指标", "amount_low_vacuum_heat_supply", "低真空供热量", "GJ", False, 2),
    ("生产指标", "amount_steam_network_loss", "汽网网损量", "吨", False, 2),
    ("生产指标", "amount_high_temp_water_network_loss", "高温水网网损量", "GJ", False, 2),
    ("生产指标", "amount_low_temp_water_network_loss", "低温水网网损量", "GJ", False, 2),
    ("单耗指标", "rate_steam_network_loss", "汽网网损率", "%", False, 4),
    ("单耗指标", "rate_high_temp_water_network_loss", "高温水网网损率", "%", False, 4),
    ("单耗指标", "rate_low_temp_water_network_loss", "低温水网网损率", "%", False, 4),
]
ZHUCHENGQU_ONLY_KEYS = frozenset(m[1] for m in ZHUCHENGQU_ONLY_METRICS)
ALL_EXPORT_METRICS: List[Tuple[str, str, str, str, bool, int]] = (
    METRICS_WHITELIST + ZHUCHENGQU_ONLY_METRICS
)
ZHUCHENGQU_WEEKLY_METRICS: List[Tuple[str, str, str, str, int]] = [
    (cat, key, label, unit, dec) for cat, key, label, unit, _, dec in ZHUCHENGQU_ONLY_METRICS
]

# 周度趋势精选指标清单（天气指标仅在 Group 行展示，其余 30 项覆盖全部 10 家主体）
WEEKLY_WEATHER_METRICS: List[Tuple[str, str, str, str, int]] = [
    ("气象指标", "aver_temp_main_city", "平均气温", "℃", 2),
    ("气象指标", "hdd20_sum", "采暖度日数(累计HDD20)", "℃·日", 2),
    ("气象指标", "hdd20_avg", "采暖度日数(日均HDD20)", "℃/日", 2),
]

WEEKLY_BUSINESS_METRICS: List[Tuple[str, str, str, str, int]] = [
    ("生产指标", "amount_heat_supply", "供热量", "GJ", 2),
    ("生产指标", "amount_power_generation", "发电量", "万kWh", 2),
    ("生产指标", "amount_power_sales", "售电量", "万kWh", 2),
    ("生产指标", "consumption_purchased_power", "外购电量", "万kWh", 2),
    ("生产指标", "consumption_std_coal", "标煤耗量", "吨", 2),
    ("生产指标", "consumption_outer_purchased_heat", "外购热量", "GJ", 2),
    ("生产指标", "amount_hot_water_sales", "高温水销售量", "GJ", 2),
    ("生产指标", "amount_steam_sales", "售汽量", "吨", 2),
    ("生产指标", "amount_industrial_commercial_heat_sales", "工商业售热量", "GJ", 2),
    ("生产指标", "consumption_total_network_fill_water", "热网补水量", "吨", 2),
    ("单耗指标", "rate_heat_per_10k_m2", "供暖热单耗", "GJ/万㎡", 2),
    ("单耗指标", "rate_water_per_10k_m2", "供暖水单耗", "吨/万㎡", 2),
    ("单耗指标", "rate_power_per_10k_m2", "供暖电单耗", "kWh/万㎡", 2),
    ("单耗指标", "rate_overall_efficiency", "全厂热效率", "%", 4),
    ("经营指标", "eco_direct_income", "直接收入", "万元", 2),
    ("经营指标", "eco_power_supply_income", "售电收入", "万元", 2),
    ("经营指标", "eco_heating_supply_income", "供暖收入", "万元", 2),
    ("经营指标", "eco_hot_water_supply_income", "售高温水收入", "万元", 2),
    ("经营指标", "eco_steam_supply_income", "售汽收入", "万元", 2),
    ("经营指标", "eco_inner_heat_supply_income", "内售热收入", "万元", 2),
    ("经营指标", "eco_total_cost", "总成本", "万元", 2),
    ("经营指标", "eco_coal_cost", "煤成本", "万元", 2),
    ("经营指标", "eco_natural_gas_cost", "天然气成本", "万元", 2),
    ("经营指标", "eco_purchased_power_cost", "外购电成本", "万元", 2),
    ("经营指标", "eco_purchased_water_cost", "购水成本", "万元", 2),
    ("经营指标", "eco_measurable_auxiliary_materials", "可计量辅材成本", "万元", 2),
    ("经营指标", "eco_outer_heat_cost", "外购热成本", "万元", 2),
    ("经营指标", "eco_inner_purchased_heat_cost", "内购热成本", "万元", 2),
    ("经营指标", "eco_marginal_profit", "实际边际利润", "万元", 2),
    ("经营指标", "eco_comparable_marginal_profit", "可比煤价边际利润", "万元", 2),
    ("服务质量", "amount_daily_service_complaints", "省市平台投诉量", "件", 0),
    ("服务质量", "amount_daily_net_complaints", "当日净投诉量", "件", 0),
]


def compute_comparison_dates(start: date, end: date, include_prev: bool = False) -> Dict[str, Any]:
    """
    计算本期、同期（去年对标）和上期（环比对标）日期区间。
    - 同期：通过 get_peer_date 逐日映射
    - 上期：
      * 若当前选择整月（start 为 1 日且 end 为该月最后一天）：
        上期也自动对齐上一个自然整月（如 3.1~3.31 的上期对齐 2.1~2.28/29，即使天数不同）
      * 若为非整月：按相同天数向前追溯
    """
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    days_count = len(days)

    peer_days = [get_peer_date(d) for d in days]
    peer_start = min(peer_days)
    peer_end = max(peer_days)

    # 检查是否为完整自然整月
    month_last_day = monthrange(start.year, start.month)[1]
    is_full_month = (start.day == 1 and end.day == month_last_day and start.year == end.year and start.month == end.month)

    prev_start: Optional[date] = None
    prev_end: Optional[date] = None

    if include_prev:
        if is_full_month:
            # 整月模式：上一个月整月
            prev_end = start - timedelta(days=1)
            prev_start = prev_end.replace(day=1)
        else:
            # 非整月模式：向前等长追溯
            prev_end = start - timedelta(days=1)
            prev_start = prev_end - timedelta(days=days_count - 1)

    return {
        "curr_start": start,
        "curr_end": end,
        "days_count": days_count,
        "is_full_month": is_full_month,
        "peer_start": peer_start,
        "peer_end": peer_end,
        "prev_start": prev_start,
        "prev_end": prev_end,
        "include_prev": include_prev and (prev_start is not None),
    }


def _calc_diff_and_rate(curr: Optional[float], base: Optional[float]) -> Tuple[Optional[float], Optional[float]]:
    """计算增减绝对值与增幅百分比（以小数形式返回，如 0.052 表示 +5.2%）。"""
    if curr is None or base is None:
        return None, None
    diff = round(curr - base, 4)
    if abs(base) < 1e-9:
        rate = None
    else:
        rate = round(diff / abs(base), 6)
    return diff, rate


_ALIGN_CENTER = Alignment(horizontal="center", vertical="center")
_ALIGN_LEFT = Alignment(horizontal="left", vertical="center")
_ALIGN_RIGHT = Alignment(horizontal="right", vertical="center")
_ALIGN_LEFT_WRAP = Alignment(horizontal="left", vertical="center", wrap_text=True)


class _StyleRegistry:
    """按样式维度缓存并复用 NamedStyle，避免 openpyxl 逐格设置样式带来的重复哈希开销。"""

    def __init__(
        self,
        wb: openpyxl.Workbook,
        *,
        data_font: Font,
        bold_data_font: Font,
        data_border: Border,
        alt_fill: PatternFill,
        summary_fill: PatternFill,
    ) -> None:
        self._wb = wb
        self._fonts = {False: data_font, True: bold_data_font}
        self._border = data_border
        self._fills = {
            "none": PatternFill(fill_type=None),
            "alt": alt_fill,
            "summary": summary_fill,
        }
        self._aligns = {
            "center": _ALIGN_CENTER,
            "left": _ALIGN_LEFT,
            "right": _ALIGN_RIGHT,
            "left_wrap": _ALIGN_LEFT_WRAP,
        }
        self._cache: Dict[Tuple[bool, str, str, str], str] = {}

    def get(
        self,
        *,
        bold: bool = False,
        fill_kind: str = "none",
        align: str = "right",
        num_fmt: str = "General",
    ) -> str:
        key = (bold, fill_kind, align, num_fmt)
        name = self._cache.get(key)
        if name is None:
            name = f"pr_s_{len(self._cache)}"
            ns = NamedStyle(
                name=name,
                font=self._fonts[bold],
                border=self._border,
                fill=self._fills[fill_kind],
                alignment=self._aligns[align],
            )
            if num_fmt != "General":
                ns.number_format = num_fmt
            self._wb.add_named_style(ns)
            self._cache[key] = name
        return name


def _apply_styles_to_sheet(ws, title_text: str, header_row_idx: int = 2, enable_autofilter: bool = True) -> None:
    """为工作表统一应用工程级美观样式、筛选器、列宽自适应与冻结首行/表头。"""
    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    header_font = Font(name="Microsoft YaHei", size=10, bold=True, color="FFFFFF")
    title_font = Font(name="Microsoft YaHei", size=13, bold=True, color="1F4E79")
    header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)

    thin_border_side = Side(border_style="thin", color="D9D9D9")
    cell_border = Border(left=thin_border_side, right=thin_border_side, top=thin_border_side, bottom=thin_border_side)

    if header_row_idx > 1:
        ws.row_dimensions[1].height = 28
        cell_a1 = ws.cell(row=1, column=1)
        cell_a1.font = title_font
        cell_a1.alignment = Alignment(vertical="center")

    ws.row_dimensions[header_row_idx].height = 24
    max_col = ws.max_column
    for col_idx in range(1, max_col + 1):
        cell = ws.cell(row=header_row_idx, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_align
        cell.border = cell_border

    ws.freeze_panes = ws.cell(row=header_row_idx + 1, column=1)
    if enable_autofilter and max_col >= 1 and ws.max_row >= header_row_idx:
        ws.auto_filter.ref = f"A{header_row_idx}:{get_column_letter(max_col)}{ws.max_row}"

    # 列宽自适应（大表采样首尾行避免上万行全表测宽耗时，并限制单列最大宽度防止长文本撑爆）
    max_row = ws.max_row
    if max_row - header_row_idx > 400:
        sample_rows = list(range(header_row_idx, min(max_row + 1, header_row_idx + 200))) + list(
            range(max(header_row_idx + 200, max_row - 49), max_row + 1)
        )
    else:
        sample_rows = list(range(header_row_idx, max_row + 1))

    for col_idx in range(1, max_col + 1):
        col_letter = get_column_letter(col_idx)
        max_len = 0
        for r_idx in sample_rows:
            val = ws.cell(row=r_idx, column=col_idx).value
            if val is None:
                continue
            val_str = str(val)
            cell_len = sum(2 if ord(c) > 127 else 1 for c in val_str)
            if cell_len > max_len:
                max_len = cell_len
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 60)


def compute_period_and_month_plans(
    db: Session,
    start: date,
    end: date,
    *,
    include_period: bool = True,
    north_three_scope: Optional[str] = None,
) -> Tuple[Dict[Tuple[str, str], float], Dict[Tuple[str, str], float]]:
    """
    从 paln_and_real_month_data 与动态情景分解模型 (dynamic_decomposition_service) 读取并计算：
    1. month_plans: 统计周期跨越各月的月度计划总额（全月目标原值）
    2. period_plans:
       - 优先调用计划情景分解模型 get_dynamic_daily_decomposition(company, ym, db)，
         对统计区间 [start, end] 在该月内的重合日期逐日分解值直接求和聚合；
       - 当某月气温不完整（has_full_month=False）或无法运行模型时，降级按该月重合天数占比 ratio 折算
         （包含 rate_ 单耗指标同样按 ratio 折算，彻底避免跨月全月单耗直接相加）。
    3. 当处于可比口径或停报口径整月 >= T 时，集团（Group）总量计划按留存 5 家加总，
       4 项单耗类计划按留存 5 家分子计划值 ÷ 留存 5 家供暖收费面积重算（缺乏分子计划时留空）。
    """
    if db is None:
        return {}, {}
    try:
        from decimal import Decimal
        from sqlalchemy import text

        cursor = start.replace(day=1)
        month_plans: Dict[Tuple[str, str], float] = {}
        period_plans: Dict[Tuple[str, str], float] = {}

        policy = resolve_scope_policy(north_three_scope=north_three_scope)
        active_subjects = _active_subjects(policy)
        zcq_members = ["BeiHai", "XiangHai", "GongRe"]
        group_members_all = ["BeiHai", "XiangHai", "GongRe", "JinZhou", "BeiFang", "JinPu", "ZhuangHe", "YanJiuYuan"]
        group_members_retained = ["BeiHai", "XiangHai", "GongRe", "ZhuangHe", "YanJiuYuan"]

        while cursor <= end:
            month_end = cursor.replace(day=monthrange(cursor.year, cursor.month)[1])
            overlap_start = max(start, cursor)
            cutoff = min(end, month_end)
            month_days = month_end.day
            period_days = (cutoff - overlap_start).days + 1
            ratio = Decimal(period_days) / Decimal(month_days)
            ym = cursor.strftime("%Y-%m")
            use_retained_sum = policy.should_use_retained_coal_plan_sum(cursor)
            active_group_members = group_members_retained if use_retained_sum else group_members_all

            rows = db.execute(text("""
                SELECT company, item, value, unit FROM paln_and_real_month_data
                WHERE period = :period AND type = 'plan'
            """), {"period": cursor.isoformat()}).mappings().all()

            cur_m: Dict[Tuple[str, str], float] = {}
            cur_p: Dict[Tuple[str, str], float] = {}

            for r in rows:
                c, it = r["company"], r["item"]
                if policy.hide_north_three_in_display and policy.is_north_three(c):
                    continue
                if c == "Group" and use_retained_sum and ("rate_" not in it or it in GROUP_RATE_PLAN_KEYS):
                    continue
                val = r["value"]
                if val is not None:
                    f_val = float(val)
                    cur_m[(c, it)] = f_val
                    # 降级均摊时单耗同样按重合天数比例折算，保证与同期/本期天数尺度匹配
                    cur_p[(c, it)] = float(Decimal(str(val)) * ratio)

            # 智能补齐主城区 (ZhuChengQu) 与全集团 (Group) 产销总量指标
            all_items = set(it for (_, it) in cur_m.keys())
            for it in all_items:
                if "rate_" in it:
                    continue
                if ("ZhuChengQu", it) not in cur_m:
                    sub_m = sum(cur_m.get((c, it), 0.0) for c in zcq_members)
                    sub_p = sum(cur_p.get((c, it), 0.0) for c in zcq_members)
                    if sub_m > 0:
                        cur_m[("ZhuChengQu", it)] = sub_m
                        cur_p[("ZhuChengQu", it)] = sub_p
                if ("Group", it) not in cur_m:
                    sub_m = sum(cur_m.get((c, it), 0.0) for c in active_group_members)
                    sub_p = sum(cur_p.get((c, it), 0.0) for c in active_group_members)
                    if sub_m > 0:
                        cur_m[("Group", it)] = sub_m
                        cur_p[("Group", it)] = sub_p

            # 若需要期间分解测算且当月全月气温齐全，优先用动态情景分解模型逐日分解并聚合区间值
            if include_period and cur_m:
                try:
                    has_full_month, _, _, _ = check_temperature_completeness(ym, db)
                except Exception:
                    has_full_month = False

                if has_full_month is True:
                    for comp_code, _ in active_subjects:
                        if comp_code in BEIHAI_SUB_CODES:
                            continue
                        try:
                            decomp = get_dynamic_daily_decomposition(
                                comp_code, ym, db, north_three_scope=north_three_scope
                            )
                        except Exception:
                            decomp = {}
                        if not decomp or decomp.get("has_full_month") is not True:
                            continue
                        d_list = decomp.get("dates") or []
                        valid_indices = [
                            idx for idx, d_str in enumerate(d_list)
                            if overlap_start <= date.fromisoformat(str(d_str)[:10]) <= cutoff
                        ]
                        if not valid_indices:
                            continue
                        for m_item in decomp.get("metrics") or []:
                            it_key = m_item.get("item")
                            daily_plans = m_item.get("daily_plans") or []
                            if not it_key or (comp_code, it_key) not in cur_m or len(daily_plans) != len(d_list):
                                continue
                            agg_val = sum(float(daily_plans[idx]) for idx in valid_indices)
                            cur_p[(comp_code, it_key)] = round(agg_val, 4)

            # 补齐庄河、研究院（及含三家口径下的北部三家）站内耗热量计划值并同步重算集团汇总
            _backfill_station_heat_plans(cur_m, cur_p, active_group_members)

            # 留存 5 家口径下重算集团 4 项单耗月计划与期间分解值（缺失分子计划时保留为空）
            if use_retained_sum:
                try:
                    area_5, area_5_net = _fetch_retained_group_areas(db, get_season_period(cursor))
                except Exception:
                    area_5, area_5_net = 0.0, 0.0
                for rate_key, rate_val in _compute_retained_group_rate_values(cur_m, area_5, area_5_net).items():
                    cur_m[("Group", rate_key)] = rate_val
                for rate_key, rate_val in _compute_retained_group_rate_values(cur_p, area_5, area_5_net).items():
                    cur_p[("Group", rate_key)] = rate_val

            for k, v in cur_m.items():
                month_plans[k] = month_plans.get(k, 0.0) + v
                if k in cur_p:
                    period_plans[k] = period_plans.get(k, 0.0) + cur_p[k]

            cursor = cutoff.replace(day=1) + timedelta(days=32)
            cursor = cursor.replace(day=1)

        return month_plans, period_plans
    except Exception:
        return {}, {}


def list_covered_months(start: date, end: date) -> List[Dict[str, Any]]:
    """
    列出统计区间 [start, end] 覆盖的自然月切片列表。
    每个切片包含该月月初至截止日 (min(end, 月末)) 的累计窗口与时间进度比例。
    """
    months: List[Dict[str, Any]] = []
    cursor = start.replace(day=1)
    while cursor <= end:
        full_days = monthrange(cursor.year, cursor.month)[1]
        month_end = cursor.replace(day=full_days)
        cutoff = min(end, month_end)
        mtd_days = cutoff.day
        months.append({
            "month_label": cursor.strftime("%Y-%m"),
            "month_start": cursor,
            "month_cutoff": cutoff,
            "mtd_days": mtd_days,
            "full_days": full_days,
            "time_progress": round(mtd_days / full_days, 4) if full_days else None,
        })
        cursor = (month_end + timedelta(days=1)).replace(day=1)
    return months


def get_heating_season_nov1(d: date) -> date:
    """获取日期所属供暖季的 11 月 1 日基准起算点（10 月及以后归入当年，1~9 月归入上一年）。"""
    season_year = d.year if d.month >= 10 else d.year - 1
    return date(season_year, 11, 1)


def map_weekly_peer_range(w_start: date, w_end: date) -> Tuple[Optional[date], Optional[date], int]:
    """
    计算周期区间的去年同期区间（精确处理闰年 2 月 29 日边界）：
    - 本期为闰年且包含 2.29 时，平年同期少一天（若以 2.29 起始则同期顺延至 3.1，避免与前段 2.28 重复；若仅 2.29 一天则无同期）；
    - 同期为闰年且本期横跨 2.28~3.01 时，闭区间 [2.28, 3.01+...] 自动包含同期 2.29（多一天）。
    """
    is_start_leap_day = (w_start.month == 2 and w_start.day == 29)
    is_end_leap_day = (w_end.month == 2 and w_end.day == 29)
    if is_start_leap_day and is_end_leap_day:
        return None, None, 0
    if is_start_leap_day:
        p_start = date(w_start.year - 1, 3, 1)
    else:
        p_start = get_peer_date(w_start)
    p_end = get_peer_date(w_end)
    if p_start > p_end:
        return None, None, 0
    return p_start, p_end, (p_end - p_start).days + 1


def build_weekly_periods(start: date, end: date) -> List[Dict[str, Any]]:
    """
    构建自本供暖季 11 月 1 日起的历周切片（每 7 天一周，剩余不足 7 天单独成段），
    并在末尾附带本次分析统计周期 [start, end]。
    """
    nov1 = get_heating_season_nov1(start)
    periods: List[Dict[str, Any]] = []
    week_idx = 1

    if nov1 < start:
        w_cursor = nov1
        while w_cursor < start:
            w_end = min(w_cursor + timedelta(days=6), start - timedelta(days=1))
            days_cnt = (w_end - w_cursor).days + 1
            label = f"第{week_idx}周" if days_cnt == 7 else f"第{week_idx}周(不足7天)"
            p_start, p_end, p_days = map_weekly_peer_range(w_cursor, w_end)
            periods.append({
                "label": label,
                "start": w_cursor,
                "end": w_end,
                "days": days_cnt,
                "peer_start": p_start,
                "peer_end": p_end,
                "peer_days": p_days,
                "is_current": False,
            })
            w_cursor = w_end + timedelta(days=1)
            week_idx += 1

    curr_days = (end - start).days + 1
    is_aligned_full_week = (start >= nov1 and (start - nov1).days % 7 == 0 and curr_days == 7)
    curr_label = f"第{week_idx}周(本期)" if is_aligned_full_week else f"本期({start.strftime('%m.%d')}-{end.strftime('%m.%d')})"
    cp_start, cp_end, cp_days = map_weekly_peer_range(start, end)
    periods.append({
        "label": curr_label,
        "start": start,
        "end": end,
        "days": curr_days,
        "peer_start": cp_start,
        "peer_end": cp_end,
        "peer_days": cp_days,
        "is_current": True,
    })
    return periods


def _expand_engine_query_keys(keys: Sequence[str]) -> List[str]:
    """将对外展示键列表展开为 HeatingAnalysisEngine 所需的底层查询键集合。"""
    raw_keys: List[str] = [k for k in keys if k not in DERIVED_EXPORT_KEYS]
    need_set = set(raw_keys)
    if "amount_industrial_commercial_heat_sales" in keys:
        for dep in ("amount_hot_water_sales", "amount_steam_sales"):
            if dep not in need_set:
                raw_keys.append(dep)
                need_set.add(dep)
    if "consumption_total_network_fill_water" in keys:
        for dep in WATER_FILL_SOURCE_KEYS:
            if dep not in need_set:
                raw_keys.append(dep)
                need_set.add(dep)
    if "eco_total_cost" in keys:
        for dep in ("eco_direct_income", "eco_marginal_profit"):
            if dep not in need_set:
                raw_keys.append(dep)
                need_set.add(dep)
    return raw_keys


def _resolve_derived_metric(
    key: str,
    calculated: Dict[str, Dict[str, Any]],
    value_field: str,
    comp_code: str = "",
) -> Optional[float]:
    """基于引擎返回结果计算报表专属派生指标，并处理合并口径的内部交易抵消与北海子口径置0/留空规范。"""
    if comp_code in BEIHAI_SUB_CODES:
        if key in BEIHAI_SUB_ZERO_FILL_KEYS:
            if key == "eco_total_cost":
                direct_income = report_value(calculated.get("eco_direct_income", {}).get(value_field))
                marginal_profit = report_value(calculated.get("eco_marginal_profit", {}).get(value_field))
                return round(direct_income - marginal_profit, 4)
            return report_value(calculated.get(key, {}).get(value_field))
        if key in BEIHAI_SUB_SUPPORTED_PROD_KEYS.get(comp_code, frozenset()):
            return report_value(calculated.get(key, {}).get(value_field))
        return None
    if comp_code in ("Group", "ZhuChengQu") and key in CONSOLIDATED_ZERO_KEYS:
        return 0.0
    if key == "amount_industrial_commercial_heat_sales":
        hw = report_value(calculated.get("amount_hot_water_sales", {}).get(value_field))
        steam = report_value(calculated.get("amount_steam_sales", {}).get(value_field))
        return round(hw + steam * STEAM_HEAT_FACTOR, 4)
    if key == "consumption_total_network_fill_water":
        total_fill = sum(
            report_value(calculated.get(dep, {}).get(value_field))
            for dep in WATER_FILL_SOURCE_KEYS
        )
        return round(total_fill, 4)
    if key == "eco_total_cost":
        direct_income = report_value(calculated.get("eco_direct_income", {}).get(value_field))
        marginal_profit = report_value(calculated.get("eco_marginal_profit", {}).get(value_field))
        return round(direct_income - marginal_profit, 4)
    if key in NETWORK_LOSS_RATE_KEYS:
        raw_val = calculated.get(key, {}).get(value_field)
        return number(raw_val) if raw_val is not None else None
    return report_value(calculated.get(key, {}).get(value_field))


def _load_kdocs_gongre_net_complaints(target_end: date) -> Dict[str, Any]:
    """
    仅在导出涉及 26-27 供暖期（结束日期 >= 2026-11-01）时，拉取一次金山文档 12345 投诉底表，
    按与日报表自动填报一致的口径（转办 + 已办结 + 类型=投诉）汇总逐日净投诉量字典。
    若网络不可达、凭证失效或解析异常，优雅降级返回 ok=False，由调用方回退原数据库取值。
    """
    if target_end < date(2026, 11, 1):
        return {"ok": False, "daily_counts": {}, "min_date": None, "max_date": None, "note": ""}
    try:
        file_bytes, filename = download_kdocs_workbook_bytes()
        parsed = calculate_complaint_statistics(file_bytes, target_end.isoformat())
        records = parsed.get("records") or []
        daily_counts: Dict[date, int] = {}
        min_d: Optional[date] = None
        max_d: Optional[date] = None
        for rec in records:
            d_str = rec.get("date")
            if not d_str:
                continue
            try:
                rec_d = date.fromisoformat(str(d_str)[:10])
            except ValueError:
                continue
            if min_d is None or rec_d < min_d:
                min_d = rec_d
            if max_d is None or rec_d > max_d:
                max_d = rec_d
            if (
                rec.get("source") == "转办"
                and rec.get("status") == "已办结"
                and normalize_complaint_text(rec.get("type")) == "投诉"
            ):
                daily_counts[rec_d] = daily_counts.get(rec_d, 0) + 1
        if min_d is None or max_d is None:
            return {
                "ok": False,
                "daily_counts": {},
                "min_date": None,
                "max_date": None,
                "note": "12345底表无有效日期记录，主城区/供热公司净投诉量沿用数据库原值",
            }
        return {
            "ok": True,
            "daily_counts": daily_counts,
            "min_date": min_d,
            "max_date": max_d,
            "filename": filename,
            "note": f"主城区/供热公司净投诉量已按12345底表重算({min_d.isoformat()}~{max_d.isoformat()}，去年同期沿用库值)",
        }
    except Exception as exc:
        return {
            "ok": False,
            "daily_counts": {},
            "min_date": None,
            "max_date": None,
            "note": f"12345底表拉取失败，主城区/供热公司净投诉量已回退数据库原值({exc})",
        }


def _fetch_complaint_area_map(db: Session, season_period: str) -> Dict[str, float]:
    """读取指定供暖期用于重算万平方米净投诉量的供暖收费面积字典（万㎡）。"""
    rows = db.execute(text("""
        SELECT company, value
        FROM constant_data
        WHERE period = :period
          AND item = 'amount_heating_fee_area'
          AND company IN ('GongRe', 'ZhuangHe', 'YanJiuYuan', 'JinZhou', 'BeiFang', 'JinPu')
    """), {"period": season_period}).mappings().all()
    area_map = {str(r["company"]): float(r["value"] or 0.0) for r in rows}
    area_5 = sum(area_map.get(c, 0.0) for c in RETAINED_GROUP_COMPANIES)
    area_8 = area_5 + sum(area_map.get(c, 0.0) for c in ("JinZhou", "BeiFang", "JinPu"))
    return {
        "GongRe": area_map.get("GongRe", 0.0),
        "ZhuChengQu": area_map.get("GongRe", 0.0),
        "area_5": area_5,
        "area_8": area_8,
    }


def _apply_kdocs_gongre_net_complaints(
    vals: Dict[Tuple[str, str], Optional[float]],
    w_start: date,
    w_end: date,
    *,
    kdocs_bundle: Optional[Dict[str, Any]],
    db: Optional[Session] = None,
    area_cache: Optional[Dict[str, Dict[str, float]]] = None,
    policy: Optional[UnitScopePolicy] = None,
    is_peer: bool = False,
) -> None:
    """
    若 [w_start, w_end] 完整处于金山文档 12345 底表日期覆盖范围内，
    按（转办 + 已办结 + 类型=投诉）重算供热公司净投诉量，并联动重算主城区、集团汇总及其万平方米净投诉量。
    """
    if not kdocs_bundle or not kdocs_bundle.get("ok"):
        return
    min_d: Optional[date] = kdocs_bundle.get("min_date")
    max_d: Optional[date] = kdocs_bundle.get("max_date")
    if min_d is None or max_d is None or w_start < min_d or w_end > max_d:
        return

    daily_counts: Dict[date, int] = kdocs_bundle.get("daily_counts") or {}
    new_gr = 0.0
    cur = w_start
    while cur <= w_end:
        new_gr += float(daily_counts.get(cur, 0))
        cur += timedelta(days=1)

    old_gr = float(vals.get(("GongRe", "amount_daily_net_complaints")) or 0.0)
    delta = new_gr - old_gr

    active_policy = policy or resolve_scope_policy()
    area_info: Dict[str, float] = {}
    if db is not None:
        season = get_season_period(w_end)
        if area_cache is not None:
            if season not in area_cache:
                try:
                    area_cache[season] = _fetch_complaint_area_map(db, season)
                except Exception:
                    area_cache[season] = {}
            area_info = area_cache[season]
        else:
            try:
                area_info = _fetch_complaint_area_map(db, season)
            except Exception:
                area_info = {}

    if ("GongRe", "amount_daily_net_complaints") in vals:
        vals[("GongRe", "amount_daily_net_complaints")] = new_gr
        if ("GongRe", "amount_daily_net_complaints_per_10k_m2") in vals and area_info.get("GongRe", 0.0) > 0:
            vals[("GongRe", "amount_daily_net_complaints_per_10k_m2")] = new_gr / area_info["GongRe"]

    if ("ZhuChengQu", "amount_daily_net_complaints") in vals:
        new_zc = max(0.0, float(vals.get(("ZhuChengQu", "amount_daily_net_complaints")) or 0.0) + delta)
        vals[("ZhuChengQu", "amount_daily_net_complaints")] = new_zc
        if ("ZhuChengQu", "amount_daily_net_complaints_per_10k_m2") in vals and area_info.get("ZhuChengQu", 0.0) > 0:
            vals[("ZhuChengQu", "amount_daily_net_complaints_per_10k_m2")] = new_zc / area_info["ZhuChengQu"]

    if ("Group", "amount_daily_net_complaints") in vals:
        new_grp = max(0.0, float(vals.get(("Group", "amount_daily_net_complaints")) or 0.0) + delta)
        vals[("Group", "amount_daily_net_complaints")] = new_grp
        grp_area = active_policy.group_area_for_window(
            area_info.get("area_8", 0.0),
            area_info.get("area_5", 0.0),
            w_start,
            w_end,
            is_peer=is_peer,
        )
        if ("Group", "amount_daily_net_complaints_per_10k_m2") in vals and grp_area > 0:
            vals[("Group", "amount_daily_net_complaints_per_10k_m2")] = new_grp / grp_area


def _query_subjects_metrics(
    engine: HeatingAnalysisEngine,
    keys: Sequence[str],
    w_start: date,
    w_end: date,
    *,
    include_peer: bool = False,
    subjects: Optional[Sequence[Tuple[str, str]]] = None,
    kdocs_bundle: Optional[Dict[str, Any]] = None,
    db: Optional[Session] = None,
    area_cache: Optional[Dict[str, Dict[str, float]]] = None,
    policy: Optional[UnitScopePolicy] = None,
) -> Tuple[Dict[Tuple[str, str], Optional[float]], Dict[Tuple[str, str], Optional[float]]]:
    """统一通过 HeatingAnalysisEngine 批量计算有效主体指定区间的本期（及可选同期）指标值。"""
    curr_vals: Dict[Tuple[str, str], Optional[float]] = {}
    peer_vals: Dict[Tuple[str, str], Optional[float]] = {}
    active_subjects = list(subjects) if subjects is not None else _active_subjects()

    for comp_code, _ in active_subjects:
        subject_keys = (
            list(keys)
            if comp_code == "ZhuChengQu"
            else [k for k in keys if k not in ZHUCHENGQU_ONLY_KEYS]
        )
        subject_engine_keys = _expand_engine_query_keys(subject_keys)
        try:
            calculated = engine.compute_analysis_rows(
                comp_code, subject_engine_keys, w_start, w_end, aggregate=True, clip_to_season=False
            )
            for k in subject_keys:
                curr_vals[(comp_code, k)] = _resolve_derived_metric(k, calculated, "value_biz_date", comp_code)
                if include_peer:
                    peer_vals[(comp_code, k)] = _resolve_derived_metric(k, calculated, "value_peer_date", comp_code)
        except Exception:
            for k in subject_keys:
                if comp_code in BEIHAI_SUB_CODES:
                    fallback: Optional[float] = (
                        0.0
                        if (k in BEIHAI_SUB_ZERO_FILL_KEYS or k in BEIHAI_SUB_SUPPORTED_PROD_KEYS.get(comp_code, frozenset()))
                        else None
                    )
                else:
                    fallback = None if k in NETWORK_LOSS_RATE_KEYS else 0.0
                curr_vals[(comp_code, k)] = fallback
                if include_peer:
                    peer_vals[(comp_code, k)] = fallback

    if kdocs_bundle and ("amount_daily_net_complaints" in keys or "amount_daily_net_complaints_per_10k_m2" in keys):
        _apply_kdocs_gongre_net_complaints(
            curr_vals, w_start, w_end,
            kdocs_bundle=kdocs_bundle, db=db, area_cache=area_cache, policy=policy, is_peer=False,
        )
        if include_peer:
            p_start = get_peer_date(w_start)
            p_end = get_peer_date(w_end)
            _apply_kdocs_gongre_net_complaints(
                peer_vals, p_start, p_end,
                kdocs_bundle=kdocs_bundle, db=db, area_cache=area_cache, policy=policy, is_peer=True,
            )

    return curr_vals, peer_vals


def _sum_optional_decimals(vals: Sequence[Any]) -> Optional[float]:
    """将序列中的非空数值相加；全部为空时返回 None，部分为空时忽略空项。"""
    non_null = [float(v) for v in vals if v is not None]
    if not non_null:
        return None
    return round(sum(non_null), 4)


def _summarize_weather_and_hdd20(
    daily_map: Dict[date, Dict[str, Any]],
    w_start: Optional[date],
    w_end: Optional[date],
) -> Dict[str, Optional[float]]:
    """根据逐日气温映射统计区间平均气温、累计 HDD20 (℃·日) 与日均 HDD20 (℃/日)。"""
    if w_start is None or w_end is None or w_start > w_end:
        return {"avg_temp": None, "hdd20_sum": None, "hdd20_avg": None}
    temps: List[float] = []
    hdds: List[float] = []
    cur = w_start
    while cur <= w_end:
        row = daily_map.get(cur)
        t_avg = row.get("aver_temp") if row else None
        if t_avg is not None:
            t_f = float(t_avg)
            temps.append(t_f)
            hdds.append(max(20.0 - t_f, 0.0))
        cur += timedelta(days=1)
    if not temps:
        return {"avg_temp": None, "hdd20_sum": None, "hdd20_avg": None}
    return {
        "avg_temp": round(sum(temps) / len(temps), 2),
        "hdd20_sum": round(sum(hdds), 2),
        "hdd20_avg": round(sum(hdds) / len(hdds), 2),
    }


def compute_monthly_cumulative_data(
    db: Session,
    engine: HeatingAnalysisEngine,
    keys: List[str],
    month_info: Dict[str, Any],
    *,
    subjects: Optional[Sequence[Tuple[str, str]]] = None,
    north_three_scope: Optional[str] = None,
    kdocs_bundle: Optional[Dict[str, Any]] = None,
    area_cache: Optional[Dict[str, Dict[str, float]]] = None,
    policy: Optional[UnitScopePolicy] = None,
) -> Dict[str, Any]:
    """
    计算指定月份切片 (月初 ~ 截止日) 各主体各指标的当月累计实际值、同期累计值、月度计划值及气象均值。
    """
    m_start: date = month_info["month_start"]
    m_cutoff: date = month_info["month_cutoff"]
    curr_vals, peer_vals = _query_subjects_metrics(
        engine, keys, m_start, m_cutoff,
        include_peer=True, subjects=subjects,
        kdocs_bundle=kdocs_bundle, db=db, area_cache=area_cache, policy=policy,
    )

    # 复用单月口径提取该月度计划值（含主城区与集团层级自动聚合，Sheet 6 仅需月度计划无需期间动态分解）
    try:
        single_month_plans, _ = compute_period_and_month_plans(
            db, m_start, m_cutoff, include_period=False, north_three_scope=north_three_scope
        )
    except TypeError:
        single_month_plans, _ = compute_period_and_month_plans(db, m_start, m_cutoff)
    mtd_weather = compute_period_weather(
        db, m_start, m_cutoff, get_peer_date(m_start), get_peer_date(m_cutoff),
        m_start, m_cutoff, False
    )
    return {
        "meta": month_info,
        "curr": curr_vals,
        "peer": peer_vals,
        "plans": single_month_plans,
        "weather": mtd_weather,
    }


def _calc_plan_comparison(
    actual_val: Optional[float],
    raw_plan: Optional[float],
    decimals: int,
    diff_when_zero_plan: bool = False,
) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """计算计划值舍入结果、计划完成率及实际与计划的差额（实际 - 计划）。"""
    if raw_plan is None:
        return None, None, None
    plan_val = round(float(raw_plan), decimals)
    rate: Optional[float] = None
    diff: Optional[float] = None
    if actual_val is not None:
        if plan_val > 0:
            rate = round(actual_val / plan_val, 4)
            diff = round(actual_val - plan_val, decimals)
        elif diff_when_zero_plan:
            diff = round(actual_val - plan_val, decimals)
    return plan_val, rate, diff


def _style_metric_row(
    ws,
    row_idx: int,
    col_count: int,
    *,
    is_summary: bool,
    decimals: int,
    percent_cols: Tuple[int, ...],
    center_cols: Tuple[int, ...],
    left_cols: Tuple[int, ...],
    int_cols: Tuple[int, ...] = (),
    signed_percent_cols: Tuple[int, ...] = (),
    diff_cols: Tuple[int, ...] = (),
    is_percent_metric: bool = False,
    data_font: Font,
    bold_data_font: Font,
    data_border: Border,
    alt_fill: PatternFill,
    summary_fill: PatternFill,
    style_reg: Optional[_StyleRegistry] = None,
) -> None:
    """统一应用指标对比明细行的字体、底纹、边框、对齐与数字格式。"""
    fill_kind = "summary" if is_summary else ("alt" if row_idx % 2 == 1 else "none")
    dec_fmt = "#,##0" if decimals == 0 else f"#,##0.{'0' * decimals}"

    for col_i in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=col_i)
        if col_i in center_cols:
            align = "center"
            num_fmt = "General"
        elif col_i in left_cols:
            align = "left"
            num_fmt = "General"
        else:
            align = "right"
            if cell.value is None:
                num_fmt = "General"
            elif col_i in signed_percent_cols:
                num_fmt = "+0.0%;-0.0%;0.0%"
            elif col_i in percent_cols:
                num_fmt = "0.0%"
            elif is_percent_metric:
                num_fmt = "+0.00%;-0.00%;0.00%" if col_i in diff_cols else "0.00%"
            elif col_i in int_cols:
                num_fmt = "#,##0"
            else:
                num_fmt = dec_fmt

        if style_reg is not None:
            cell.style = style_reg.get(bold=is_summary, fill_kind=fill_kind, align=align, num_fmt=num_fmt)
        else:
            cell.font = bold_data_font if is_summary else data_font
            cell.border = data_border
            if is_summary:
                cell.fill = summary_fill
            elif row_idx % 2 == 1:
                cell.fill = alt_fill
            cell.alignment = _ALIGN_CENTER if align == "center" else (_ALIGN_LEFT if align == "left" else _ALIGN_RIGHT)
            if num_fmt != "General":
                cell.number_format = num_fmt


def _write_daily_wide_sheet(
    wb: openpyxl.Workbook,
    *,
    engine: HeatingAnalysisEngine,
    keys: Sequence[str],
    start: date,
    end: date,
    peer_start: date,
    peer_end: date,
    prev_start: Optional[date],
    prev_end: Optional[date],
    has_prev: bool,
    daily_weather_map: Dict[date, Dict[str, Any]],
    subjects: Optional[Sequence[Tuple[str, str]]] = None,
    scope_desc: str = "",
    kdocs_bundle: Optional[Dict[str, Any]] = None,
    db: Optional[Session] = None,
    area_cache: Optional[Dict[str, Dict[str, float]]] = None,
    policy: Optional[UnitScopePolicy] = None,
    complaint_note: str = "",
    data_font: Font,
    bold_data_font: Font,
    data_border: Border,
    alt_fill: PatternFill,
    summary_fill: PatternFill,
    style_reg: Optional[_StyleRegistry] = None,
) -> None:
    """生成 Sheet 8：本期、同期、上期每日 × 当前口径有效主体全量指标宽表。"""
    active_subjects = list(subjects) if subjects is not None else _active_subjects()
    ws8 = wb.create_sheet(title="每日分主体指标宽表")
    prev_desc = f" | 上期: {prev_start.isoformat()}~{prev_end.isoformat()}" if (has_prev and prev_start and prev_end) else ""
    scope_seg = f" | 口径: {scope_desc}" if scope_desc else ""
    complaint_seg = f" | {complaint_note}" if complaint_note else ""
    ws8.cell(
        row=1,
        column=1,
        value=(
            f"供暖集团每日分主体全量指标明细宽表 "
            f"[本期: {start.isoformat()}~{end.isoformat()} | 同期: {peer_start.isoformat()}~{peer_end.isoformat()}{prev_desc}{scope_seg}{complaint_seg} | "
            f"气象四列仅在集团全口径汇总行展示；主城区专属9项指标仅在主城区汇总行展示]"
        ),
    )
    headers8 = [
        "日期", "主体编码", "单位名称",
        "主城区最高气温(℃)", "主城区最低气温(℃)", "主城区平均气温(℃)", "采暖度日数HDD20(℃·日)",
    ] + [f"{label}({unit})" for _, _, label, unit, _, _ in ALL_EXPORT_METRICS]
    ws8.append(headers8)

    side_specs: List[Tuple[str, date, date]] = [("本期", start, end), ("同期", peer_start, peer_end)]
    if has_prev and prev_start and prev_end:
        side_specs.append(("上期", prev_start, prev_end))

    metric_formats = [
        "0.00%" if k in PERCENT_VALUE_KEYS else ("#,##0" if dec == 0 else f"#,##0.{'0' * dec}")
        for _, k, _, _, _, dec in ALL_EXPORT_METRICS
    ]

    seen_days: set[date] = set()
    row_idx8 = 3
    for _, s_start, s_end in side_specs:
        cur_day = s_start
        while cur_day <= s_end:
            if cur_day in seen_days:
                cur_day += timedelta(days=1)
                continue
            seen_days.add(cur_day)

            day_vals, _ = _query_subjects_metrics(
                engine, keys, cur_day, cur_day,
                include_peer=False, subjects=active_subjects,
                kdocs_bundle=kdocs_bundle, db=db, area_cache=area_cache, policy=policy,
            )
            w_row = daily_weather_map.get(cur_day, {})
            t_max = w_row.get("max_temp")
            t_min = w_row.get("min_temp")
            t_avg = w_row.get("aver_temp")
            hdd20_day = round(max(20.0 - float(t_avg), 0.0), 2) if t_avg is not None else None

            for comp_code, comp_cn in active_subjects:
                is_summary = comp_code in ("Group", "ZhuChengQu")
                is_group = comp_code == "Group"
                fill_kind = "summary" if is_summary else ("alt" if row_idx8 % 2 == 1 else "none")
                row_data8: List[Any] = [
                    cur_day.isoformat(),
                    comp_code,
                    comp_cn,
                    t_max if is_group else None,
                    t_min if is_group else None,
                    t_avg if is_group else None,
                    hdd20_day if is_group else None,
                ] + [
                    None if (k in ZHUCHENGQU_ONLY_KEYS and comp_code != "ZhuChengQu") else day_vals.get((comp_code, k))
                    for k in keys
                ]

                ws8.append(row_data8)
                for col_i, val in enumerate(row_data8, start=1):
                    cell = ws8.cell(row=row_idx8, column=col_i)
                    if col_i in (1, 2):
                        align = "center"
                        num_fmt = "General"
                    elif col_i == 3:
                        align = "left"
                        num_fmt = "General"
                    else:
                        align = "right"
                        if val is None:
                            num_fmt = "General"
                        elif col_i <= 7:
                            num_fmt = "0.00"
                        else:
                            num_fmt = metric_formats[col_i - 8]

                    if style_reg is not None:
                        cell.style = style_reg.get(bold=is_summary, fill_kind=fill_kind, align=align, num_fmt=num_fmt)
                    else:
                        cell.font = bold_data_font if is_summary else data_font
                        cell.border = data_border
                        if is_summary:
                            cell.fill = summary_fill
                        elif row_idx8 % 2 == 1:
                            cell.fill = alt_fill
                        cell.alignment = _ALIGN_CENTER if align == "center" else (_ALIGN_LEFT if align == "left" else _ALIGN_RIGHT)
                        if num_fmt != "General":
                            cell.number_format = num_fmt
                row_idx8 += 1

            cur_day += timedelta(days=1)

    _apply_styles_to_sheet(ws8, "每日分主体指标宽表", header_row_idx=2)


def _load_spot_capped_dates() -> set[str]:
    """从 project_settings.json 读取全局二级限价日期配置（空列表表示不启用限价替换）。"""
    section = get_settings_section(
        "spot_electricity",
        project_key="daily_report_25_26",
        defaults={"capped_dates": ["2026-12-16"]},
    )
    raw = section.get("capped_dates")
    if not isinstance(raw, list):
        return {"2026-12-16"}
    cleaned: set[str] = set()
    for item in raw:
        token = str(item or "").strip()
        if not token:
            continue
        try:
            cleaned.add(date.fromisoformat(token).isoformat())
        except ValueError:
            continue
    return cleaned


def _write_spot_plant_analysis_sheet(
    wb: openpyxl.Workbook,
    *,
    norm_spot_rows: Sequence[Dict[str, Any]],
    start: date,
    end: date,
    spot_start: date,
    data_font: Font,
    bold_data_font: Font,
    data_border: Border,
    alt_fill: PatternFill,
    summary_fill: PatternFill,
    style_reg: Optional[_StyleRegistry] = None,
) -> None:
    """生成 Sheet 9：电力现货电厂数据分析（两厂结算汇总与波形相关性 + 单价区间分布 + 自 11 月 1 日逐日趋势）。"""
    applied_capped_dates = sorted({
        r["trade_date_str"] for r in norm_spot_rows if r.get("is_price_capped") and r.get("trade_date_str")
    })
    capped_title_suffix = f" | 二级限价日: {','.join(applied_capped_dates)}" if applied_capped_dates else ""
    ws9 = wb.create_sheet(title="电力现货电厂分析")
    ws9.cell(
        row=1,
        column=1,
        value=(
            f"辽宁电力现货市场与热电厂量价深度分析表 "
            f"[本期窗口: {start.isoformat()}~{end.isoformat()} | 累计窗口: {spot_start.isoformat()}~{end.isoformat()}{capped_title_suffix}]"
        ),
    )

    period_rows = [
        r for r in norm_spot_rows
        if r.get("trade_date_str") and start.isoformat() <= r["trade_date_str"] <= end.isoformat()
    ]
    season_summary = compute_spot_window_summary(norm_spot_rows, spot_start, end)
    period_summary = compute_spot_window_summary(period_rows, start, end)

    section_fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
    section_font = Font(name="Microsoft YaHei", size=10, bold=True, color="1F4E79")
    sub_header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    sub_header_font = Font(name="Microsoft YaHei", size=9, bold=True, color="FFFFFF")
    align_center = Alignment(horizontal="center", vertical="center")
    align_left = Alignment(horizontal="left", vertical="center")
    align_right = Alignment(horizontal="right", vertical="center")

    def _write_section_banner(row_i: int, title: str, col_span: int) -> None:
        ws9.row_dimensions[row_i].height = 22
        c = ws9.cell(row=row_i, column=1, value=title)
        c.font = section_font
        c.alignment = align_left
        for ci in range(1, col_span + 1):
            sc = ws9.cell(row=row_i, column=ci)
            sc.fill = section_fill
            sc.border = data_border

    def _write_table_header(row_i: int, headers: Sequence[str]) -> None:
        ws9.row_dimensions[row_i].height = 24
        for ci, h in enumerate(headers, start=1):
            hc = ws9.cell(row=row_i, column=ci, value=h)
            hc.fill = sub_header_fill
            hc.font = sub_header_font
            hc.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            hc.border = data_border

    # -------------------------------------------------------------------------
    # 区块 1：两厂量价结算与波形相关性汇总
    # -------------------------------------------------------------------------
    sec1_headers = [
        "统计窗口", "分析对象", "覆盖天数", "有效点位数", "预期点位数",
        "日前均价(元/MWh)", "日前最高(元/MWh)", "日前最低(元/MWh)",
        "实时均价(元/MWh)", "实时最高(元/MWh)", "实时最低(元/MWh)", "平均价差(元/MWh)",
        "日前负电价点数", "日前负电价占比", "实时负电价点数", "实时负电价占比",
        "售电量(MWh)", "现货电费-实时账单(元)", "合约差价电费(元)", "电量电费收入-实时(元)",
        "平均现货电价-实时(元/MWh)", "较实时均价浮动率",
        "现货电费-日前测算(元)", "日前较实时电费差额(元)", "电量电费收入-日前测算(元)",
        "平均现货电价-日前测算(元/MWh)", "日前较实时均价差(元/MWh)",
        "对日前相关系数(日内去均值)", "对日前相关系数(全局)",
        "对实时相关系数(日内去均值)", "对实时相关系数(全局)",
    ]
    cur_row = 3
    capped_banner_note = f"（实时电价已按二级限价口径计算：{', '.join(applied_capped_dates)}）" if applied_capped_dates else ""
    _write_section_banner(cur_row, f"一、市场均价、两厂量价结算及波形相关性汇总（含本期 {start.isoformat()}~{end.isoformat()} 与自 {spot_start.isoformat()} 起累计）{capped_banner_note}", len(sec1_headers))
    cur_row += 1
    _write_table_header(cur_row, sec1_headers)
    cur_row += 1

    window_bundles = [
        (f"本期({start.strftime('%m.%d')}-{end.strftime('%m.%d')})", period_summary),
        (f"自{spot_start.strftime('%m.%d')}起累计", season_summary),
    ]
    for w_name, summ in window_bundles:
        # 市场大盘行
        mkt_row = [
            w_name, "全省市场大盘", summ["day_count"], summ["point_count"], summ["expected_points"],
            summ["avg_da"], summ["max_da"], summ["min_da"],
            summ["avg_rt"], summ["max_rt"], summ["min_rt"], summ["avg_spread"],
            summ["da_neg_points"], summ["da_neg_ratio"], summ["rt_neg_points"], summ["rt_neg_ratio"],
            None, None, None, None, None, None, None, None, None, None, None, None, None, None, None,
        ]
        for ci, val in enumerate(mkt_row, start=1):
            cell = ws9.cell(row=cur_row, column=ci, value=val)
            align = "center" if ci <= 2 else "right"
            if val is None or ci <= 2:
                num_fmt = "General"
            elif ci in (3, 4, 5, 13, 15):
                num_fmt = "#,##0"
            elif ci in (14, 16):
                num_fmt = "0.0%"
            else:
                num_fmt = "#,##0.00"
            if style_reg is not None:
                cell.style = style_reg.get(bold=True, fill_kind="summary", align=align, num_fmt=num_fmt)
            else:
                cell.font = bold_data_font
                cell.fill = summary_fill
                cell.border = data_border
                cell.alignment = align_center if ci <= 2 else align_right
                if num_fmt != "General":
                    cell.number_format = num_fmt
        cur_row += 1

        # 北海热电厂 & 香海热电厂行
        for plant_key in ("beihai", "xianghai"):
            p = summ["plants"][plant_key]
            p_row = [
                w_name, p["plant_cn"], summ["day_count"], summ["point_count"], summ["expected_points"],
                None, None, None, None, None, None, None, None, None, None, None,
                p["sales"], p["spot_fee"], p["contract_fee"], p["revenue_fee"],
                p["avg_spot_price"], p["diff_rate"],
                p["da_spot_fee"], p["da_spot_fee_diff"], p["da_revenue_fee"],
                p["avg_da_spot_price"], p["avg_da_price_diff"],
                p["corr_da_intraday"], p["corr_da_global"], p["corr_rt_intraday"], p["corr_rt_global"],
            ]
            fill_kind = "alt" if cur_row % 2 == 1 else "none"
            for ci, val in enumerate(p_row, start=1):
                cell = ws9.cell(row=cur_row, column=ci, value=val)
                align = "center" if ci <= 2 else "right"
                if val is None or ci <= 2:
                    num_fmt = "General"
                elif ci in (3, 4, 5):
                    num_fmt = "#,##0"
                elif ci == 22:
                    num_fmt = "+0.00%;-0.00%;0.00%"
                elif ci in (18, 19, 20, 23, 24, 25):
                    num_fmt = "#,##0"
                elif ci >= 28:
                    num_fmt = "+0.00;-0.00;0.00"
                else:
                    num_fmt = "#,##0.00"
                if style_reg is not None:
                    cell.style = style_reg.get(bold=False, fill_kind=fill_kind, align=align, num_fmt=num_fmt)
                else:
                    cell.font = data_font
                    if cur_row % 2 == 1:
                        cell.fill = alt_fill
                    cell.border = data_border
                    cell.alignment = align_center if ci <= 2 else align_right
                    if num_fmt != "General":
                        cell.number_format = num_fmt
            cur_row += 1

    # -------------------------------------------------------------------------
    # 区块 2：现货单价区间 · 上网电量分布
    # -------------------------------------------------------------------------
    cur_row += 1
    sec2_headers = [
        "统计窗口", "电价测算基准", "统计对象", "单价区间(元/MWh)", "区间分类",
        "上网电量(MWh)", "电量占比", "覆盖时段点数", "时段占比", "加权平均电价(元/MWh)",
    ]
    _write_section_banner(cur_row, "二、现货单价区间 · 上网电量分布统计（负电价 / 低电价 / 常规基准 / 高电价）", len(sec2_headers))
    cur_row += 1
    _write_table_header(cur_row, sec2_headers)
    cur_row += 1

    dist_windows = [
        (f"本期({start.strftime('%m.%d')}-{end.strftime('%m.%d')})", period_rows),
        (f"自{spot_start.strftime('%m.%d')}起累计", norm_spot_rows),
    ]
    for w_name, w_rows in dist_windows:
        for basis_key, basis_cn in (("real_time", "实时电价口径"), ("day_ahead", "日前电价口径")):
            for plant_key, plant_cn in (("all", "两厂总计"), ("beihai", "北海热电厂"), ("xianghai", "香海热电厂")):
                is_total_plant = plant_key == "all"
                for item in compute_price_interval_distribution(w_rows, plant_key, basis_key):
                    d_row = [
                        w_name, basis_cn, plant_cn, item["label"], item["name"],
                        item["sales"], item["sales_ratio"], item["point_count"], item["point_ratio"], item["avg_price"],
                    ]
                    fill_kind = "summary" if is_total_plant else ("alt" if cur_row % 2 == 1 else "none")
                    for ci, val in enumerate(d_row, start=1):
                        cell = ws9.cell(row=cur_row, column=ci, value=val)
                        align = "center" if ci <= 5 else "right"
                        if val is None or ci <= 5:
                            num_fmt = "General"
                        elif ci in (7, 9):
                            num_fmt = "0.0%"
                        elif ci == 8:
                            num_fmt = "#,##0"
                        else:
                            num_fmt = "#,##0.00"
                        if style_reg is not None:
                            cell.style = style_reg.get(bold=is_total_plant, fill_kind=fill_kind, align=align, num_fmt=num_fmt)
                        else:
                            cell.font = bold_data_font if is_total_plant else data_font
                            cell.border = data_border
                            if is_total_plant:
                                cell.fill = summary_fill
                            elif cur_row % 2 == 1:
                                cell.fill = alt_fill
                            cell.alignment = align_center if ci <= 5 else align_right
                            if num_fmt != "General":
                                cell.number_format = num_fmt
                    cur_row += 1

    # -------------------------------------------------------------------------
    # 区块 3：自 11 月 1 日起逐日电力现货价格与两厂量价明细
    # -------------------------------------------------------------------------
    cur_row += 1
    sec3_headers = [
        "交易日期", "点位数",
        "日前均价(元/MWh)", "日前最高(元/MWh)", "日前最低(元/MWh)",
        "实时均价(元/MWh)", "实时最高(元/MWh)", "实时最低(元/MWh)", "平均价差(元/MWh)",
        "日前负电价点数", "实时负电价点数",
        "北海售电量(MWh)", "北海实时现货电费(元)", "北海合约电费(元)", "北海总电费收入(元)", "北海实时加权均价(元/MWh)",
        "香海售电量(MWh)", "香海实时现货电费(元)", "香海合约电费(元)", "香海总电费收入(元)", "香海实时加权均价(元/MWh)",
        "两厂合计售电量(MWh)", "电价口径标注",
    ]
    _write_section_banner(cur_row, f"三、逐日电力现货市场价格与两厂量价指标趋势 [{spot_start.isoformat()} ~ {end.isoformat()}]", len(sec3_headers))
    cur_row += 1
    _write_table_header(cur_row, sec3_headers)
    cur_row += 1

    for d_item in compute_spot_daily_series(norm_spot_rows):
        bh = d_item["beihai"]
        xh = d_item["xianghai"]
        if d_item.get("is_price_capped"):
            raw_avg_rt = d_item.get("raw_avg_rt")
            capped_note = f"二级限价(原均价 {raw_avg_rt:.2f})" if raw_avg_rt is not None else "二级限价"
        else:
            capped_note = ""
        daily_row = [
            d_item["trade_date"], d_item["point_count"],
            d_item["avg_da"], d_item["max_da"], d_item["min_da"],
            d_item["avg_rt"], d_item["max_rt"], d_item["min_rt"], d_item["avg_spread"],
            d_item["da_neg_points"], d_item["rt_neg_points"],
            bh["sales"], bh["spot_fee"], bh["contract_fee"], bh["revenue_fee"], bh["avg_spot_price"],
            xh["sales"], xh["spot_fee"], xh["contract_fee"], xh["revenue_fee"], xh["avg_spot_price"],
            d_item["total_sales"], capped_note,
        ]
        fill_kind = "alt" if cur_row % 2 == 1 else "none"
        for ci, val in enumerate(daily_row, start=1):
            cell = ws9.cell(row=cur_row, column=ci, value=val)
            if ci == len(sec3_headers):
                align = "left"
                num_fmt = "General"
            else:
                align = "center" if ci <= 2 else "right"
                if val is None or ci <= 2:
                    num_fmt = "General"
                elif ci in (10, 11, 13, 14, 15, 18, 19, 20):
                    num_fmt = "#,##0"
                else:
                    num_fmt = "#,##0.00"
            if style_reg is not None:
                cell.style = style_reg.get(bold=False, fill_kind=fill_kind, align=align, num_fmt=num_fmt)
            else:
                cell.font = data_font
                cell.border = data_border
                if cur_row % 2 == 1:
                    cell.fill = alt_fill
                cell.alignment = align_center if ci <= 2 else align_right
                if num_fmt != "General":
                    cell.number_format = num_fmt
        cur_row += 1

    # 统一主标题与列宽自适应
    ws9.row_dimensions[1].height = 28
    ws9.cell(row=1, column=1).font = Font(name="Microsoft YaHei", size=13, bold=True, color="1F4E79")
    ws9.cell(row=1, column=1).alignment = Alignment(vertical="center")
    for col in ws9.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = 0
        for cell in col:
            if cell.row == 1:
                continue
            val_str = str(cell.value or "")
            # 跳过横向跨列的分区标题文字测宽
            if cell.fill == section_fill:
                continue
            cell_len = sum(2 if ord(ch) > 127 else 1 for ch in val_str)
            if cell_len > max_len:
                max_len = cell_len
        ws9.column_dimensions[col_letter].width = min(max(max_len + 3, 13), 60)


def generate_period_report_xlsx(
    db: Session,
    start: date,
    end: date,
    include_prev: bool = True,
    north_three_scope: Optional[str] = None,
    split_beihai: bool = False,
) -> io.BytesIO:
    """
    生成周期运行汇报综合多维数据分析 XLSX 报表（包含 9 个标准 Sheet）。
    支持 north_three_scope ('include'/'exclude' 或 'normal'/'stop_report'/'comparable') 控制北部三家单位口径。
    支持 split_beihai=True 时在北海热电厂后紧跟输出北海热电联产与北海水炉两个子口径。
    返回内存中的二进制字节流。
    """
    policy = resolve_scope_policy(north_three_scope=north_three_scope)
    active_subjects = _active_subjects(policy, split_beihai=split_beihai)
    _, scope_detail_label = _format_scope_desc(policy, len(active_subjects), split_beihai=split_beihai)
    exclude_north_three = policy.hide_north_three_in_display

    comp_dates = compute_comparison_dates(start, end, include_prev)
    peer_start = comp_dates["peer_start"]
    peer_end = comp_dates["peer_end"]
    prev_start = comp_dates["prev_start"]
    prev_end = comp_dates["prev_end"]
    has_prev = comp_dates["include_prev"]

    wb = openpyxl.Workbook()
    # 移除默认创建的空 Sheet
    default_sheet = wb.active
    if default_sheet is not None:
        wb.remove(default_sheet)

    # 边框与字体
    data_font = Font(name="Microsoft YaHei", size=9)
    bold_data_font = Font(name="Microsoft YaHei", size=9, bold=True)
    thin_side = Side(border_style="thin", color="E0E0E0")
    data_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    alt_fill = PatternFill(start_color="F9FAFB", end_color="F9FAFB", fill_type="solid")
    summary_fill = PatternFill(start_color="F0F4F8", end_color="F0F4F8", fill_type="solid")
    style_reg = _StyleRegistry(
        wb,
        data_font=data_font,
        bold_data_font=bold_data_font,
        data_border=data_border,
        alt_fill=alt_fill,
        summary_fill=summary_fill,
    )

    # 3. 提取业务数据（预加载供暖季至今及同期底表，极速批量计算本期、同期、上期与当月累计）
    engine = HeatingAnalysisEngine(db, north_three_scope=north_three_scope)
    nov1 = get_heating_season_nov1(start)
    preload_curr_start = min(nov1, start.replace(day=1), prev_start or start)
    preload_peer_start = min(get_peer_date(nov1), get_peer_date(start.replace(day=1)), peer_start)
    preload_peer_end = max(peer_end, get_peer_date(end))
    preload_ranges = [(preload_curr_start, end), (preload_peer_start, preload_peer_end)]
    if has_prev and prev_start and prev_end and prev_start < preload_curr_start:
        preload_ranges.append((prev_start, prev_end))
    try:
        engine.preload_daily_range(preload_ranges, skip_complaint_counters=True)
    except Exception:
        pass

    # 拉取一次金山文档 12345 投诉底表（仅 26-27 季生效），覆盖 Sheet 1/6/7/8 主城区/供热公司净投诉量重算
    kdocs_bundle = _load_kdocs_gongre_net_complaints(end)
    complaint_note = str(kdocs_bundle.get("note") or "").strip()
    area_cache: Dict[str, Dict[str, float]] = {}

    keys = [m[1] for m in ALL_EXPORT_METRICS]
    windows = [("curr", start, end), ("sync", peer_start, peer_end)]
    if has_prev and prev_start and prev_end:
        windows.append(("prev", prev_start, prev_end))

    # 批量计算各主体、各窗口指标值
    values: Dict[Tuple[str, str, str], Optional[float]] = {}
    for side, w_start, w_end in windows:
        side_vals, _ = _query_subjects_metrics(
            engine, keys, w_start, w_end,
            include_peer=False, subjects=active_subjects,
            kdocs_bundle=kdocs_bundle, db=db, area_cache=area_cache, policy=policy,
        )
        for (comp_code, k), val in side_vals.items():
            values[(side, comp_code, k)] = val

    # 计算所跨月份的本期计划分解测算值，以及各自然月的月初至截止日当月累计数据
    _, period_plans = compute_period_and_month_plans(
        db, start, end, north_three_scope=north_three_scope
    )
    covered_months = list_covered_months(start, end)
    mtd_bundles = [
        compute_monthly_cumulative_data(
            db, engine, keys, m_info,
            subjects=active_subjects, north_three_scope=north_three_scope,
            kdocs_bundle=kdocs_bundle, area_cache=area_cache, policy=policy,
        )
        for m_info in covered_months
    ]
    end_month_bundle = mtd_bundles[-1]
    end_month_meta = end_month_bundle["meta"]
    is_cross_month = len(covered_months) > 1

    # =========================================================================
    # Sheet 1: 指标对标全景总表
    # =========================================================================
    ws1 = wb.create_sheet(title="指标对标全景总表")

    # 1. 标题与说明
    mtd_time_pct = f"{end_month_meta['time_progress'] * 100:.1f}%" if end_month_meta.get("time_progress") is not None else "—"
    mtd_desc = (
        f"当月累计({end_month_meta['month_label']}): "
        f"{end_month_meta['month_start'].isoformat()} ~ {end_month_meta['month_cutoff'].isoformat()} "
        f"({end_month_meta['mtd_days']}/{end_month_meta['full_days']}天, 时间进度{mtd_time_pct})"
    )
    if is_cross_month:
        mtd_desc += " [跨月按结束日所在月口径，全部分月详情见《当月累计与月计划对标》]"
    date_desc = (
        f"口径: {scope_detail_label} | "
        f"统计周期: {start.isoformat()} ~ {end.isoformat()} (共{comp_dates['days_count']}天) | "
        f"{mtd_desc} | "
        f"去年同期: {peer_start.isoformat()} ~ {peer_end.isoformat()}"
    )
    if has_prev and prev_start and prev_end:
        mode_str = "整月对标" if comp_dates["is_full_month"] else f"等长追溯{comp_dates['days_count']}天"
        date_desc += f" | 环比上期: {prev_start.isoformat()} ~ {prev_end.isoformat()} ({mode_str})"
    if complaint_note:
        date_desc += f" | {complaint_note}"
    ws1.cell(row=1, column=1, value=f"供暖集团周期生产运行多维指标对标全景表 [{date_desc}]")

    # 2. 表头构建（本期实际 + 同比 + 环比[可选] + 期间计划分解测算 + 月度计划/当月累计对标）
    headers1 = [
        "主体编码", "单位名称", "指标分类", "系统字段名", "指标名称", "单位",
        "本期实际值",
        "同期实际值", "同比增减", "同比增幅",
    ]
    if has_prev:
        headers1.extend(["上期实际值", "环比增减", "环比增幅"])
    headers1.extend([
        "期间计划分解测算", "期间计划完成率", "期间计划进度偏差",
        "月度计划值", "当月累计实际值", "月计划完成率", "月计划偏差",
    ])
    percent_cols1 = (10, 13, 15, 19) if has_prev else (10, 12, 16)
    diff_cols1 = (9, 12) if has_prev else (9,)

    ws1.append(headers1)  # 第2行表头

    # 写入指标明细行
    row_idx = 3
    end_month_plans = end_month_bundle["plans"]
    end_month_curr = end_month_bundle["curr"]
    for comp_code, comp_cn in active_subjects:
        is_summary_comp = comp_code in ("Group", "ZhuChengQu")
        subject_metrics = ALL_EXPORT_METRICS if comp_code == "ZhuChengQu" else METRICS_WHITELIST
        for category, key, label, unit, has_plan, decimals in subject_metrics:
            curr_val = values.get(("curr", comp_code, key))
            sync_val = values.get(("sync", comp_code, key))
            prev_val = values.get(("prev", comp_code, key)) if has_prev else None
            mtd_val = end_month_curr.get((comp_code, key))

            # 期间计划测算对比 & 当月累计与月度计划对比
            p_plan_val: Optional[float] = None
            p_plan_rate: Optional[float] = None
            p_plan_diff: Optional[float] = None
            m_plan_val: Optional[float] = None
            m_plan_rate: Optional[float] = None
            m_plan_diff: Optional[float] = None
            if has_plan:
                p_plan_val, p_plan_rate, p_plan_diff = _calc_plan_comparison(
                    curr_val, period_plans.get((comp_code, key)), decimals
                )
                m_plan_val, m_plan_rate, m_plan_diff = _calc_plan_comparison(
                    mtd_val, end_month_plans.get((comp_code, key)), decimals, diff_when_zero_plan=True
                )

            # 同比对比
            yoy_diff, yoy_rate = _calc_diff_and_rate(curr_val, sync_val)
            # 环比对比
            mom_diff, mom_rate = _calc_diff_and_rate(curr_val, prev_val) if has_prev else (None, None)

            row_data: List[Any] = [
                comp_code, comp_cn, category, key, label, unit,
                curr_val,
                sync_val, yoy_diff, yoy_rate,
            ]
            if has_prev:
                row_data.extend([prev_val, mom_diff, mom_rate])
            row_data.extend([
                p_plan_val, p_plan_rate, p_plan_diff,
                m_plan_val, mtd_val, m_plan_rate, m_plan_diff,
            ])

            ws1.append(row_data)
            _style_metric_row(
                ws1, row_idx, len(row_data),
                is_summary=is_summary_comp,
                decimals=decimals,
                percent_cols=percent_cols1,
                center_cols=(1, 3, 4, 6),
                left_cols=(2, 5),
                diff_cols=diff_cols1,
                is_percent_metric=(key in PERCENT_VALUE_KEYS),
                data_font=data_font,
                bold_data_font=bold_data_font,
                data_border=data_border,
                alt_fill=alt_fill,
                summary_fill=summary_fill,
                style_reg=style_reg,
            )
            row_idx += 1

    # 添加气象环境行至 Sheet 1 末尾作为基准环境事实
    weather_info = compute_period_weather(
        db, start, end, peer_start, peer_end,
        prev_start or start, prev_end or end, has_prev
    )
    mtd_weather = end_month_bundle["weather"]
    weather_rows = [
        {
            "key": "aver_temp_main_city", "label": "主城区平均气温",
            "curr": weather_info.get("avgTemp"), "mtd": mtd_weather.get("avgTemp"),
            "sync": weather_info.get("peerAvgTemp"), "yoy_diff": weather_info.get("yoyDiff"),
            "prev": weather_info.get("prevAvgTemp"), "mom_diff": weather_info.get("momDiff"),
        },
        {
            "key": "min_temp_main_city", "label": "主城区最低气温",
            "curr": weather_info.get("minTemp"), "mtd": mtd_weather.get("minTemp"),
            "sync": None, "yoy_diff": None, "prev": None, "mom_diff": None,
        },
        {
            "key": "max_temp_main_city", "label": "主城区最高气温",
            "curr": weather_info.get("maxTemp"), "mtd": mtd_weather.get("maxTemp"),
            "sync": None, "yoy_diff": None, "prev": None, "mom_diff": None,
        },
    ]
    for w_row in weather_rows:
        w_data: List[Any] = [
            "Group", "集团全口径汇总", "气象气温", w_row["key"], w_row["label"], "℃",
            w_row["curr"],
            w_row["sync"], w_row["yoy_diff"], None,
        ]
        if has_prev:
            w_data.extend([w_row["prev"], w_row["mom_diff"], None])
        w_data.extend([
            None, None, None,
            None, w_row["mtd"], None, None,
        ])
        ws1.append(w_data)
        for col_i in range(1, len(w_data) + 1):
            cell = ws1.cell(row=row_idx, column=col_i)
            align = "center" if col_i in (1, 3, 4, 6) else ("left" if col_i in (2, 5) else "right")
            num_fmt = "0.0" if (align == "right" and cell.value is not None and isinstance(cell.value, (int, float))) else "General"
            cell.style = style_reg.get(bold=True, fill_kind="summary", align=align, num_fmt=num_fmt)
        row_idx += 1

    _apply_styles_to_sheet(ws1, "指标对标全景总表", header_row_idx=2)

    # =========================================================================
    # Sheet 2: 设备运行与开停机
    # =========================================================================
    ws2 = wb.create_sheet(title="设备运行与开停机")
    ws2.cell(row=1, column=1, value=f"生产调度主设备工况与开停机时序记录表 [{start.isoformat()} ~ {end.isoformat()} | 口径: {scope_detail_label}]")
    headers2 = ["业务日期", "所属单位/厂区", "设备类型", "锅炉细分", "设备规范名", "原始名称", "运行状态", "状态来源", "操作时刻", "调度操作与动态描述"]
    ws2.append(headers2)

    dispatch_sql = text("""
        SELECT biz_date, boiler_turbine_status, operations_and_tickets
        FROM public.dispatch_daily_reports
        WHERE project_key = 'daily_report_25_26'
          AND biz_date >= :start AND biz_date <= :end
        ORDER BY biz_date ASC
    """)
    dispatch_rows = db.execute(dispatch_sql, {"start": start.isoformat(), "end": end.isoformat()}).mappings().all()

    row_idx2 = 3
    for d_row in dispatch_rows:
        b_date_str = str(d_row["biz_date"])
        facilities = d_row.get("boiler_turbine_status") or []
        events = d_row.get("operations_and_tickets") or []

        # 整理当天的操作事件说明（按设备匹配）
        op_map: Dict[str, List[str]] = {}
        for ev in events:
            if not isinstance(ev, dict):
                continue
            org = ev.get("responsible_org") or ""
            if exclude_north_three and _is_north_three_dispatch_name(org):
                continue
            desc = ev.get("raw_description") or ev.get("source_description") or ""
            tm = ev.get("time") or ev.get("event_clock") or ""
            full_txt = f"{tm} {desc}".strip()
            op_map.setdefault(org, []).append(full_txt)

        if isinstance(facilities, list) and facilities:
            for fac in facilities:
                if not isinstance(fac, dict):
                    continue
                unit = fac.get("unit_or_plant") or ""
                if exclude_north_three and _is_north_three_dispatch_name(unit):
                    continue
                f_type = fac.get("facility_type") or ""
                b_type = fac.get("boiler_type") or "-"
                std_name = fac.get("standard_name") or ""
                raw_name = fac.get("raw_name") or ""
                st = fac.get("status") or fac.get("table_status") or "—"
                src = fac.get("status_source") or "table"

                # 提取关联的设备动态说明
                matched_ops = op_map.get(unit, [])
                op_notes = "；".join(matched_ops) if matched_ops else ""

                r_data = [b_date_str, unit, f_type, b_type, std_name, raw_name, st, src, "-", op_notes]
                ws2.append(r_data)
                fill_kind = "alt" if row_idx2 % 2 == 1 else "none"
                for col_i in range(1, len(r_data) + 1):
                    cell = ws2.cell(row=row_idx2, column=col_i)
                    align = "center" if col_i in (1, 3, 4, 7, 8, 9) else ("left_wrap" if col_i == 10 else "left")
                    cell.style = style_reg.get(bold=False, fill_kind=fill_kind, align=align)
                row_idx2 += 1
        else:
            # 当日无设备明细但有操作记录时的保底
            for ev in events:
                if not isinstance(ev, dict):
                    continue
                org = ev.get("responsible_org") or "调度中心"
                if exclude_north_three and _is_north_three_dispatch_name(org):
                    continue
                r_data = [b_date_str, org, "调度事项", "-", "-", "-", "正常", "log", ev.get("time") or "", ev.get("raw_description") or ""]
                ws2.append(r_data)
                fill_kind = "alt" if row_idx2 % 2 == 1 else "none"
                for col_i in range(1, len(r_data) + 1):
                    cell = ws2.cell(row=row_idx2, column=col_i)
                    align = "center" if col_i in (1, 3, 4, 7, 8, 9) else ("left_wrap" if col_i == 10 else "left")
                    cell.style = style_reg.get(bold=False, fill_kind=fill_kind, align=align)
                row_idx2 += 1

    _apply_styles_to_sheet(ws2, "设备运行与开停机", header_row_idx=2)

    # =========================================================================
    # Sheet 3: 电力现货电价走势（自供暖季 11 月 1 日起至统计结束日，含账单实时电价及北海/香海分时上网电量）
    # =========================================================================
    ws3 = wb.create_sheet(title="电力现货电价走势")
    spot_start = min(get_heating_season_nov1(start), start)
    headers3 = [
        "交易日期", "点位序号", "点位时刻",
        "日前电价(元/MWh)", "实时电价(元/MWh)", "账单实时电价(元/MWh)", "实时与日前价差(元/MWh)",
        "北海上网电量(MWh)", "香海上网电量(MWh)", "两厂合计上网电量(MWh)", "电价口径标注",
    ]
    ws3.cell(row=1, column=1, value="")
    ws3.append(headers3)

    spot_sql = text("""
        SELECT
            trade_date, point_index, time_label,
            day_ahead_price, real_time_price, bill_real_time_price,
            beihai_unit1_sales, beihai_unit2_sales, beihai_unit3_sales,
            xianghai_unit1_sales, xianghai_unit2_sales, xianghai_unit3_sales, xianghai_unit4_sales,
            beihai_unit1_contract_quantity, beihai_unit1_contract_price,
            beihai_unit2_contract_quantity, beihai_unit2_contract_price,
            beihai_unit3_contract_quantity, beihai_unit3_contract_price,
            xianghai_unit1_contract_quantity, xianghai_unit1_contract_price,
            xianghai_unit2_contract_quantity, xianghai_unit2_contract_price,
            xianghai_unit3_contract_quantity, xianghai_unit3_contract_price,
            xianghai_unit4_contract_quantity, xianghai_unit4_contract_price
        FROM public.spot_electricity_15min_data
        WHERE trade_date >= :start AND trade_date <= :end
        ORDER BY trade_date ASC, point_index ASC
    """)
    spot_rows = db.execute(spot_sql, {"start": spot_start.isoformat(), "end": end.isoformat()}).mappings().all()
    capped_dates_set = _load_spot_capped_dates()
    norm_spot_rows = [normalize_spot_row(dict(s_row), capped_dates=capped_dates_set) for s_row in spot_rows]
    applied_spot_capped_dates = sorted({
        r["trade_date_str"] for r in norm_spot_rows if r.get("is_price_capped") and r.get("trade_date_str")
    })
    capped_suffix3 = f" | 二级限价日: {','.join(applied_spot_capped_dates)}" if applied_spot_capped_dates else ""
    ws3.cell(
        row=1,
        column=1,
        value=(
            f"辽宁电力现货 15 分钟日前/实时/账单电价与北海香海分时上网电量明细表 "
            f"[{spot_start.isoformat()} ~ {end.isoformat()}{capped_suffix3}]"
        ),
    )

    row_idx3 = 3
    for ns_row in norm_spot_rows:
        if ns_row.get("is_price_capped"):
            raw_rt_val = ns_row.get("raw_real_time_price")
            capped_label = f"二级限价(原实时电价 {raw_rt_val:.2f})" if raw_rt_val is not None else "二级限价"
        else:
            capped_label = ""
        r_data = [
            ns_row["trade_date_str"],
            ns_row.get("point_index"),
            ns_row.get("time_label") or "",
            ns_row["day_ahead_price"],
            ns_row["real_time_price"],
            ns_row["bill_real_time_price"],
            round(ns_row["price_spread"], 2) if ns_row["price_spread"] is not None else None,
            ns_row["beihai_display_sales"],
            ns_row["xianghai_display_sales"],
            ns_row["total_display_sales"],
            capped_label,
        ]
        ws3.append(r_data)
        fill_kind = "alt" if row_idx3 % 2 == 1 else "none"
        for col_i, val in enumerate(r_data, start=1):
            cell = ws3.cell(row=row_idx3, column=col_i)
            if col_i == len(headers3):
                align = "left"
                num_fmt = "General"
            else:
                align = "center" if col_i <= 3 else "right"
                num_fmt = "#,##0.00" if (col_i > 3 and val is not None) else "General"
            cell.style = style_reg.get(bold=False, fill_kind=fill_kind, align=align, num_fmt=num_fmt)
        row_idx3 += 1

    _apply_styles_to_sheet(ws3, "电力现货电价走势", header_row_idx=2)

    # =========================================================================
    # Sheet 4: 调度日志与抢修记录
    # =========================================================================
    ws4 = wb.create_sheet(title="调度日志与抢修记录")
    ws4.cell(row=1, column=1, value=f"生产调度发令事件与管网抢修/检修记录表 [{start.isoformat()} ~ {end.isoformat()} | 口径: {scope_detail_label}]")
    headers4 = ["业务日期", "发生时刻", "责任单位", "事项类型", "涉及管线/设备", "调度指令与工况描述", "工期或抢修说明"]
    ws4.append(headers4)

    row_idx4 = 3
    for d_row in dispatch_rows:
        b_date_str = str(d_row["biz_date"])
        events = d_row.get("operations_and_tickets") or []
        for ev in events:
            if not isinstance(ev, dict):
                continue
            tm = ev.get("time") or ev.get("event_clock") or "-"
            org = ev.get("responsible_org") or "调度中心"
            if exclude_north_three and _is_north_three_dispatch_name(org):
                continue
            is_ticket = ev.get("is_ticket", False)
            ev_type = "抢修事件" if is_ticket else "调度指令"
            pipe_or_dev = ev.get("pipe_size") or ev.get("location") or "-"
            desc = ev.get("raw_description") or ev.get("source_description") or ""
            time_range = ev.get("time_range") or "-"

            r_data = [b_date_str, tm, org, ev_type, pipe_or_dev, desc, time_range]
            ws4.append(r_data)
            fill_kind = "alt" if row_idx4 % 2 == 1 else "none"
            for col_i in range(1, len(r_data) + 1):
                cell = ws4.cell(row=row_idx4, column=col_i)
                align = "center" if col_i in (1, 2, 4) else ("left_wrap" if col_i == 6 else "left")
                cell.style = style_reg.get(bold=False, fill_kind=fill_kind, align=align)
            row_idx4 += 1

    _apply_styles_to_sheet(ws4, "调度日志与抢修记录", header_row_idx=2)

    # Sheet 5：复用北京时间逐日聚合口径，保留完整日期和缺测空值。
    # 自供暖季 11 月 1 日起至结束日期后 7 天，覆盖全季至今走势与未来 7 日气温对照，不扩大其他业务工作表的统计范围。
    weather_start = min(get_heating_season_nov1(start), start)
    weather_end = end + timedelta(days=7)
    weather_peer_start = get_peer_date(weather_start)
    weather_peer_end = get_peer_date(weather_end)
    weather_total_days = (weather_end - weather_start).days + 1
    ws5 = wb.create_sheet(title="每日气温明细")
    ws5.cell(
        row=1,
        column=1,
        value=(
            f"主城区每日气温明细（北京时间） [{weather_start.isoformat()} ~ {weather_end.isoformat()}]；"
            f"自{weather_start.isoformat()}起至查询结束日({end.isoformat()})及结束日期后7日本期及同期气温；缺测留空"
        ),
    )
    ws5.append(["日期", "最高气温(℃)", "最低气温(℃)", "平均气温(℃)",
                "同期日期", "同期最高气温(℃)", "同期最低气温(℃)", "同期平均气温(℃)"])
    temperature_engine = DailyDashboardEngine(db, north_three_scope=north_three_scope)
    daily_weather = {
        row["date"]: row
        for row in temperature_engine.compute_temperature_data(weather_start, weather_end)
    }
    peer_daily_weather = {
        row["date"]: row
        for row in temperature_engine.compute_temperature_data(weather_peer_start, weather_peer_end)
    }
    for offset in range(weather_total_days):
        day = weather_start + timedelta(days=offset)
        weather = daily_weather.get(day, {})
        # 逐日沿用系统同期映射，闰年 2 月 29 日对齐去年 2 月 28 日。
        peer_day = get_peer_date(day)
        peer_weather = peer_daily_weather.get(peer_day, {})
        ws5.append([day, weather.get("max_temp"), weather.get("min_temp"), weather.get("aver_temp"),
                    peer_day, peer_weather.get("max_temp"), peer_weather.get("min_temp"), peer_weather.get("aver_temp")])
        row_i5 = ws5.max_row
        fill_kind = "alt" if row_i5 % 2 == 1 else "none"
        for cell in ws5[row_i5]:
            num_fmt = "yyyy-mm-dd" if cell.column in (1, 5) else "0.00"
            cell.style = style_reg.get(bold=False, fill_kind=fill_kind, align="center", num_fmt=num_fmt)
    _apply_styles_to_sheet(ws5, "每日气温明细", header_row_idx=2)

    # =========================================================================
    # Sheet 6: 当月累计与月计划对标（按月度切片汇总月初至统计结束日的累计完成）
    # =========================================================================
    ws6 = wb.create_sheet(title="当月累计与月计划对标")
    month_range_desc = "、".join(
        f"{b['meta']['month_label']}({b['meta']['month_start'].isoformat()}~{b['meta']['month_cutoff'].isoformat()})"
        for b in mtd_bundles
    )
    complaint_seg6 = f" | {complaint_note}" if complaint_note else ""
    ws6.cell(
        row=1,
        column=1,
        value=(
            f"供暖集团当月累计完成与月度计划对标分析表 "
            f"[口径: {scope_detail_label} | 统计周期: {start.isoformat()} ~ {end.isoformat()} | 累计口径: {month_range_desc}{complaint_seg6}]"
        )
    )
    headers6 = [
        "统计月份", "累计区间", "累计天数", "全月天数", "时间进度",
        "主体编码", "单位名称", "指标分类", "系统字段名", "指标名称", "单位",
        "当月累计实际值", "月度计划值", "月计划完成率", "月计划偏差", "完成率与时间进度差",
        "当月累计同期值", "累计同比增减", "累计同比增幅",
    ]
    ws6.append(headers6)

    row_idx6 = 3
    for bundle in mtd_bundles:
        m_meta = bundle["meta"]
        m_label = m_meta["month_label"]
        m_range = f"{m_meta['month_start'].isoformat()} ~ {m_meta['month_cutoff'].isoformat()}"
        m_days = m_meta["mtd_days"]
        m_full_days = m_meta["full_days"]
        m_time_progress = m_meta["time_progress"]
        m_curr = bundle["curr"]
        m_peer = bundle["peer"]
        m_plans = bundle["plans"]

        for comp_code, comp_cn in active_subjects:
            is_summary_comp = comp_code in ("Group", "ZhuChengQu")
            subject_metrics = ALL_EXPORT_METRICS if comp_code == "ZhuChengQu" else METRICS_WHITELIST
            for category, key, label, unit, has_plan, decimals in subject_metrics:
                mtd_actual = m_curr.get((comp_code, key))
                mtd_sync = m_peer.get((comp_code, key))

                m_plan_val: Optional[float] = None
                m_plan_rate: Optional[float] = None
                m_plan_diff: Optional[float] = None
                pace_diff: Optional[float] = None
                if has_plan:
                    m_plan_val, m_plan_rate, m_plan_diff = _calc_plan_comparison(
                        mtd_actual, m_plans.get((comp_code, key)), decimals, diff_when_zero_plan=True
                    )
                    if m_plan_rate is not None and m_time_progress is not None:
                        pace_diff = round(m_plan_rate - m_time_progress, 4)

                yoy_diff, yoy_rate = _calc_diff_and_rate(mtd_actual, mtd_sync)

                row_data6: List[Any] = [
                    m_label, m_range, m_days, m_full_days, m_time_progress,
                    comp_code, comp_cn, category, key, label, unit,
                    mtd_actual, m_plan_val, m_plan_rate, m_plan_diff, pace_diff,
                    mtd_sync, yoy_diff, yoy_rate,
                ]
                ws6.append(row_data6)
                _style_metric_row(
                    ws6, row_idx6, len(row_data6),
                    is_summary=is_summary_comp,
                    decimals=decimals,
                    percent_cols=(5, 14, 19),
                    center_cols=(1, 2, 3, 4, 6, 8, 9, 11),
                    left_cols=(7, 10),
                    int_cols=(3, 4),
                    signed_percent_cols=(16,),
                    diff_cols=(18,),
                    is_percent_metric=(key in PERCENT_VALUE_KEYS),
                    data_font=data_font,
                    bold_data_font=bold_data_font,
                    data_border=data_border,
                    alt_fill=alt_fill,
                    summary_fill=summary_fill,
                    style_reg=style_reg,
                )
                row_idx6 += 1

        # 附当月累计主城区气温基准行
        m_weather = bundle["weather"]
        mtd_weather_rows = [
            (m_label, m_range, m_days, m_full_days, m_time_progress,
             "Group", "集团全口径汇总", "气象气温", "aver_temp_main_city", "主城区平均气温", "℃",
             m_weather.get("avgTemp"), None, None, None, None,
             m_weather.get("peerAvgTemp"), m_weather.get("yoyDiff"), None),
            (m_label, m_range, m_days, m_full_days, m_time_progress,
             "Group", "集团全口径汇总", "气象气温", "min_temp_main_city", "主城区最低气温", "℃",
             m_weather.get("minTemp"), None, None, None, None,
             None, None, None),
            (m_label, m_range, m_days, m_full_days, m_time_progress,
             "Group", "集团全口径汇总", "气象气温", "max_temp_main_city", "主城区最高气温", "℃",
             m_weather.get("maxTemp"), None, None, None, None,
             None, None, None),
        ]
        for mw_row in mtd_weather_rows:
            ws6.append(list(mw_row))
            _style_metric_row(
                ws6, row_idx6, len(mw_row),
                is_summary=True,
                decimals=1,
                percent_cols=(5, 14, 19),
                center_cols=(1, 2, 3, 4, 6, 8, 9, 11),
                left_cols=(7, 10),
                int_cols=(3, 4),
                signed_percent_cols=(16,),
                data_font=data_font,
                bold_data_font=bold_data_font,
                data_border=data_border,
                alt_fill=alt_fill,
                summary_fill=summary_fill,
                style_reg=style_reg,
            )
            row_idx6 += 1

    _apply_styles_to_sheet(ws6, "当月累计与月计划对标", header_row_idx=2)

    # =========================================================================
    # Sheet 7: 历周精选指标趋势（自 11 月 1 日起按周切片至本期，含对应同期周数据）
    # =========================================================================
    ws7 = wb.create_sheet(title="历周精选指标趋势")
    weekly_periods = build_weekly_periods(start, end)
    weekly_nov1 = get_heating_season_nov1(start)
    complaint_seg7 = f"；{complaint_note}" if complaint_note else ""
    ws7.cell(
        row=1,
        column=1,
        value=(
            f"供暖集团历周精选指标趋势对标表 [自{weekly_nov1.isoformat()}起按7天切分历周并附本期({start.isoformat()}~{end.isoformat()}) | "
            f"口径: {scope_detail_label}；工商业售热量=高温水+售汽×{STEAM_HEAT_FACTOR}；热网补水含主城区一次网电厂补水{complaint_seg7}]"
        ),
    )
    headers7 = [
        "周次", "周期区间", "本期天数", "同期区间", "同期天数",
        "主体编码", "单位名称", "指标分类", "系统字段名", "指标名称", "单位",
        "本期周值", "同期周值", "同比增减", "同比增幅",
    ]
    ws7.append(headers7)

    # 直接复用 Sheet 5 已查询的 [weather_start, weather_end] 逐日气温与同期气温字典
    weekly_curr_weather = daily_weather
    weekly_peer_weather = peer_daily_weather

    weekly_biz_keys = [m[1] for m in WEEKLY_BUSINESS_METRICS] + [m[1] for m in ZHUCHENGQU_WEEKLY_METRICS]
    row_idx7 = 3
    for w_period in weekly_periods:
        w_label = w_period["label"]
        w_start_d: date = w_period["start"]
        w_end_d: date = w_period["end"]
        w_days: int = w_period["days"]
        wp_start: Optional[date] = w_period["peer_start"]
        wp_end: Optional[date] = w_period["peer_end"]
        wp_days: int = w_period["peer_days"]

        w_range_str = f"{w_start_d.isoformat()} ~ {w_end_d.isoformat()}"
        wp_range_str = f"{wp_start.isoformat()} ~ {wp_end.isoformat()}" if (wp_start and wp_end) else "—"

        # 业务指标：本期区间直接复用已计算的 values，避免重复查询
        if w_period["is_current"]:
            w_curr_vals = {(c, k): values.get(("curr", c, k)) for c, _ in active_subjects for k in weekly_biz_keys}
            # 若本期同期区间与全局 peer_start..peer_end 一致则直接复用，否则按精确同期重算
            if wp_start == peer_start and wp_end == peer_end:
                w_sync_vals = {(c, k): values.get(("sync", c, k)) for c, _ in active_subjects for k in weekly_biz_keys}
            elif wp_start is not None and wp_end is not None:
                w_sync_vals, _ = _query_subjects_metrics(
                    engine, weekly_biz_keys, wp_start, wp_end,
                    include_peer=False, subjects=active_subjects,
                    kdocs_bundle=kdocs_bundle, db=db, area_cache=area_cache, policy=policy,
                )
            else:
                w_sync_vals = {}
        else:
            w_curr_vals, _ = _query_subjects_metrics(
                engine, weekly_biz_keys, w_start_d, w_end_d,
                include_peer=False, subjects=active_subjects,
                kdocs_bundle=kdocs_bundle, db=db, area_cache=area_cache, policy=policy,
            )
            if wp_start is not None and wp_end is not None:
                w_sync_vals, _ = _query_subjects_metrics(
                    engine, weekly_biz_keys, wp_start, wp_end,
                    include_peer=False, subjects=active_subjects,
                    kdocs_bundle=kdocs_bundle, db=db, area_cache=area_cache, policy=policy,
                )
            else:
                w_sync_vals = {}

        # 1) 写入该周主城区气温与 HDD20（仅挂于 Group 集团全口径汇总行下）
        w_weather_curr = _summarize_weather_and_hdd20(weekly_curr_weather, w_start_d, w_end_d)
        w_weather_peer = _summarize_weather_and_hdd20(weekly_peer_weather, wp_start, wp_end)
        weather_metric_values = {
            "aver_temp_main_city": (w_weather_curr["avg_temp"], w_weather_peer["avg_temp"]),
            "hdd20_sum": (w_weather_curr["hdd20_sum"], w_weather_peer["hdd20_sum"]),
            "hdd20_avg": (w_weather_curr["hdd20_avg"], w_weather_peer["hdd20_avg"]),
        }
        for w_cat, w_key, w_m_label, w_unit, w_dec in WEEKLY_WEATHER_METRICS:
            wc_val, wp_val = weather_metric_values[w_key]
            w_diff, w_rate = _calc_diff_and_rate(wc_val, wp_val)
            # 摄氏度平均气温可能过零且存在正负号，按规范仅保留温差不计算无意义的同比增幅%
            if w_key == "aver_temp_main_city":
                w_rate = None
            row_data7: List[Any] = [
                w_label, w_range_str, w_days, wp_range_str, wp_days,
                "Group", "集团全口径汇总", w_cat, w_key, w_m_label, w_unit,
                wc_val, wp_val, w_diff, w_rate,
            ]
            ws7.append(row_data7)
            _style_metric_row(
                ws7, row_idx7, len(row_data7),
                is_summary=True,
                decimals=w_dec,
                percent_cols=(15,),
                center_cols=(1, 2, 3, 4, 5, 6, 8, 9, 11),
                left_cols=(7, 10),
                int_cols=(3, 5),
                diff_cols=(14,),
                data_font=data_font,
                bold_data_font=bold_data_font,
                data_border=data_border,
                alt_fill=alt_fill,
                summary_fill=summary_fill,
                style_reg=style_reg,
            )
            row_idx7 += 1

        # 2) 写入该周全部有效主体的精选生产与单耗指标
        for comp_code, comp_cn in active_subjects:
            is_summary_comp = comp_code in ("Group", "ZhuChengQu")
            weekly_subject_metrics = (
                WEEKLY_BUSINESS_METRICS + ZHUCHENGQU_WEEKLY_METRICS
                if comp_code == "ZhuChengQu"
                else WEEKLY_BUSINESS_METRICS
            )
            for b_cat, b_key, b_label, b_unit, b_dec in weekly_subject_metrics:
                bc_val = w_curr_vals.get((comp_code, b_key))
                bp_val = w_sync_vals.get((comp_code, b_key)) if (wp_start is not None and wp_end is not None) else None
                b_diff, b_rate = _calc_diff_and_rate(bc_val, bp_val)

                row_data7 = [
                    w_label, w_range_str, w_days, wp_range_str, wp_days,
                    comp_code, comp_cn, b_cat, b_key, b_label, b_unit,
                    bc_val, bp_val, b_diff, b_rate,
                ]
                ws7.append(row_data7)
                _style_metric_row(
                    ws7, row_idx7, len(row_data7),
                    is_summary=is_summary_comp,
                    decimals=b_dec,
                    percent_cols=(15,),
                    center_cols=(1, 2, 3, 4, 5, 6, 8, 9, 11),
                    left_cols=(7, 10),
                    int_cols=(3, 5),
                    diff_cols=(14,),
                    is_percent_metric=(b_key in PERCENT_VALUE_KEYS),
                    data_font=data_font,
                    bold_data_font=bold_data_font,
                    data_border=data_border,
                    alt_fill=alt_fill,
                    summary_fill=summary_fill,
                    style_reg=style_reg,
                )
                row_idx7 += 1

    _apply_styles_to_sheet(ws7, "历周精选指标趋势", header_row_idx=2)

    # =========================================================================
    # Sheet 8: 每日分主体指标宽表（本期、同期、上期逐日 × 全 10 家主体）
    # =========================================================================
    wide_weather_map = dict(daily_weather)
    wide_weather_map.update(peer_daily_weather)
    if has_prev and prev_start and prev_end and prev_start < weather_start:
        for row in temperature_engine.compute_temperature_data(prev_start, min(prev_end, weather_start - timedelta(days=1))):
            wide_weather_map[row["date"]] = row

    _write_daily_wide_sheet(
        wb,
        engine=engine,
        keys=keys,
        start=start,
        end=end,
        peer_start=peer_start,
        peer_end=peer_end,
        prev_start=prev_start,
        prev_end=prev_end,
        has_prev=has_prev,
        daily_weather_map=wide_weather_map,
        subjects=active_subjects,
        scope_desc=scope_detail_label,
        kdocs_bundle=kdocs_bundle,
        db=db,
        area_cache=area_cache,
        policy=policy,
        complaint_note=complaint_note,
        data_font=data_font,
        bold_data_font=bold_data_font,
        data_border=data_border,
        alt_fill=alt_fill,
        summary_fill=summary_fill,
        style_reg=style_reg,
    )

    # =========================================================================
    # Sheet 9: 电力现货电厂分析（结算汇总与波形相关性 + 单价区间分布 + 逐日趋势）
    # =========================================================================
    _write_spot_plant_analysis_sheet(
        wb,
        norm_spot_rows=norm_spot_rows,
        start=start,
        end=end,
        spot_start=spot_start,
        data_font=data_font,
        bold_data_font=bold_data_font,
        data_border=data_border,
        alt_fill=alt_fill,
        summary_fill=summary_fill,
        style_reg=style_reg,
    )

    # 保存至内存流
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output


def save_period_report_xlsx(
    db: Session,
    start: date,
    end: date,
    include_prev: bool = True,
    filename: Optional[str] = None,
    north_three_scope: Optional[str] = None,
    split_beihai: bool = False,
) -> Dict[str, Any]:
    """
    生成并在服务器物理持久化保存 XLSX 报表至【材料仓库】空间。
    路径: backend_data/projects/daily_report_25_26/period_report/材料仓库/
    """
    store_dir = (DATA_DIRECTORY / "projects" / "daily_report_25_26" / "period_report" / "材料仓库").resolve()
    store_dir.mkdir(parents=True, exist_ok=True)

    if not filename:
        tag = "_生产数据明细(含上期).xlsx" if include_prev else "_生产数据明细.xlsx"
        filename = f"{start.isoformat()}_{end.isoformat()}{tag}"
    else:
        filename = sanitize_filename(filename)
        if not filename.lower().endswith(".xlsx"):
            filename = os.path.splitext(filename)[0] + ".xlsx"

    target_path = store_dir / filename
    stream = generate_period_report_xlsx(
        db, start, end, include_prev, north_three_scope=north_three_scope, split_beihai=split_beihai
    )
    target_path.write_bytes(stream.getvalue())

    stat = target_path.stat()
    return {
        "ok": True,
        "name": filename,
        "rel_path": filename,
        "size": stat.st_size,
        "size_formatted": format_file_size(stat.st_size),
        "created_at": format_beijing_time(stat.st_ctime),
        "updated_at": format_beijing_time(stat.st_mtime),
        "is_template": False,
        "kind": "excel",
        "message": f"生产数据明细已成功保存至材料仓库: {filename}"
    }
