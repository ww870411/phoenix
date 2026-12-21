# -*- coding: utf-8 -*-
"""
monthly_data_show 工作台接口。
"""

from __future__ import annotations

import csv
import io
import json
import tempfile
import calendar
import math
import re
import threading
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from datetime import date
from datetime import datetime
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import bindparam, text
from starlette.background import BackgroundTask

from backend.db.database_daily_report_25_26 import SessionLocal
from backend.services.auth_manager import AuthSession, get_current_session_optional
from backend.projects.monthly_data_show.services.extractor import (
    ALLOWED_FIELDS,
    BLOCKED_COMPANIES,
    DEFAULT_SOURCE_COLUMNS,
    EXTRA_EXPORT_FIELDS,
    extract_rows,
    filter_fields,
    get_default_constant_rules,
    get_extraction_rule_options,
    get_company_options,
    normalize_constant_rules,
    parse_report_period_from_filename,
)
from backend.projects.monthly_data_show.services.indicator_config import (
    build_indicator_config_payload,
    evaluate_formula,
    load_indicator_runtime_config,
    order_items_by_config,
)
from backend.services import ai_chat_service, ai_runtime, data_analysis_ai_report
from backend.projects.monthly_data_show.services import competition_export_service, competition_service

PROJECT_KEY = "monthly_data_show"


def _ensure_can_extract_xlsx(session: Optional[AuthSession]) -> None:
    """校验当前已登录会话是否具备导出数据表权限。"""
    if isinstance(session, AuthSession) and not session.get_project_action_flags(PROJECT_KEY).can_extract_xlsx:
        raise HTTPException(status_code=403, detail="当前账号无导出数据表权限")
CHAT_SESSION_TTL_SECONDS = 30 * 60
CHAT_SESSION_MAX_TURNS = 20
CHAT_WEB_SEARCH_LIMIT = 5
_CHAT_SESSION_LOCK = threading.Lock()
_CHAT_SESSION_STORE: Dict[str, Dict[str, Any]] = {}
ALLOWED_EXCEL_SUFFIXES = {".xlsx", ".xlsm", ".xltx", ".xltm"}

router = APIRouter(tags=["monthly_data_show"])
public_router = APIRouter(tags=["monthly_data_show"])


class InspectResponse(BaseModel):
    ok: bool
    project_key: str
    companies: List[str]
    blocked_companies: List[str]
    fields: List[str]
    default_selected_fields: List[str]
    source_columns: List[str]
    default_selected_source_columns: List[str]
    inferred_report_year: int
    inferred_report_month: int
    inferred_report_month_date: str
    constants_enabled_default: bool
    constant_rules: List[dict]
    extraction_rules: List[dict]

class ImportCsvResponse(BaseModel):
    ok: bool
    project_key: str
    imported_rows: int
    null_value_rows: int
    inserted_rows: int = 0
    updated_rows: int = 0


NULL_VALUE_TOKENS = {"", "none", "null", "nan", "-", "--", "无", "空", "#div/0!"}
AVERAGE_TEMPERATURE_ITEM = "平均气温"
AVERAGE_TEMPERATURE_UNIT = "℃"
AVERAGE_TEMPERATURE_COMPANY = "common"
TEMPERATURE_ITEM_KEYWORD = "气温"
HEATING_SEASON_START = (11, 1)
HEATING_SEASON_END = (4, 5)
INDICATOR_RUNTIME_CFG = load_indicator_runtime_config()
CALCULATED_ITEM_SET = set(INDICATOR_RUNTIME_CFG.get("calculated_item_set") or set())
CALCULATED_ITEM_UNITS = dict(INDICATOR_RUNTIME_CFG.get("calculated_item_units") or {})
CALCULATED_DEPENDENCY_MAP = {
    str(k): set(v or set()) for k, v in (INDICATOR_RUNTIME_CFG.get("calculated_dependency_map") or {}).items()
}
CALCULATED_ITEM_FORMULAS = dict(INDICATOR_RUNTIME_CFG.get("calculated_item_formulas") or {})
CALCULATED_ITEM_COMPANY_FORMULAS = {
    str(k): dict(v or {}) for k, v in (INDICATOR_RUNTIME_CFG.get("calculated_item_company_formulas") or {}).items()
}
CALCULATED_ITEM_COMPANY_MAP = {
    str(k): set(v or set()) for k, v in (INDICATOR_RUNTIME_CFG.get("calculated_item_company_map") or {}).items()
}
LATEST_VALUE_ITEMS = {
    "期末供暖收费面积",
    "期末库存煤量",
    "库存煤量",
    "发电设备容量",
    "锅炉设备容量",
    "供热设备容量",
}
NORTH_THREE_COMPANIES: Tuple[str, ...] = ("金州", "北方", "金普")
NORTH_THREE_SET = frozenset(NORTH_THREE_COMPANIES)
FULL_SCOPE_COMPANY = "全口径"
MAIN_CITY_COMPANY = "主城区"
RETAINED_AREA_COMPANIES: Tuple[str, ...] = ("主城区", "庄河", "研究院")
RETAINED_DETAIL_COMPANIES: Tuple[str, ...] = ("北海", "北海水炉", "香海", "供热公司", "主城区电锅炉", "庄河", "研究院")
RETAINED_ALL_COMPANIES: Tuple[str, ...] = (
    "主城区",
    "北海",
    "北海水炉",
    "香海",
    "供热公司",
    "主城区电锅炉",
    "庄河",
    "研究院",
)
# 耗天然气量仅在历史全口径行中存在，保留原值不做实时重聚。
FULL_SCOPE_PRESERVE_RAW_ITEMS = frozenset({"耗天然气量"})
# 全口径下的关联交易量指标（含/不含三家模式均从股份本部映射同名指标与计量单位）。
FULL_SCOPE_RELATED_PARTY_SOURCE_COMPANY = "股份本部"
FULL_SCOPE_RELATED_PARTY_ITEMS = frozenset({"关联交易量(蒸汽)", "关联交易量(高温水)"})
# 单厂内部或专属指标，不合成全口径记录。
NON_FULL_SCOPE_ITEMS = frozenset(
    {
        "自股份公司购入量(蒸汽)",
        "自股份公司购入量(高温水)",
        "香海热电厂生产",
        "各热力站耗热量",
        "总耗热量",
        "供暖耗汽量",
        "供暖汽耗率",
        "低真空供暖耗热量",
        "高温水供暖耗热量",
        "水源热泵供暖耗热量",
        "首站供热量",
        "耗厂用电量",
        "高温水面积",
    }
)
FULL_SCOPE_SOURCE_ITEM_ALIAS = {
    "主城区一次网电厂补水量": "一次网电厂补水量",
}
STOCK_LATEST_ITEMS = frozenset(LATEST_VALUE_ITEMS | {"移动蓄能面积"})
COAL_LHV_ITEM = "入厂煤低位发热量"
COAL_QTY_ITEM = "入厂煤量"
FULL_SCOPE_COGEN_PLANTS_ALL: Tuple[str, ...] = ("北海", "香海", "金州", "北方")
FULL_SCOPE_COGEN_PLANTS_RETAINED: Tuple[str, ...] = ("北海", "香海")
FULL_SCOPE_HEAT_ONLY_PLANTS_ALL: Tuple[str, ...] = ("北海水炉", "金普", "庄河", "研究院", "主城区电锅炉")
FULL_SCOPE_HEAT_ONLY_PLANTS_RETAINED: Tuple[str, ...] = ("北海水炉", "庄河", "研究院", "主城区电锅炉")
FULL_SCOPE_HEAT_COAL_DEDUCT_COMPANIES: Tuple[str, ...] = ("研究院", "主城区电锅炉")
FULL_SCOPE_HEATING_POWER_DEDUCT_COMPANIES: Tuple[str, ...] = ("研究院", "主城区电锅炉")
MAIN_CITY_HEATING_POWER_DEDUCT_COMPANIES: Tuple[str, ...] = ("主城区电锅炉",)
FULL_SCOPE_SPECIAL_CALC_ITEMS = frozenset({"供热标准煤耗率", "发电水耗率", "供热水耗率", "供热厂用电率"})


def _refresh_indicator_runtime() -> None:
    global INDICATOR_RUNTIME_CFG
    global CALCULATED_ITEM_SET
    global CALCULATED_ITEM_UNITS
    global CALCULATED_DEPENDENCY_MAP
    global CALCULATED_ITEM_FORMULAS
    global CALCULATED_ITEM_COMPANY_FORMULAS
    global CALCULATED_ITEM_COMPANY_MAP
    INDICATOR_RUNTIME_CFG = load_indicator_runtime_config()
    CALCULATED_ITEM_SET = set(INDICATOR_RUNTIME_CFG.get("calculated_item_set") or set())
    CALCULATED_ITEM_UNITS = dict(INDICATOR_RUNTIME_CFG.get("calculated_item_units") or {})
    CALCULATED_DEPENDENCY_MAP = {
        str(k): set(v or set()) for k, v in (INDICATOR_RUNTIME_CFG.get("calculated_dependency_map") or {}).items()
    }
    CALCULATED_ITEM_FORMULAS = dict(INDICATOR_RUNTIME_CFG.get("calculated_item_formulas") or {})
    CALCULATED_ITEM_COMPANY_FORMULAS = {
        str(k): dict(v or {}) for k, v in (INDICATOR_RUNTIME_CFG.get("calculated_item_company_formulas") or {}).items()
    }
    CALCULATED_ITEM_COMPANY_MAP = {
        str(k): set(v or set()) for k, v in (INDICATOR_RUNTIME_CFG.get("calculated_item_company_map") or {}).items()
    }


def _build_value_aggregate_sql(*, apply_latest_for_state_items: bool) -> str:
    sum_expr = "CASE WHEN COUNT(value) = 0 THEN NULL ELSE SUM(value) END"
    if not apply_latest_for_state_items:
        return sum_expr
    if not LATEST_VALUE_ITEMS:
        return sum_expr
    items_literal = ", ".join("'" + x.replace("'", "''") + "'" for x in sorted(LATEST_VALUE_ITEMS))
    latest_expr = (
        "(ARRAY_AGG(value ORDER BY date DESC NULLS LAST, "
        "operation_time DESC NULLS LAST))[1]"
    )
    return f"CASE WHEN item IN ({items_literal}) THEN {latest_expr} ELSE {sum_expr} END"
METRIC_ALIAS_MAP = {
    "耗标煤总量": ["标煤耗量", "煤折标煤量"],
    "供热耗标煤量": ["供热标准煤耗量"],
    "发电耗标煤量": ["发电标准煤耗量"],
    "生产耗原煤量": ["原煤耗量"],
    "耗水量": ["电厂耗水量"],
}


class QueryRequest(BaseModel):
    report_month_from: Optional[str] = None
    report_month_to: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    companies: List[str] = []
    items: List[str] = []
    periods: List[str] = []
    types: List[str] = []
    order_mode: str = "company_first"
    order_fields: List[str] = []
    aggregate_companies: bool = False
    aggregate_months: bool = False
    use_april_5_for_current: bool = False
    penetrate_history: bool = False
    exclude_zero_values: bool = False
    exclude_zero_mode: str = "row"
    north_three_scope: str = "include"
    # 供暖电耗率是否剔除电锅炉/研究院（分子热网耗电量、分母期末供暖收费面积同时剔除：全口径剔除主城区电锅炉与研究院，主城区剔除主城区电锅炉）；默认 False 兼容既有接口调用方。
    exclude_eb_yjy_for_heating_power_rate: bool = False
    limit: int = 200
    offset: int = 0


class QuerySummary(BaseModel):
    total_rows: int
    value_non_null_rows: int
    value_null_rows: int
    value_sum: float


class QueryResponse(BaseModel):
    ok: bool
    project_key: str
    total: int
    limit: int
    offset: int
    rows: List[dict]
    summary: QuerySummary


class QueryOptionsResponse(BaseModel):
    ok: bool
    project_key: str
    companies: List[str]
    items: List[str]
    periods: List[str]
    types: List[str]
    indicator_config: dict = {}
    ai_chat_flags: dict = {}


class QueryComparisonRow(BaseModel):
    company: str
    item: str
    period: str
    type: str
    unit: str
    current_value: Optional[float] = None
    yoy_value: Optional[float] = None
    yoy_rate: Optional[float] = None
    mom_value: Optional[float] = None
    mom_rate: Optional[float] = None
    plan_value: Optional[float] = None
    plan_rate: Optional[float] = None
    annual_completion_value: Optional[float] = None
    annual_plan_value: Optional[float] = None
    annual_plan_rate: Optional[float] = None


class TemperatureDailyComparisonRow(BaseModel):
    current_date: str
    current_temp: Optional[float] = None
    yoy_date: str
    yoy_temp: Optional[float] = None
    yoy_diff: Optional[float] = None
    yoy_rate: Optional[float] = None


class TemperatureComparisonSummary(BaseModel):
    current_avg_temp: Optional[float] = None
    yoy_avg_temp: Optional[float] = None
    yoy_avg_diff: Optional[float] = None
    yoy_avg_rate: Optional[float] = None


class TemperatureComparisonPayload(BaseModel):
    rows: List[TemperatureDailyComparisonRow] = []
    summary: Optional[TemperatureComparisonSummary] = None


class QueryComparisonResponse(BaseModel):
    ok: bool
    project_key: str
    current_window_label: str
    yoy_window_label: str
    mom_window_label: str
    plan_window_label: str
    current_value_date_note: str = ""
    yoy_value_date_note: str = ""
    mom_value_date_note: str = ""
    annual_plan_enabled: bool = False
    annual_plan_window_label: str = ""
    rows: List[QueryComparisonRow]
    temperature_comparison: Optional[TemperatureComparisonPayload] = None


class MonthlyAiReportStartPayload(BaseModel):
    rows: List[dict] = []
    comparison_rows: List[dict] = []
    current_window_label: str = ""
    yoy_window_label: str = ""
    mom_window_label: str = ""
    plan_window_label: str = ""
    ai_mode_id: str = "monthly_analysis_v1"
    ai_user_prompt: str = ""
    north_three_scope: str = "include"
    exclude_eb_yjy_for_heating_power_rate: bool = False


class MonthlyAiReportStartResponse(BaseModel):
    ok: bool
    project_key: str
    ai_report_job_id: str
    ai_mode_id: str


class MonthlyAiChatToolCall(BaseModel):
    tool: str
    summary: str
    total_rows: int = 0
    details: Dict[str, Any] = {}


class MonthlyAiChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None
    history: List[dict] = []
    context: Optional[QueryRequest] = None
    enable_web_search: bool = True
    limit: int = 200
    top_n: int = 12


class MonthlyAiChatResponse(BaseModel):
    ok: bool
    project_key: str
    session_id: str
    answer: str
    tool_calls: List[MonthlyAiChatToolCall] = []
    preview_rows: List[dict] = []
    web_sources: List[dict] = []
    applied_query: Dict[str, Any] = {}


def _ensure_allowed_excel_file(filename: str) -> None:
    suffix = Path(str(filename or "")).suffix.lower()
    if suffix not in ALLOWED_EXCEL_SUFFIXES:
        allowed = ", ".join(sorted(ALLOWED_EXCEL_SUFFIXES))
        raise HTTPException(status_code=422, detail=f"仅支持以下文件格式：{allowed}")


def _cleanup_file(path: str) -> None:
    try:
        Path(path).unlink(missing_ok=True)
    except Exception:
        pass

def _parse_iso_date(value: str, field_name: str) -> date:
    text_value = str(value or "").strip()
    if not text_value:
        raise HTTPException(status_code=422, detail=f"CSV 字段 {field_name} 不能为空")
    try:
        return date.fromisoformat(text_value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"CSV 字段 {field_name} 格式错误，需为 YYYY-MM-DD") from exc


def _parse_optional_date(value: Optional[str], field_name: str) -> Optional[date]:
    if value is None:
        return None
    text_value = str(value).strip()
    if not text_value:
        return None
    try:
        return date.fromisoformat(text_value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"{field_name} 格式错误，需为 YYYY-MM-DD") from exc


def _normalize_text_list(values: List[str]) -> List[str]:
    seen = set()
    normalized: List[str] = []
    for value in values or []:
        item = str(value or "").strip()
        if not item or item in seen:
            continue
        seen.add(item)
        normalized.append(item)
    return normalized


def _to_float(value: object) -> float:
    if value is None:
        return 0.0
    try:
        return float(value)
    except Exception:
        return 0.0


def _to_optional_float(value: object) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


def _is_effective_zero_value(value: object, *, tolerance: float = 1e-12) -> bool:
    numeric_value = _to_optional_float(value)
    if numeric_value is None:
        return False
    return abs(numeric_value) <= tolerance


def _resolve_zero_filter_mode(request: QueryRequest) -> str:
    if not bool(request.exclude_zero_values):
        return "off"
    normalized = str(request.exclude_zero_mode or "row").strip().lower()
    if normalized in {"row", "all_months_group"}:
        return normalized
    return "row"


def _zero_filter_group_key(row: dict) -> Tuple[str, str, str, str, str]:
    return (
        _safe_str(row.get("company")),
        _safe_str(row.get("item")),
        _safe_str(row.get("period")),
        _safe_str(row.get("type")),
        _safe_str(row.get("unit")),
    )


def _filter_rows_by_zero_mode(rows: List[dict], mode: str) -> List[dict]:
    if mode == "off":
        return rows
    if mode == "row":
        return [row for row in rows if not _is_effective_zero_value(row.get("value"))]
    if mode == "all_months_group":
        non_zero_group_keys = {
            _zero_filter_group_key(row)
            for row in rows
            if not _is_effective_zero_value(row.get("value"))
        }
        if not non_zero_group_keys:
            return []
        return [row for row in rows if _zero_filter_group_key(row) in non_zero_group_keys]
    return rows


def _safe_div(numerator: float, denominator: float) -> float:
    if denominator == 0:
        return 0.0
    return numerator / denominator


def _normalize_calc_value(value: float) -> float:
    if not math.isfinite(value):
        return 0.0
    return float(round(value, 8))


def _collect_required_base_items(
    calc_items: List[str],
    *,
    dependency_map: Optional[Dict[str, Set[str]]] = None,
    formula_item_set: Optional[Set[str]] = None,
) -> List[str]:
    dependency_map = dependency_map or CALCULATED_DEPENDENCY_MAP
    formula_item_set = formula_item_set or CALCULATED_ITEM_SET
    required: Set[str] = set()
    visited: Set[str] = set()

    def walk(item_name: str):
        if item_name in visited:
            return
        visited.add(item_name)
        for dep in dependency_map.get(item_name, set()):
            if dep == "天数":
                continue
            if dep in formula_item_set:
                walk(dep)
            else:
                required.add(dep)
                for alias in METRIC_ALIAS_MAP.get(dep, []):
                    required.add(alias)

    for item in calc_items:
        walk(item)
    return sorted(required)


def _resolve_day_count(request: QueryRequest) -> int:
    start_date, end_date = _pick_temperature_date_range(request)
    if start_date is None or end_date is None:
        return 30
    if start_date > end_date:
        return 0
    return (end_date - start_date).days + 1


def _resolve_group_day_count(
    request: QueryRequest,
    row_date: Optional[str],
    row_report_month: Optional[str],
    aggregate_months: bool,
) -> int:
    if aggregate_months:
        return _resolve_day_count(request)
    for raw in (row_report_month, row_date):
        if not raw:
            continue
        try:
            dt = date.fromisoformat(raw)
            return calendar.monthrange(dt.year, dt.month)[1]
        except Exception:
            continue
    return _resolve_day_count(request)


def _resolve_north_three_scope(request: QueryRequest) -> str:
    return "exclude" if _safe_str(getattr(request, "north_three_scope", "include")).lower() == "exclude" else "include"


def _resolve_exclude_eb_yjy_for_heating_power_rate(request: QueryRequest) -> bool:
    return bool(getattr(request, "exclude_eb_yjy_for_heating_power_rate", False))


def _resolve_effective_companies(request: QueryRequest) -> List[str]:
    companies = _normalize_text_list(request.companies)
    if _resolve_north_three_scope(request) == "exclude":
        return [c for c in companies if c not in NORTH_THREE_SET]
    return companies


def _expand_fetch_companies_and_items(
    *,
    companies_selected: List[str],
    selected_calc_items: List[str],
    query_base_items: List[str],
    north_three_scope: str,
    exclude_eb_yjy_for_heating_power_rate: bool = False,
) -> Tuple[List[str], List[str], bool]:
    """扩展 SQL 查询所需公司与基础指标，以支撑全口径实时重聚与跨公司率值公式。"""
    need_reaggregate_full = (
        north_three_scope == "exclude" and FULL_SCOPE_COMPANY in companies_selected
    )
    fetch_companies: Set[str] = set(companies_selected)
    fetch_items: Set[str] = set(query_base_items)

    if need_reaggregate_full:
        fetch_companies.update(RETAINED_ALL_COMPANIES)
        if not (fetch_items & FULL_SCOPE_PRESERVE_RAW_ITEMS):
            fetch_companies.discard(FULL_SCOPE_COMPANY)
        if any(alias_target in fetch_items for alias_target in FULL_SCOPE_SOURCE_ITEM_ALIAS):
            for alias_target, source_item in FULL_SCOPE_SOURCE_ITEM_ALIAS.items():
                if alias_target in fetch_items:
                    fetch_items.add(source_item)
        if COAL_LHV_ITEM in fetch_items:
            fetch_items.add(COAL_QTY_ITEM)

    if FULL_SCOPE_COMPANY in companies_selected and (fetch_items & FULL_SCOPE_RELATED_PARTY_ITEMS):
        fetch_companies.add(FULL_SCOPE_RELATED_PARTY_SOURCE_COMPANY)

    if FULL_SCOPE_COMPANY in companies_selected and any(
        item in FULL_SCOPE_SPECIAL_CALC_ITEMS for item in selected_calc_items
    ):
        if "供热标准煤耗率" in selected_calc_items:
            fetch_companies.update(FULL_SCOPE_HEAT_COAL_DEDUCT_COMPANIES)
            fetch_items.update({"供热量", "外购热量", "供热耗标煤量"})
        if "供热厂用电率" in selected_calc_items:
            cogen_plants = (
                FULL_SCOPE_COGEN_PLANTS_RETAINED
                if north_three_scope == "exclude"
                else FULL_SCOPE_COGEN_PLANTS_ALL
            )
            fetch_companies.update(cogen_plants)
            fetch_items.update({"供热厂用电量", "供热量"})
        if "发电水耗率" in selected_calc_items or "供热水耗率" in selected_calc_items:
            cogen_plants = (
                FULL_SCOPE_COGEN_PLANTS_RETAINED
                if north_three_scope == "exclude"
                else FULL_SCOPE_COGEN_PLANTS_ALL
            )
            fetch_companies.update(cogen_plants)
            if "供热水耗率" in selected_calc_items:
                heat_only_plants = (
                    FULL_SCOPE_HEAT_ONLY_PLANTS_RETAINED
                    if north_three_scope == "exclude"
                    else FULL_SCOPE_HEAT_ONLY_PLANTS_ALL
                )
                fetch_companies.update(heat_only_plants)
            fetch_items.update({"耗水量", "电厂耗水量", "供汽量", "热网耗水量", "供热耗标煤量", "耗标煤总量", "发电量", "供热量"})

    if exclude_eb_yjy_for_heating_power_rate and "供暖电耗率" in selected_calc_items:
        need_power_area = False
        if FULL_SCOPE_COMPANY in companies_selected:
            fetch_companies.update(FULL_SCOPE_HEATING_POWER_DEDUCT_COMPANIES)
            need_power_area = True
        if MAIN_CITY_COMPANY in companies_selected:
            fetch_companies.update(MAIN_CITY_HEATING_POWER_DEDUCT_COMPANIES)
            need_power_area = True
        if need_power_area:
            fetch_items.update({"热网耗电量", "期末供暖收费面积"})

    return sorted(fetch_companies), sorted(fetch_items), need_reaggregate_full


def _lookup_metric_with_alias(metric_values: Dict[str, float], item_name: str) -> float:
    direct = _to_float(metric_values.get(item_name))
    if direct != 0:
        return direct
    for alias in METRIC_ALIAS_MAP.get(item_name, []):
        alias_value = _to_float(metric_values.get(alias))
        if alias_value != 0:
            return alias_value
    return direct


def _synthesize_full_scope_monthly_rows(
    raw_rows: List[dict],
    *,
    target_base_items: List[str],
    use_report_month_scope: bool,
) -> List[dict]:
    """
    在“不含北部三家单位”模式下，按月实时重新聚合生成“全口径”基础指标行。
    原则：
    - 耗天然气量保留数据库原全口径行；
    - 入厂煤低位发热量按入厂煤量加权平均；
    - 其余指标优先采用片区池 ['主城区', '庄河', '研究院']，若主城区无值则回退底层池 ['北海', '北海水炉', '香海', '供热公司', '主城区电锅炉', '庄河', '研究院']；
    - 不处理单厂专属内部项，且不改主城区及其他公司原行。
    """
    if not raw_rows:
        return []

    non_full_rows = [row for row in raw_rows if _safe_str(row.get("company")) != FULL_SCOPE_COMPANY]
    buckets: Dict[Tuple[Any, str, str, Any], Dict[str, Dict[str, dict]]] = {}
    for row in raw_rows:
        bucket_key = (
            row.get("date"),
            _safe_str(row.get("period")),
            _safe_str(row.get("type")),
            row.get("report_month") if use_report_month_scope else None,
        )
        company = _safe_str(row.get("company"))
        item = _safe_str(row.get("item"))
        if not company or not item:
            continue
        buckets.setdefault(bucket_key, {}).setdefault(company, {})[item] = row

    synthesized_full_rows: List[dict] = []
    target_items_ordered = list(dict.fromkeys(target_base_items))
    for bucket_key, by_company in buckets.items():
        row_date, row_period, row_type, row_rmonth = bucket_key
        for item in target_items_ordered:
            if item in NON_FULL_SCOPE_ITEMS:
                continue
            if item in FULL_SCOPE_PRESERVE_RAW_ITEMS:
                raw_full_row = by_company.get(FULL_SCOPE_COMPANY, {}).get(item)
                if raw_full_row is not None:
                    synthesized_full_rows.append(dict(raw_full_row))
                continue
            if item in FULL_SCOPE_RELATED_PARTY_ITEMS:
                src_row = by_company.get(FULL_SCOPE_RELATED_PARTY_SOURCE_COMPANY, {}).get(item)
                if src_row is not None:
                    mapped_row = dict(src_row)
                    mapped_row["company"] = FULL_SCOPE_COMPANY
                    synthesized_full_rows.append(mapped_row)
                continue
            if item == COAL_LHV_ITEM:
                pairs: List[Tuple[float, float]] = []
                unit_val = ""
                op_time = None
                has_any_row = False
                for comp in RETAINED_DETAIL_COMPANIES:
                    lhv_row = by_company.get(comp, {}).get(COAL_LHV_ITEM)
                    if lhv_row is None:
                        continue
                    has_any_row = True
                    if not unit_val and _safe_str(lhv_row.get("unit")):
                        unit_val = _safe_str(lhv_row.get("unit"))
                    if lhv_row.get("operation_time") is not None:
                        op_time = max(op_time, lhv_row.get("operation_time")) if op_time else lhv_row.get("operation_time")
                    lhv_val = lhv_row.get("value")
                    if lhv_val is None:
                        continue
                    qty_row = by_company.get(comp, {}).get(COAL_QTY_ITEM)
                    qty_val = max(0.0, _to_float(qty_row.get("value"))) if qty_row is not None and qty_row.get("value") is not None else 0.0
                    pairs.append((qty_val, _to_float(lhv_val)))
                if not has_any_row:
                    continue
                if pairs:
                    total_qty = sum(q for q, _ in pairs)
                    weighted_lhv = (sum(q * lhv for q, lhv in pairs) / total_qty) if total_qty > 0 else 0.0
                    synthesized_val: Optional[float] = weighted_lhv
                else:
                    synthesized_val = None
                synthesized_full_rows.append(
                    {
                        "company": FULL_SCOPE_COMPANY,
                        "item": COAL_LHV_ITEM,
                        "unit": unit_val,
                        "value": synthesized_val,
                        "date": row_date,
                        "period": row_period,
                        "type": row_type,
                        "report_month": row_rmonth,
                        "operation_time": op_time,
                    }
                )
                continue

            source_item = FULL_SCOPE_SOURCE_ITEM_ALIAS.get(item, item)
            mc_row = by_company.get(MAIN_CITY_COMPANY, {}).get(source_item)
            pool = RETAINED_AREA_COMPANIES if (mc_row is not None and mc_row.get("value") is not None) else RETAINED_DETAIL_COMPANIES
            pool_rows = [
                by_company[comp][source_item]
                for comp in pool
                if comp in by_company and source_item in by_company[comp]
            ]
            if not pool_rows:
                continue
            non_null_vals = [_to_float(r.get("value")) for r in pool_rows if r.get("value") is not None]
            agg_val: Optional[float] = sum(non_null_vals) if non_null_vals else None
            unit_val = next((_safe_str(r.get("unit")) for r in pool_rows if _safe_str(r.get("unit"))), "")
            op_times = [r.get("operation_time") for r in pool_rows if r.get("operation_time") is not None]
            op_time = max(op_times) if op_times else None
            synthesized_full_rows.append(
                {
                    "company": FULL_SCOPE_COMPANY,
                    "item": item,
                    "unit": unit_val,
                    "value": agg_val,
                    "date": row_date,
                    "period": row_period,
                    "type": row_type,
                    "report_month": row_rmonth,
                    "operation_time": op_time,
                }
            )

    return [*non_full_rows, *synthesized_full_rows]


def _attach_full_scope_related_party_rows(
    monthly_rows: List[dict],
    *,
    target_items: List[str],
    use_report_month_scope: bool,
) -> List[dict]:
    """在含北部三家单位模式下，将股份本部的关联交易量指标映射至全口径。"""
    if not monthly_rows or not target_items:
        return [dict(r) for r in monthly_rows]

    existing_full_keys: Set[Tuple[Any, str, str, Any, str]] = set()
    source_rows: List[dict] = []
    target_item_set = set(target_items)
    for row in monthly_rows:
        company = _safe_str(row.get("company"))
        item = _safe_str(row.get("item"))
        rmonth = row.get("report_month") if use_report_month_scope else None
        key = (row.get("date"), _safe_str(row.get("period")), _safe_str(row.get("type")), rmonth, item)
        if company == FULL_SCOPE_COMPANY and item in target_item_set:
            existing_full_keys.add(key)
        elif company == FULL_SCOPE_RELATED_PARTY_SOURCE_COMPANY and item in target_item_set:
            source_rows.append(row)

    result = [dict(r) for r in monthly_rows]
    for src_row in source_rows:
        item = _safe_str(src_row.get("item"))
        rmonth = src_row.get("report_month") if use_report_month_scope else None
        key = (src_row.get("date"), _safe_str(src_row.get("period")), _safe_str(src_row.get("type")), rmonth, item)
        if key in existing_full_keys:
            continue
        mapped_row = dict(src_row)
        mapped_row["company"] = FULL_SCOPE_COMPANY
        result.append(mapped_row)
    return result


def _aggregate_rows_across_months(
    monthly_rows: List[dict],
    *,
    aggregate_months: bool,
) -> List[dict]:
    """按月份维度聚合行：普通流量求和；状态/能力指标按最新日期取值；入厂煤低位发热量按入厂煤量加权。"""
    if not aggregate_months or not monthly_rows:
        return [dict(r) for r in monthly_rows]

    coal_qty_lookup: Dict[Tuple[str, Any, str, str], float] = {}
    for row in monthly_rows:
        if _safe_str(row.get("item")) == COAL_QTY_ITEM and row.get("value") is not None:
            key = (
                _safe_str(row.get("company")),
                row.get("date"),
                _safe_str(row.get("period")),
                _safe_str(row.get("type")),
            )
            coal_qty_lookup[key] = _to_float(coal_qty_lookup.get(key)) + max(0.0, _to_float(row.get("value")))

    grouped: Dict[Tuple[str, str, str, str, str], List[dict]] = {}
    for row in monthly_rows:
        gkey = (
            _safe_str(row.get("company")),
            _safe_str(row.get("item")),
            _safe_str(row.get("unit")),
            _safe_str(row.get("period")),
            _safe_str(row.get("type")),
        )
        grouped.setdefault(gkey, []).append(row)

    aggregated: List[dict] = []
    for (company, item, unit, period, row_type), group_rows in grouped.items():
        op_times = [r.get("operation_time") for r in group_rows if r.get("operation_time") is not None]
        max_op_time = max(op_times) if op_times else None
        if item in STOCK_LATEST_ITEMS:
            non_null_rows = [r for r in group_rows if r.get("value") is not None]
            if non_null_rows:
                latest_row = max(
                    non_null_rows,
                    key=lambda r: (
                        r.get("date") or date.min,
                        r.get("operation_time") or datetime.min,
                    ),
                )
                agg_val: Optional[float] = _to_float(latest_row.get("value"))
            else:
                agg_val = None
        elif item == COAL_LHV_ITEM:
            non_null_rows = [r for r in group_rows if r.get("value") is not None]
            if not non_null_rows:
                agg_val = None
            else:
                weighted_sum = 0.0
                total_qty = 0.0
                for r in non_null_rows:
                    qty = coal_qty_lookup.get((company, r.get("date"), period, row_type), 0.0)
                    weighted_sum += qty * _to_float(r.get("value"))
                    total_qty += qty
                agg_val = (weighted_sum / total_qty) if total_qty > 0 else 0.0
        else:
            non_null_vals = [_to_float(r.get("value")) for r in group_rows if r.get("value") is not None]
            agg_val = sum(non_null_vals) if non_null_vals else None

        aggregated.append(
            {
                "company": company,
                "item": item,
                "unit": unit,
                "value": agg_val,
                "date": None,
                "period": period,
                "type": row_type,
                "report_month": None,
                "operation_time": max_op_time,
            }
        )
    return aggregated


def _compute_calculated_indicator(
    indicator: str,
    metric_values: Dict[str, float],
    cache: Dict[str, float],
    day_count: int,
    *,
    company_name: str = "",
    company_metrics_lookup: Optional[Dict[str, Dict[str, float]]] = None,
    north_three_scope: str = "include",
    exclude_eb_yjy_for_heating_power_rate: bool = False,
) -> float:
    if indicator in cache:
        return cache[indicator]

    def val(item_name: str) -> float:
        if item_name in CALCULATED_ITEM_SET:
            if item_name in cache:
                return _to_float(cache.get(item_name))
            if item_name in metric_values:
                return _to_float(metric_values.get(item_name))
            return _compute_calculated_indicator(
                item_name,
                metric_values,
                cache,
                day_count,
                company_name=company_name,
                company_metrics_lookup=company_metrics_lookup,
                north_three_scope=north_three_scope,
                exclude_eb_yjy_for_heating_power_rate=exclude_eb_yjy_for_heating_power_rate,
            )
        return _lookup_metric_with_alias(metric_values, item_name)

    def cval(target_company: str, item_name: str) -> float:
        comp_metrics = (company_metrics_lookup or {}).get(target_company) or {}
        return _lookup_metric_with_alias(comp_metrics, item_name)

    if company_name == FULL_SCOPE_COMPANY and indicator == "供热标准煤耗率":
        heat_total = val("供热量")
        deduct_yjy = cval("研究院", "供热量")
        deduct_eb = cval("主城区电锅炉", "供热量")
        deduct_bought = val("外购热量")
        computed = _safe_div(val("供热耗标煤量") * 1000.0, heat_total - deduct_yjy - deduct_eb - deduct_bought)
    elif company_name == FULL_SCOPE_COMPANY and indicator == "供热厂用电率":
        cogen_plants = (
            FULL_SCOPE_COGEN_PLANTS_RETAINED
            if north_three_scope == "exclude"
            else FULL_SCOPE_COGEN_PLANTS_ALL
        )
        cogen_heat_total = sum(cval(plant, "供热量") for plant in cogen_plants)
        computed = _safe_div(val("供热厂用电量") * 10000.0, cogen_heat_total)
    elif company_name == FULL_SCOPE_COMPANY and indicator == "发电水耗率":
        cogen_plants = (
            FULL_SCOPE_COGEN_PLANTS_RETAINED
            if north_three_scope == "exclude"
            else FULL_SCOPE_COGEN_PLANTS_ALL
        )
        gen_water_total = 0.0
        for plant in cogen_plants:
            heat_share = _safe_div(cval(plant, "供热耗标煤量"), cval(plant, "耗标煤总量"))
            gen_water_total += (cval(plant, "耗水量") - cval(plant, "供汽量") - cval(plant, "热网耗水量")) * (
                1.0 - heat_share
            )
        computed = _safe_div(gen_water_total, val("发电量"))
    elif company_name == FULL_SCOPE_COMPANY and indicator == "供热水耗率":
        cogen_plants = (
            FULL_SCOPE_COGEN_PLANTS_RETAINED
            if north_three_scope == "exclude"
            else FULL_SCOPE_COGEN_PLANTS_ALL
        )
        heat_only_plants = (
            FULL_SCOPE_HEAT_ONLY_PLANTS_RETAINED
            if north_three_scope == "exclude"
            else FULL_SCOPE_HEAT_ONLY_PLANTS_ALL
        )
        heat_water_total = 0.0
        for plant in cogen_plants:
            heat_share = _safe_div(cval(plant, "供热耗标煤量"), cval(plant, "耗标煤总量"))
            heat_water_total += (
                (cval(plant, "耗水量") - cval(plant, "供汽量") - cval(plant, "热网耗水量")) * heat_share
                + cval(plant, "供汽量")
                + cval(plant, "热网耗水量")
            )
        for plant in heat_only_plants:
            heat_water_total += cval(plant, "耗水量")
        computed = _safe_div(heat_water_total, val("供热量"))
    elif (
        company_name == FULL_SCOPE_COMPANY
        and indicator == "供暖电耗率"
        and exclude_eb_yjy_for_heating_power_rate
    ):
        deduct_power = sum(cval(plant, "热网耗电量") for plant in FULL_SCOPE_HEATING_POWER_DEDUCT_COMPANIES)
        deduct_area = sum(cval(plant, "期末供暖收费面积") for plant in FULL_SCOPE_HEATING_POWER_DEDUCT_COMPANIES)
        computed = _safe_div((val("热网耗电量") - deduct_power) * 10000.0, val("期末供暖收费面积") - deduct_area)
    elif (
        company_name == MAIN_CITY_COMPANY
        and indicator == "供暖电耗率"
        and exclude_eb_yjy_for_heating_power_rate
    ):
        deduct_power = sum(cval(plant, "热网耗电量") for plant in MAIN_CITY_HEATING_POWER_DEDUCT_COMPANIES)
        deduct_area = sum(cval(plant, "期末供暖收费面积") for plant in MAIN_CITY_HEATING_POWER_DEDUCT_COMPANIES)
        computed = _safe_div((val("热网耗电量") - deduct_power) * 10000.0, val("期末供暖收费面积") - deduct_area)
    else:
        company_override_map = CALCULATED_ITEM_COMPANY_FORMULAS.get(indicator) or {}
        formula = str(company_override_map.get(company_name) or CALCULATED_ITEM_FORMULAS.get(indicator) or "").strip()
        if not formula:
            computed = 0.0
        else:
            context: Dict[str, float] = {"天数": float(max(0, int(day_count or 0)))}
            dependencies = CALCULATED_DEPENDENCY_MAP.get(indicator, set())
            for dep in dependencies:
                dep_name = str(dep)
                if dep_name == "天数":
                    continue
                context[dep_name] = val(dep_name)
            computed = evaluate_formula(formula, context)

    cache[indicator] = _normalize_calc_value(computed)
    return cache[indicator]


def _compute_calculated_two_pass(
    metric_values: Dict[str, float],
    selected_calc_items: List[str],
    day_count: int,
    *,
    company_name: str = "",
    company_metrics_lookup: Optional[Dict[str, Dict[str, float]]] = None,
    north_three_scope: str = "include",
    exclude_eb_yjy_for_heating_power_rate: bool = False,
) -> Dict[str, float]:
    if not selected_calc_items:
        return {}
    working_metrics: Dict[str, float] = dict(metric_values)
    result: Dict[str, float] = {}
    # 固定执行两轮，确保“计算指标依赖计算指标”场景可稳定收敛。
    for _ in range(2):
        pass_cache: Dict[str, float] = {}
        for indicator in selected_calc_items:
            result[indicator] = _compute_calculated_indicator(
                indicator,
                working_metrics,
                pass_cache,
                day_count,
                company_name=company_name,
                company_metrics_lookup=company_metrics_lookup,
                north_three_scope=north_three_scope,
                exclude_eb_yjy_for_heating_power_rate=exclude_eb_yjy_for_heating_power_rate,
            )
        working_metrics.update(result)
    return result


def _build_calculated_rows(
    base_rows: List[dict],
    request: QueryRequest,
    selected_calc_items: List[str],
    aggregate_months: bool,
    *,
    companion_rows: Optional[List[dict]] = None,
    north_three_scope: Optional[str] = None,
    exclude_eb_yjy_for_heating_power_rate: Optional[bool] = None,
) -> List[dict]:
    if not base_rows or not selected_calc_items:
        return []

    resolved_scope = north_three_scope or _resolve_north_three_scope(request)
    resolved_exclude_eb_yjy = (
        _resolve_exclude_eb_yjy_for_heating_power_rate(request)
        if exclude_eb_yjy_for_heating_power_rate is None
        else bool(exclude_eb_yjy_for_heating_power_rate)
    )
    use_report_month_scope = bool(
        _safe_str(request.report_month_from) or _safe_str(request.report_month_to)
    )
    grouped_metrics: Dict[Tuple[str, str, str, Optional[str], Optional[str]], Dict[str, float]] = {}
    grouped_meta: Dict[Tuple[str, str, str, Optional[str], Optional[str]], dict] = {}
    for row in base_rows:
        key = (
            _safe_str(row.get("company")),
            _safe_str(row.get("period")),
            _safe_str(row.get("type")),
            row.get("date"),
            row.get("report_month") if use_report_month_scope else None,
        )
        metrics = grouped_metrics.setdefault(key, {})
        metric_name = _safe_str(row.get("item"))
        metric_value = row.get("value")
        if metric_name:
            metrics[metric_name] = _to_float(metrics.get(metric_name)) + _to_float(metric_value)
        grouped_meta.setdefault(
            key,
            {
                "company": row.get("company"),
                "period": row.get("period"),
                "type": row.get("type"),
                "date": row.get("date"),
                "report_month": row.get("report_month") if use_report_month_scope else None,
                "operation_time": row.get("operation_time"),
            },
        )

    companion_source = companion_rows if companion_rows is not None else base_rows
    companion_lookup: Dict[Tuple[str, str, Optional[str], Optional[str]], Dict[str, Dict[str, float]]] = {}
    for row in companion_source:
        win_key = (
            _safe_str(row.get("period")),
            _safe_str(row.get("type")),
            row.get("date"),
            row.get("report_month") if use_report_month_scope else None,
        )
        comp_name = _safe_str(row.get("company"))
        metric_name = _safe_str(row.get("item"))
        if not comp_name or not metric_name:
            continue
        comp_metrics = companion_lookup.setdefault(win_key, {}).setdefault(comp_name, {})
        comp_metrics[metric_name] = _to_float(comp_metrics.get(metric_name)) + _to_float(row.get("value"))

    calculated_rows: List[dict] = []
    for key, metric_values in grouped_metrics.items():
        meta = grouped_meta.get(key, {})
        company_name = _safe_str(meta.get("company"))
        win_key = (
            _safe_str(meta.get("period")),
            _safe_str(meta.get("type")),
            meta.get("date"),
            meta.get("report_month") if use_report_month_scope else None,
        )
        day_count = _resolve_group_day_count(
            request=request,
            row_date=meta.get("date"),
            row_report_month=meta.get("report_month"),
            aggregate_months=aggregate_months,
        )
        calc_values = _compute_calculated_two_pass(
            metric_values=metric_values,
            selected_calc_items=selected_calc_items,
            day_count=day_count,
            company_name=company_name,
            company_metrics_lookup=companion_lookup.get(win_key),
            north_three_scope=resolved_scope,
            exclude_eb_yjy_for_heating_power_rate=resolved_exclude_eb_yjy,
        )
        for indicator in selected_calc_items:
            company_scope = CALCULATED_ITEM_COMPANY_MAP.get(indicator) or {"all"}
            if "all" not in company_scope and company_name not in company_scope:
                continue
            value = _to_float(calc_values.get(indicator))
            calculated_rows.append(
                {
                    "company": meta.get("company"),
                    "item": indicator,
                    "unit": CALCULATED_ITEM_UNITS.get(indicator, ""),
                    "value": value,
                    "date": meta.get("date"),
                    "period": meta.get("period"),
                    "type": meta.get("type"),
                    "report_month": meta.get("report_month"),
                    "operation_time": meta.get("operation_time"),
                }
            )
    return calculated_rows


def _parse_import_csv_rows(content: bytes) -> Tuple[List[dict], int]:
    try:
        text_content = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail="CSV 编码需为 UTF-8（可带 BOM）") from exc
    reader = csv.DictReader(text_content.splitlines())
    required_fields = {"company", "item", "unit", "value", "date", "period", "type", "report_month"}
    headers = set(reader.fieldnames or [])
    missing = [field for field in required_fields if field not in headers]
    if missing:
        raise HTTPException(status_code=422, detail=f"CSV 缺少必要字段：{', '.join(missing)}")

    parsed_rows: List[dict] = []
    null_value_rows = 0
    for index, row in enumerate(reader, start=2):
        company = str(row.get("company") or "").strip()
        item = str(row.get("item") or "").strip()
        period = str(row.get("period") or "").strip()
        value_type = str(row.get("type") or "").strip()
        if not company or not item or not period or not value_type:
            raise HTTPException(status_code=422, detail=f"第 {index} 行 company/item/period/type 不能为空")
        value_raw = str(row.get("value") or "").strip()
        normalized_value = value_raw.lower()
        if normalized_value in NULL_VALUE_TOKENS:
            value = None
            null_value_rows += 1
        else:
            try:
                value = float(value_raw)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=f"第 {index} 行 value 不是有效数字") from exc
        parsed_rows.append(
            {
                "company": company,
                "item": item,
                "unit": str(row.get("unit") or "").strip(),
                "value": value,
                "date": _parse_iso_date(str(row.get("date") or ""), "date"),
                "period": period,
                "type": value_type,
                "report_month": _parse_iso_date(str(row.get("report_month") or ""), "report_month"),
            }
        )
    return parsed_rows, null_value_rows


def _build_query_sql_parts(request: QueryRequest):
    where_parts: List[str] = []
    params: dict = {}
    bind_params = []

    report_month_from = _parse_optional_date(request.report_month_from, "report_month_from")
    report_month_to = _parse_optional_date(request.report_month_to, "report_month_to")
    date_from = _parse_optional_date(request.date_from, "date_from")
    date_to = _parse_optional_date(request.date_to, "date_to")
    companies = _normalize_text_list(request.companies)
    items = _normalize_text_list(request.items)
    periods = _normalize_text_list(request.periods)
    types = _normalize_text_list(request.types)

    if report_month_from is not None:
        where_parts.append("report_month >= :report_month_from")
        params["report_month_from"] = report_month_from
    if report_month_to is not None:
        where_parts.append("report_month <= :report_month_to")
        params["report_month_to"] = report_month_to

    if date_from is not None and date_to is not None:
        _append_current_date_condition(where_parts, params, bind_params, request, date_from, date_to, types)
    elif date_from is not None:
        where_parts.append("date >= :date_from")
        params["date_from"] = date_from
    elif date_to is not None:
        where_parts.append("date <= :date_to")
        params["date_to"] = date_to

    if companies:
        where_parts.append("company IN :companies")
        params["companies"] = companies
        bind_params.append(bindparam("companies", expanding=True))
    if items:
        where_parts.append("item IN :items")
        params["items"] = items
        bind_params.append(bindparam("items", expanding=True))
    if periods:
        where_parts.append("period IN :periods")
        params["periods"] = periods
        bind_params.append(bindparam("periods", expanding=True))
    if types:
        where_parts.append("type IN :types")
        params["types"] = types
        bind_params.append(bindparam("types", expanding=True))

    where_clause = " AND ".join(where_parts)
    return where_clause, params, bind_params


def _resolve_order_fields(order_mode: str, order_fields: List[str], aggregate_companies: bool) -> List[str]:
    allowed = {"time", "company", "item", "period", "type"}
    requested = []
    for value in order_fields or []:
        key = str(value or "").strip().lower()
        if key in allowed and key not in requested:
            requested.append(key)
    if not requested:
        requested = ["time", "item", "company"] if order_mode == "item_first" else ["time", "company", "item"]
    final_fields: List[str] = []
    for key in requested:
        if aggregate_companies and key == "company":
            continue
        if key not in final_fields:
            final_fields.append(key)
    for key in ("time", "company", "item", "period", "type"):
        if aggregate_companies and key == "company":
            continue
        if key not in final_fields:
            final_fields.append(key)
    return final_fields


def _month_start(value: date) -> date:
    return date(value.year, value.month, 1)


def _iter_month_starts(start: date, end: date) -> List[date]:
    month_list: List[date] = []
    cursor = _month_start(start)
    end_month = _month_start(end)
    while cursor <= end_month:
        month_list.append(cursor)
        if cursor.month == 12:
            cursor = date(cursor.year + 1, 1, 1)
        else:
            cursor = date(cursor.year, cursor.month + 1, 1)
    return month_list


def _iter_current_value_dates(start: date, end: date, use_april_5_for_current: bool) -> List[date]:
    result: List[date] = []
    for month_start in _iter_month_starts(start, end):
        if use_april_5_for_current and month_start.month == 4:
            result.append(date(month_start.year, 4, 5))
            result.append(month_start)
        else:
            result.append(month_start)
    return result


def _uses_april_5_current(request: QueryRequest) -> bool:
    return bool(getattr(request, "use_april_5_for_current", False))


def _has_real_type(types: List[str]) -> bool:
    return "real" in {str(item or "").strip().lower() for item in (types or [])}


def _append_current_date_condition(
    where_parts: List[str],
    params: dict,
    bind_params: List,
    request: QueryRequest,
    start: date,
    end: date,
    types: List[str],
    prefix: str = "date",
) -> List[date]:
    if _has_real_type(types):
        use_april_5 = _uses_april_5_current(request)
        value_dates = _iter_current_value_dates(start, end, use_april_5)
        date_param = f"{prefix}_current_dates"
        params[date_param] = value_dates
        bind_params.append(bindparam(date_param, expanding=True))
        april_fallback_guard = (
            "NOT (date_part('month', date) = 4 AND date_part('day', date) = 1 AND EXISTS ("
            "SELECT 1 FROM monthly_data_show april5 "
            "WHERE april5.company = monthly_data_show.company "
            "AND april5.item = monthly_data_show.item "
            "AND april5.period = monthly_data_show.period "
            "AND april5.type = monthly_data_show.type "
            "AND april5.date = monthly_data_show.date + 4"
            "))"
        )
        if any(str(item or "").strip().lower() != "real" for item in (types or [])):
            from_param = f"{prefix}_from"
            to_param = f"{prefix}_to"
            real_date_sql = f"type = 'real' AND date IN :{date_param}"
            if use_april_5:
                real_date_sql = f"{real_date_sql} AND {april_fallback_guard}"
            where_parts.append(
                f"(({real_date_sql}) OR "
                f"(type <> 'real' AND date >= :{from_param} AND date <= :{to_param}))"
            )
            params[from_param] = start
            params[to_param] = end
        else:
            where_parts.append(f"date IN :{date_param}")
            if use_april_5:
                where_parts.append(april_fallback_guard)
        return value_dates

    from_param = f"{prefix}_from"
    to_param = f"{prefix}_to"
    where_parts.append(f"date >= :{from_param}")
    where_parts.append(f"date <= :{to_param}")
    params[from_param] = start
    params[to_param] = end
    return _iter_month_starts(start, end)


def _build_april_value_date_note(session, request: QueryRequest, start: date, end: date, label: str) -> str:
    if not (_uses_april_5_current(request) and start <= end):
        return ""
    april_months = [month for month in _iter_month_starts(start, end) if month.month == 4]
    if not april_months:
        return ""

    companies = _resolve_effective_companies(request)
    if _resolve_north_three_scope(request) == "exclude" and FULL_SCOPE_COMPANY in companies:
        expanded = [c for c in companies if c != FULL_SCOPE_COMPANY]
        for rc in RETAINED_ALL_COMPANIES:
            if rc not in expanded:
                expanded.append(rc)
        companies = expanded
    periods = _normalize_text_list(request.periods)
    types = _normalize_text_list(request.types)
    selected_items = _normalize_text_list(request.items)
    query_items = sorted(set([x for x in selected_items if x != AVERAGE_TEMPERATURE_ITEM] + _collect_required_base_items(
        [x for x in selected_items if x in CALCULATED_ITEM_SET]
    )))
    if not (companies and periods and types and query_items and _has_real_type(types)):
        return ""

    stmt = text(
        """
        SELECT DISTINCT date
        , company
        , item
        , period
        FROM monthly_data_show
        WHERE company IN :companies
          AND item IN :items
          AND period IN :periods
          AND type = 'real'
          AND date IN :candidate_dates
        """
    ).bindparams(
        bindparam("companies", expanding=True),
        bindparam("items", expanding=True),
        bindparam("periods", expanding=True),
        bindparam("candidate_dates", expanding=True),
    )

    note_parts: List[str] = []
    for month_start in april_months:
        april_5 = date(month_start.year, 4, 5)
        april_1 = month_start
        rows = session.execute(
            stmt,
            {
                "companies": companies,
                "items": query_items,
                "periods": periods,
                "candidate_dates": [april_5, april_1],
            },
        ).mappings().all()
        april_5_keys = {
            (str(row.get("company") or ""), str(row.get("item") or ""), str(row.get("period") or ""))
            for row in rows
            if row.get("date") == april_5
        }
        april_1_keys = {
            (str(row.get("company") or ""), str(row.get("item") or ""), str(row.get("period") or ""))
            for row in rows
            if row.get("date") == april_1
        }
        fallback_keys = april_1_keys - april_5_keys
        if april_5_keys and fallback_keys:
            note_parts.append(f"{label}{month_start.year}年4月部分实际值使用04-05，缺失维度回退04-01")
        elif april_5_keys:
            note_parts.append(f"{label}{month_start.year}年4月实际值使用04-05")
        elif april_1_keys:
            note_parts.append(f"{label}{month_start.year}年4月未命中04-05，回退使用04-01")
    return "；".join(note_parts)


def _normalize_monthly_single_day_end(start_date: date, end_date: date, periods: List[str]) -> date:
    """当月度查询起止同为月初1日（单月简写）时，按该月月末扩展，确保设备利用率天数与气温区间按整月计算。"""
    period_set = {str(x or "").strip().lower() for x in (periods or ["month"])}
    if start_date == end_date and start_date.day == 1 and "month" in period_set:
        return date(start_date.year, start_date.month, calendar.monthrange(start_date.year, start_date.month)[1])
    return end_date


def _pick_temperature_date_range(request: QueryRequest) -> Tuple[Optional[date], Optional[date]]:
    date_from = _parse_optional_date(request.date_from, "date_from")
    date_to = _parse_optional_date(request.date_to, "date_to")
    if date_from and date_to:
        return date_from, _normalize_monthly_single_day_end(date_from, date_to, request.periods)
    report_from = _parse_optional_date(request.report_month_from, "report_month_from")
    report_to = _parse_optional_date(request.report_month_to, "report_month_to")
    if report_from and report_to:
        return report_from, report_to
    if date_from and not date_to:
        month_start = _month_start(date_from)
        month_end = date(date_from.year, date_from.month, calendar.monthrange(date_from.year, date_from.month)[1])
        return month_start, month_end
    if date_to and not date_from:
        month_start = _month_start(date_to)
        month_end = date(date_to.year, date_to.month, calendar.monthrange(date_to.year, date_to.month)[1])
        return month_start, month_end
    if report_from and not report_to:
        month_start = _month_start(report_from)
        month_end = date(report_from.year, report_from.month, calendar.monthrange(report_from.year, report_from.month)[1])
        return month_start, month_end
    if report_to and not report_from:
        month_start = _month_start(report_to)
        month_end = date(report_to.year, report_to.month, calendar.monthrange(report_to.year, report_to.month)[1])
        return month_start, month_end
    return None, None


def _safe_str(value: object) -> str:
    return str(value or "").strip()


def _is_temperature_item_name(item: object) -> bool:
    text = _safe_str(item)
    return bool(text) and (text == AVERAGE_TEMPERATURE_ITEM or TEMPERATURE_ITEM_KEYWORD in text)


def _is_heating_season_date(target: Optional[date]) -> bool:
    if target is None:
        return False
    month_day = (target.month, target.day)
    return month_day >= HEATING_SEASON_START or month_day <= HEATING_SEASON_END


def _iter_heating_season_segments(range_start: date, range_end: date) -> List[Tuple[date, date]]:
    if range_start > range_end:
        return []
    segments: List[Tuple[date, date]] = []
    start_year = range_start.year - 1
    end_year = range_end.year
    for year in range(start_year, end_year + 1):
        season_start = date(year, HEATING_SEASON_START[0], HEATING_SEASON_START[1])
        season_end = date(year + 1, HEATING_SEASON_END[0], HEATING_SEASON_END[1])
        actual_start = max(range_start, season_start)
        actual_end = min(range_end, season_end)
        if actual_start <= actual_end:
            segments.append((actual_start, actual_end))
    return segments


def _extract_row_reference_date(row: Dict[str, Any]) -> Optional[date]:
    for field in ("date", "report_month"):
        raw = row.get(field)
        if isinstance(raw, date):
            return raw
        text = _safe_str(raw)
        if not text:
            continue
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            continue
    return None


def _filter_temperature_rows_by_heating_season(rows: List[dict]) -> List[dict]:
    filtered_rows: List[dict] = []
    for row in rows:
        if not _is_temperature_item_name(row.get("item")):
            filtered_rows.append(row)
            continue
        ref_date = _extract_row_reference_date(row)
        if ref_date is not None and _is_heating_season_date(ref_date):
            filtered_rows.append(row)
    return filtered_rows


def _compute_average_temperature_value(session, range_start: date, range_end: date) -> Optional[float]:
    segments = _iter_heating_season_segments(range_start, range_end)
    if not segments:
        return None
    stmt = text(
        """
        SELECT aver_temp
        FROM calc_temperature_data
        WHERE date BETWEEN :date_from AND :date_to
        ORDER BY date
        """
    )
    values: List[float] = []
    for segment_start, segment_end in segments:
        rows = session.execute(
            stmt,
            {"date_from": segment_start, "date_to": segment_end},
        ).mappings().all()
        for row in rows:
            value = _to_optional_float(row.get("aver_temp"))
            if value is not None:
                values.append(value)
    if not values:
        return None
    return sum(values) / len(values)


def _build_rank_map(values: List[str]) -> Dict[str, int]:
    rank_map: Dict[str, int] = {}
    for idx, value in enumerate(values or []):
        key = _safe_str(value)
        if key and key not in rank_map:
            rank_map[key] = idx
    return rank_map


def _merge_and_sort_rows(
    rows: List[dict],
    order_fields: List[str],
    aggregate_months: bool,
    rank_maps: Optional[Dict[str, Dict[str, int]]] = None,
    penetrate_history: bool = False,
) -> List[dict]:
    rank_maps = rank_maps or {}

    def _parse_sort_date(v: Optional[str]) -> Optional[date]:
        if not v:
            return None
        text_v = str(v).strip()
        if "~" in text_v:
            text_v = text_v.split("~")[0].strip()
        if len(text_v) == 7 and text_v.count("-") == 1:
            text_v = f"{text_v}-01"
        try:
            return date.fromisoformat(text_v[:10])
        except Exception:
            return None

    def _date_desc_key(v: Optional[str]):
        d = _parse_sort_date(v)
        if d is None:
            return (1, 0)
        return (0, -d.toordinal())

    def _date_asc_key(v: Optional[str]):
        d = _parse_sort_date(v)
        if d is None:
            return (1, 0)
        return (0, d.toordinal())

    def _time_key(row: dict):
        # 查询工具默认按业务月份(date)理解时间，只有缺失时才回退到来源月份(report_month)。
        raw = row.get("date") or row.get("report_month")
        return _date_asc_key(raw)

    def _rank_key(field: str, value: object):
        txt = _safe_str(value)
        rank_map = rank_maps.get(field) or {}
        if txt in rank_map:
            return (0, rank_map[txt], txt)
        return (1, 10**9, txt)

    def _row_key(row: dict):
        key_parts: List[object] = []
        is_avg_temp = 0 if _safe_str(row.get("item")) == AVERAGE_TEMPERATURE_ITEM else 1
        key_parts.append(is_avg_temp)
        for field in order_fields:
            if field == "time":
                if aggregate_months and not penetrate_history:
                    # 仅在非穿透且纯月份聚合时，时间维度无实际排序意义，放固定占位保持稳定排序。
                    key_parts.append((1, 0))
                else:
                    key_parts.append(_time_key(row))
                continue
            key_parts.append(_rank_key(field, row.get(field)))
        # 若用户未显式选择 time，则保持历史行为：时间降序优先（最新月份/周期在前）。
        if (not aggregate_months or penetrate_history) and ("time" not in order_fields):
            key_parts.append(_date_desc_key(row.get("date")))
            key_parts.append(_date_desc_key(row.get("report_month")))
        key_parts.append(_safe_str(row.get("unit")))
        return tuple(key_parts)

    return sorted(rows, key=_row_key)


def _sort_comparison_rows(
    rows: List[QueryComparisonRow],
    order_fields: List[str],
    rank_maps: Dict[str, Dict[str, int]],
) -> List[QueryComparisonRow]:
    def _rank_key(field: str, value: object):
        txt = _safe_str(value)
        rank_map = rank_maps.get(field) or {}
        if txt in rank_map:
            return (0, rank_map[txt], txt)
        return (1, 10**9, txt)

    def _row_key(row: QueryComparisonRow):
        key_parts: List[object] = []
        is_avg_temp = 0 if _safe_str(getattr(row, "item", "")) == AVERAGE_TEMPERATURE_ITEM else 1
        key_parts.append(is_avg_temp)
        for field in order_fields:
            if field == "time":
                continue
            key_parts.append(_rank_key(field, getattr(row, field, "")))
        key_parts.append(_safe_str(row.unit))
        return tuple(key_parts)

    return sorted(rows, key=_row_key)


def _format_window_label(start_date: date, end_date: date) -> str:
    if start_date == end_date:
        return start_date.isoformat()
    return f"{start_date.isoformat()} ~ {end_date.isoformat()}"


def _shift_year_safe(src: date, years: int) -> date:
    target_year = src.year + years
    last_day = calendar.monthrange(target_year, src.month)[1]
    return date(target_year, src.month, min(src.day, last_day))


def _resolve_mom_window(current_start: date, current_end: date) -> Tuple[date, date]:
    """
    环比窗口规则：
    - 若当前窗口为“连续自然月区间”（从月初到某月月末），则环比取“紧邻向前、等月数”的自然月区间；
      例如 2026-01-01~2026-02-28 -> 2025-11-01~2025-12-31；
    - 否则按原滚动窗口（向前平移同天数）计算。
    """
    current_end_month_last = calendar.monthrange(current_end.year, current_end.month)[1]
    is_natural_month_span = (
        current_start.day == 1
        and current_end.day == current_end_month_last
    )
    if is_natural_month_span:
        month_count = (current_end.year - current_start.year) * 12 + (current_end.month - current_start.month) + 1
        prev_month_end = current_start - timedelta(days=1)
        prev_start_year = prev_month_end.year
        prev_start_month = prev_month_end.month - (month_count - 1)
        while prev_start_month <= 0:
            prev_start_month += 12
            prev_start_year -= 1
        prev_month_start = date(prev_start_year, prev_start_month, 1)
        return prev_month_start, prev_month_end
    window_days = (current_end - current_start).days + 1
    mom_end = current_start - timedelta(days=1)
    mom_start = mom_end - timedelta(days=window_days - 1)
    return mom_start, mom_end


def _resolve_compare_window(request: QueryRequest) -> Tuple[Optional[date], Optional[date]]:
    date_from = _parse_optional_date(request.date_from, "date_from")
    date_to = _parse_optional_date(request.date_to, "date_to")
    if date_from and date_to:
        return date_from, _normalize_monthly_single_day_end(date_from, date_to, request.periods)
    if date_from and not date_to:
        month_end = date(date_from.year, date_from.month, calendar.monthrange(date_from.year, date_from.month)[1])
        return date_from, month_end
    if date_to and not date_from:
        month_start = date(date_to.year, date_to.month, 1)
        return month_start, date_to

    report_from = _parse_optional_date(request.report_month_from, "report_month_from")
    report_to = _parse_optional_date(request.report_month_to, "report_month_to")
    if report_from and report_to:
        return report_from, report_to
    if report_from and not report_to:
        month_end = date(report_from.year, report_from.month, calendar.monthrange(report_from.year, report_from.month)[1])
        return report_from, month_end
    if report_to and not report_from:
        month_start = date(report_to.year, report_to.month, 1)
        return month_start, report_to
    return None, None


def _calc_rate(current_value: Optional[float], base_value: Optional[float]) -> Optional[float]:
    if current_value is None or base_value is None:
        return None
    if base_value == 0:
        return None
    return (current_value - base_value) / abs(base_value)


def _calc_completion_rate(completed_value: Optional[float], plan_value: Optional[float]) -> Optional[float]:
    if completed_value is None or plan_value is None:
        return None
    if plan_value == 0:
        return None
    return completed_value / plan_value


def _parse_window_label_dates(label: str) -> Tuple[Optional[str], Optional[str]]:
    text_label = str(label or "").strip()
    if not text_label:
        return None, None
    if "~" in text_label:
        parts = [x.strip() for x in text_label.split("~", 1)]
        if len(parts) == 2:
            return parts[0], parts[1]
    return text_label, text_label


def _build_monthly_ai_payload(payload: MonthlyAiReportStartPayload) -> Dict[str, Any]:
    compare_rows = payload.comparison_rows if isinstance(payload.comparison_rows, list) else []
    rows: List[Dict[str, Any]] = []
    ring_prev_totals: Dict[str, float] = {}
    plan_entries: List[Dict[str, Any]] = []
    for row in compare_rows:
        if not isinstance(row, dict):
            continue
        company = _safe_str(row.get("company"))
        item = _safe_str(row.get("item"))
        if not company or not item:
            continue
        unit = _safe_str(row.get("unit"))
        key = f"{company}|{item}"
        label = f"{company} / {item}"
        current_value = _to_optional_float(row.get("currentValue"))
        yoy_value = _to_optional_float(row.get("yoyValue"))
        mom_value = _to_optional_float(row.get("momValue"))
        plan_value = _to_optional_float(row.get("planValue"))
        yoy_rate = _to_optional_float(row.get("yoyRate"))
        mom_rate = _to_optional_float(row.get("momRate"))
        rows.append(
            {
                "key": key,
                "label": label,
                "unit": unit,
                "value_type": "analysis",
                "current": current_value,
                "peer": yoy_value,
                "total_current": current_value,
                "total_peer": yoy_value,
                "delta": yoy_rate * 100 if yoy_rate is not None else None,
                "total_delta": yoy_rate * 100 if yoy_rate is not None else None,
                "ring_ratio": mom_rate * 100 if mom_rate is not None else None,
                "decimals": 2,
                "timeline": [],
            }
        )
        if mom_value is not None:
            ring_prev_totals[key] = mom_value
        if plan_value is not None:
            completion_rate = (current_value / plan_value * 100) if (current_value is not None and plan_value != 0) else None
            plan_entries.append(
                {
                    "key": key,
                    "label": label,
                    "unit": unit,
                    "actual_value": current_value,
                    "plan_value": plan_value,
                    "completion_rate": completion_rate,
                }
            )

    start_date, end_date = _parse_window_label_dates(payload.current_window_label)
    scope = "exclude" if _safe_str(getattr(payload, "north_three_scope", "include")).lower() == "exclude" else "include"
    exclude_eb_yjy = bool(getattr(payload, "exclude_eb_yjy_for_heating_power_rate", False))
    scope_desc = (
        "不含北部三家单位（已剔除金州、北方、金普，全口径实时重算）"
        if scope == "exclude"
        else "含北部三家单位（包含金州、北方、金普）"
    )
    heating_power_desc = (
        "；供暖电耗率分子分母剔除口径：全口径不含主城区电锅炉与研究院，主城区不含主城区电锅炉"
        if exclude_eb_yjy
        else "；供暖电耗率含主城区电锅炉与研究院"
    )
    meta = {
        "unit_label": f"月报查询 · {scope_desc}{heating_power_desc}",
        "north_three_scope": scope,
        "north_three_scope_label": scope_desc,
        "exclude_eb_yjy_for_heating_power_rate": exclude_eb_yjy,
        "analysis_mode": "month",
        "analysis_mode_label": "月报分析",
        "start_date": start_date,
        "end_date": end_date,
    }
    ai_payload: Dict[str, Any] = {
        "meta": meta,
        "rows": rows,
        "warnings": [],
        "ringCompare": {
            "range": {
                "start": _parse_window_label_dates(payload.mom_window_label)[0],
                "end": _parse_window_label_dates(payload.mom_window_label)[1],
            },
            "prevTotals": ring_prev_totals,
            "note": "" if ring_prev_totals else "当前窗口缺少可用环比数据",
        },
        "plan_comparison": {
            "period_start": start_date,
            "period_end": end_date,
            "month_label": str(payload.plan_window_label or "")[:7],
            "entries": plan_entries,
        },
        "resolved_metrics": [row.get("key") for row in rows if row.get("key")],
        "ai_mode_id": str(payload.ai_mode_id or "monthly_analysis_v1"),
        "ai_user_prompt": str(payload.ai_user_prompt or "").strip(),
    }
    return ai_payload


def _chat_now_ts() -> float:
    return datetime.utcnow().timestamp()


def _chat_cleanup_sessions(now_ts: Optional[float] = None) -> None:
    now_value = float(now_ts or _chat_now_ts())
    expired: List[str] = []
    for sid, payload in list(_CHAT_SESSION_STORE.items()):
        updated_at = float(payload.get("updated_at") or 0)
        if now_value - updated_at > CHAT_SESSION_TTL_SECONDS:
            expired.append(sid)
    for sid in expired:
        _CHAT_SESSION_STORE.pop(sid, None)


def _chat_get_or_create_session(session_id: Optional[str]) -> str:
    candidate = str(session_id or "").strip()
    sid = candidate if candidate else f"mds-{uuid.uuid4().hex}"
    now_ts = _chat_now_ts()
    with _CHAT_SESSION_LOCK:
        _chat_cleanup_sessions(now_ts)
        payload = _CHAT_SESSION_STORE.get(sid)
        if not payload:
            _CHAT_SESSION_STORE[sid] = {"history": [], "updated_at": now_ts}
        else:
            payload["updated_at"] = now_ts
    return sid


def _chat_get_session_history(session_id: str, history: List[dict], max_turns: int = CHAT_SESSION_MAX_TURNS) -> List[dict]:
    safe_history = history if isinstance(history, list) else []
    with _CHAT_SESSION_LOCK:
        payload = _CHAT_SESSION_STORE.get(session_id) or {}
        session_history = payload.get("history") if isinstance(payload.get("history"), list) else []
    merged: List[dict] = []
    for row in session_history + safe_history:
        if not isinstance(row, dict):
            continue
        role = str(row.get("role") or "").strip()
        content = str(row.get("content") or "").strip()
        if role not in {"user", "assistant"} or not content:
            continue
        merged.append({"role": role, "content": content})
    return merged[-max(1, int(max_turns or CHAT_SESSION_MAX_TURNS)) :]


def _chat_append_session_history(session_id: str, user_message: str, assistant_message: str) -> None:
    user_text = str(user_message or "").strip()
    assistant_text = str(assistant_message or "").strip()
    if not user_text and not assistant_text:
        return
    now_ts = _chat_now_ts()
    with _CHAT_SESSION_LOCK:
        payload = _CHAT_SESSION_STORE.get(session_id)
        if not payload:
            payload = {"history": [], "updated_at": now_ts}
            _CHAT_SESSION_STORE[session_id] = payload
        history = payload.get("history") if isinstance(payload.get("history"), list) else []
        if user_text:
            history.append({"role": "user", "content": user_text})
        if assistant_text:
            history.append({"role": "assistant", "content": assistant_text})
        payload["history"] = history[-CHAT_SESSION_MAX_TURNS:]
        payload["updated_at"] = now_ts


def _chat_use_web_search_tool(message: str) -> bool:
    text = str(message or "")
    keywords = ["联网", "网络", "搜索", "新闻", "政策", "标准", "最新", "外部"]
    return any(word in text for word in keywords)


def _chat_parse_top_n(message: str, default_top_n: int = 12, max_top_n: int = 30) -> int:
    default_value = max(1, min(max_top_n, int(default_top_n or 12)))
    text = str(message or "")
    matched = re.search(r"(?:top|TOP|前)\s*(\d{1,2})", text)
    if not matched:
        return default_value
    return max(1, min(max_top_n, int(matched.group(1))))


def _chat_summarize_rows(rows: List[dict], top_n: int = 8) -> Dict[str, Any]:
    safe_rows = [row for row in rows if isinstance(row, dict)]
    if not safe_rows:
        return {
            "row_count": 0,
            "numeric_metrics": {},
            "group_summary": [],
            "top_rows": [],
            "summary": "未命中可分析的数据行。",
        }

    metric_map: Dict[str, Dict[str, Any]] = {}
    for row in safe_rows:
        for key, value in row.items():
            numeric = _to_optional_float(value)
            if numeric is None:
                continue
            bucket = metric_map.setdefault(key, {"count": 0, "sum": 0.0, "min": numeric, "max": numeric})
            bucket["count"] += 1
            bucket["sum"] += numeric
            bucket["min"] = min(float(bucket["min"]), numeric)
            bucket["max"] = max(float(bucket["max"]), numeric)

    numeric_metrics: Dict[str, Dict[str, float]] = {}
    for key, agg in metric_map.items():
        count = int(agg.get("count") or 0)
        if count <= 0:
            continue
        total = float(agg.get("sum") or 0.0)
        numeric_metrics[key] = {
            "count": count,
            "avg": total / count,
            "min": float(agg.get("min") or 0.0),
            "max": float(agg.get("max") or 0.0),
        }

    value_key = "value" if "value" in numeric_metrics else None
    value_key = value_key or ("yoy_ratio" if "yoy_ratio" in numeric_metrics else None)
    value_key = value_key or ("mom_ratio" if "mom_ratio" in numeric_metrics else None)

    group_summary: List[Dict[str, Any]] = []
    if value_key and any("company" in row for row in safe_rows):
        company_map: Dict[str, Dict[str, float]] = {}
        for row in safe_rows:
            company = str(row.get("company") or "未标注公司")
            numeric = _to_optional_float(row.get(value_key))
            if numeric is None:
                continue
            slot = company_map.setdefault(company, {"sum": 0.0, "count": 0.0})
            slot["sum"] += numeric
            slot["count"] += 1.0
        for company, agg in company_map.items():
            count = float(agg.get("count") or 0.0)
            if count <= 0:
                continue
            group_summary.append(
                {
                    "company": company,
                    "metric": value_key,
                    "avg": float(agg.get("sum") or 0.0) / count,
                    "count": int(count),
                }
            )
        group_summary.sort(key=lambda row: abs(float(row.get("avg") or 0.0)), reverse=True)
        group_summary = group_summary[: max(1, min(10, top_n))]

    top_rows: List[dict] = []
    if value_key:
        sortable_rows = [row for row in safe_rows if _to_optional_float(row.get(value_key)) is not None]
        sortable_rows.sort(key=lambda row: abs(float(_to_optional_float(row.get(value_key)) or 0.0)), reverse=True)
        top_rows = sortable_rows[: max(1, min(10, top_n))]

    key_metrics = [key for key in ["value", "yoy_ratio", "mom_ratio", "plan_ratio"] if key in numeric_metrics]
    metrics_text = "，".join(key_metrics[:4]) if key_metrics else "无核心数值字段"
    summary = f"共 {len(safe_rows)} 行；识别到数值字段 {len(numeric_metrics)} 个（{metrics_text}）。"
    if top_rows and value_key:
        summary += f" 已提取 {len(top_rows)} 条 {value_key} 绝对值最高记录。"

    return {
        "row_count": len(safe_rows),
        "numeric_metrics": numeric_metrics,
        "group_summary": group_summary,
        "top_rows": top_rows,
        "summary": summary,
    }


def _chat_execute_web_search(message: str, limit: int = CHAT_WEB_SEARCH_LIMIT) -> List[dict]:
    query = str(message or "").strip()
    if not query:
        return []

    safe_limit = max(1, min(8, int(limit or CHAT_WEB_SEARCH_LIMIT)))
    params = urlencode(
        {
            "q": query,
            "format": "json",
            "no_redirect": 1,
            "no_html": 1,
            "skip_disambig": 1,
        }
    )
    url = f"https://api.duckduckgo.com/?{params}"
    req = Request(url, headers={"User-Agent": "phoenix-monthly-data-show/1.0"})

    try:
        with urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
        return []
    except Exception:
        return []

    sources: List[dict] = []
    abstract_text = str(payload.get("AbstractText") or "").strip()
    abstract_url = str(payload.get("AbstractURL") or "").strip()
    heading = str(payload.get("Heading") or "").strip() or "摘要"
    if abstract_text and abstract_url:
        sources.append({"title": heading, "url": abstract_url, "snippet": abstract_text})

    def walk_topics(rows: List[Any]) -> None:
        for row in rows:
            if not isinstance(row, dict):
                continue
            if isinstance(row.get("Topics"), list):
                walk_topics(row.get("Topics") or [])
                if len(sources) >= safe_limit:
                    return
            text_value = str(row.get("Text") or "").strip()
            url_value = str(row.get("FirstURL") or "").strip()
            if text_value and url_value:
                title = text_value.split(" - ")[0].strip() or "搜索结果"
                sources.append({"title": title, "url": url_value, "snippet": text_value})
                if len(sources) >= safe_limit:
                    return

    related_topics = payload.get("RelatedTopics") if isinstance(payload.get("RelatedTopics"), list) else []
    walk_topics(related_topics)

    dedup: List[dict] = []
    seen_urls: Set[str] = set()
    for row in sources:
        url_value = str(row.get("url") or "").strip()
        if not url_value or url_value in seen_urls:
            continue
        seen_urls.add(url_value)
        dedup.append(
            {
                "title": str(row.get("title") or "搜索结果").strip(),
                "url": url_value,
                "snippet": str(row.get("snippet") or "").strip(),
            }
        )
        if len(dedup) >= safe_limit:
            break
    return dedup

def _chat_to_month_start_iso(month_text: str) -> Optional[str]:
    matched = re.match(r"^\s*(20\d{2})[-/年](0?[1-9]|1[0-2])\s*$", str(month_text or ""))
    if not matched:
        return None
    year = int(matched.group(1))
    month = int(matched.group(2))
    return date(year, month, 1).isoformat()


def _chat_to_month_end_iso(month_text: str) -> Optional[str]:
    matched = re.match(r"^\s*(20\d{2})[-/年](0?[1-9]|1[0-2])\s*$", str(month_text or ""))
    if not matched:
        return None
    year = int(matched.group(1))
    month = int(matched.group(2))
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, last_day).isoformat()


def _chat_extract_month_tokens(message: str) -> List[str]:
    tokens: List[str] = []
    for year, month in re.findall(r"(20\d{2})\s*[-/年]\s*(0?[1-9]|1[0-2])", str(message or "")):
        token = f"{year}-{str(int(month)).zfill(2)}"
        if token not in tokens:
            tokens.append(token)
    return tokens


def _chat_pick_contains_candidates(message: str, candidates: List[str], max_count: int = 8) -> List[str]:
    text = str(message or "").strip()
    picked: List[str] = []
    for candidate in candidates or []:
        name = str(candidate or "").strip()
        if not name:
            continue
        if name in text and name not in picked:
            picked.append(name)
        if len(picked) >= max(1, max_count):
            break
    return picked


def _chat_build_query_request(payload: MonthlyAiChatRequest) -> QueryRequest:
    base = payload.context.model_copy(deep=True) if payload.context else QueryRequest()
    options_payload = get_monthly_data_show_query_options()

    base.companies = _normalize_text_list(base.companies)
    base.items = _normalize_text_list(base.items)
    base.periods = _normalize_text_list(base.periods) or ["month"]
    base.types = _normalize_text_list(base.types) or ["real"]
    base.limit = max(1, min(500, int(payload.limit or base.limit or 200)))
    base.offset = 0

    month_tokens = _chat_extract_month_tokens(payload.message)
    if month_tokens:
        start_iso = _chat_to_month_start_iso(month_tokens[0])
        end_iso = _chat_to_month_end_iso(month_tokens[1] if len(month_tokens) >= 2 else month_tokens[0])
        base.date_from = start_iso
        base.date_to = end_iso
        base.report_month_from = None
        base.report_month_to = None

    if any(kw in str(payload.message or "") for kw in ("不含北部三家", "剔除北部三家", "不含金州")):
        base.north_three_scope = "exclude"
    scope = _resolve_north_three_scope(base)
    candidate_companies = list(options_payload.companies or [])
    if scope == "exclude":
        candidate_companies = [c for c in candidate_companies if c not in NORTH_THREE_SET]
        base.companies = [c for c in base.companies if c not in NORTH_THREE_SET]

    matched_companies = _chat_pick_contains_candidates(payload.message, candidate_companies, max_count=6)
    if matched_companies:
        base.companies = matched_companies
    if not base.companies:
        base.companies = candidate_companies[: min(3, len(candidate_companies))]

    matched_items = _chat_pick_contains_candidates(payload.message, options_payload.items, max_count=10)
    if matched_items:
        base.items = matched_items
    if not base.items:
        base.items = (options_payload.items or [])[: min(8, len(options_payload.items or []))]

    return base


def _chat_build_history_text(history: List[dict], max_turns: int = 6) -> str:
    turns = history[-max(0, max_turns) :] if isinstance(history, list) else []
    lines: List[str] = []
    for row in turns:
        if not isinstance(row, dict):
            continue
        role = str(row.get("role") or "").strip() or "user"
        content = str(row.get("content") or "").strip()
        if not content:
            continue
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


def _chat_use_comparison_tool(message: str) -> bool:
    text = str(message or "")
    keywords = ["同比", "环比", "计划比", "趋势", "波动", "变化率", "对比"]
    return any(word in text for word in keywords)


def _chat_build_answer_fallback(
    *,
    tool_name: str,
    total_rows: int,
    user_message: str,
    preview_rows: List[dict],
) -> str:
    if not preview_rows:
        return f"已按你的问题执行 {tool_name} 查询，但未命中数据。请尝试缩小或调整时间、口径、指标条件。"
    return (
        f"已按你的问题执行 {tool_name} 查询，共命中 {total_rows} 条。"
        f"当前返回前 {len(preview_rows)} 条预览，可继续追问“按口径汇总”或“只看 TopN 波动”。"
    )


def _chat_generate_answer_by_model(
    *,
    payload: MonthlyAiChatRequest,
    tool_name: str,
    tool_summary: str,
    total_rows: int,
    preview_rows: List[dict],
    history: List[dict],
    query_request: QueryRequest,
    extra_context: str = "",
) -> str:
    prompt = (
        "你是月报数据分析助手。请基于已执行的工具结果，用中文给出简洁、可执行的分析结论。\n"
        "要求：\n"
        "1) 先给结论，再给证据；\n"
        "2) 明确本次查询条件；\n"
        "3) 不编造数据，未命中时直接说明；\n"
        "4) 若使用联网信息，必须在结论后附“来源”清单。\n\n"
        f"用户问题：{str(payload.message or '').strip()}\n"
        f"历史对话：\n{_chat_build_history_text(history)}\n\n"
        f"已执行工具：{tool_name}\n"
        f"工具摘要：{tool_summary}\n"
        f"命中总条数：{total_rows}\n"
        f"查询条件(JSON)：{json.dumps(query_request.model_dump(mode='json'), ensure_ascii=False)}\n"
        f"结果预览(JSON)：{json.dumps(preview_rows, ensure_ascii=False)}\n"
        f"补充信息：{extra_context or '无'}\n"
    )
    return str(ai_runtime.call_model(prompt, retries=2) or "").strip()


def _process_fetched_base_rows(
    raw_mappings: Sequence[Any],
    *,
    companies_selected: List[str],
    fetch_items: List[str],
    need_reaggregate_full: bool,
    aggregate_companies: bool,
    aggregate_months: bool,
    use_report_month_scope: bool,
    has_heating_season_overlap: Optional[bool] = None,
) -> Tuple[List[dict], List[dict], Dict[Tuple[str, str, str, str], Set[str]]]:
    """统一处理原始月度明细：温度过滤 -> 全口径实时重聚 -> 覆盖率统计 -> 跨月/跨口径聚合。"""
    monthly_rows: List[dict] = []
    for row in raw_mappings:
        item = _safe_str(row.get("item"))
        if has_heating_season_overlap is not None and _is_temperature_item_name(item) and not has_heating_season_overlap:
            continue
        raw_val = row.get("value")
        monthly_rows.append(
            {
                "company": _safe_str(row.get("company")),
                "item": item,
                "unit": _safe_str(row.get("unit")),
                "value": _to_float(raw_val) if raw_val is not None else None,
                "date": row.get("date"),
                "period": _safe_str(row.get("period")),
                "type": _safe_str(row.get("type")),
                "report_month": row.get("report_month"),
                "operation_time": row.get("operation_time"),
            }
        )
    if has_heating_season_overlap is None:
        monthly_rows = _filter_temperature_rows_by_heating_season(monthly_rows)

    if need_reaggregate_full:
        monthly_rows = _synthesize_full_scope_monthly_rows(
            monthly_rows,
            target_base_items=fetch_items,
            use_report_month_scope=use_report_month_scope,
        )
    elif FULL_SCOPE_COMPANY in companies_selected and (set(fetch_items) & FULL_SCOPE_RELATED_PARTY_ITEMS):
        monthly_rows = _attach_full_scope_related_party_rows(
            monthly_rows,
            target_items=sorted(set(fetch_items) & FULL_SCOPE_RELATED_PARTY_ITEMS),
            use_report_month_scope=use_report_month_scope,
        )

    selected_set = set(companies_selected)
    selected_monthly = [r for r in monthly_rows if _safe_str(r.get("company")) in selected_set]

    month_coverage: Dict[Tuple[str, str, str, str], Set[str]] = {}
    for row in selected_monthly:
        row_date = row.get("date")
        if row_date is None:
            continue
        target_company = "聚合口径" if aggregate_companies else _safe_str(row.get("company"))
        cov_key = (
            target_company,
            _safe_str(row.get("item")),
            _safe_str(row.get("period")),
            _safe_str(row.get("type")),
        )
        month_coverage.setdefault(cov_key, set()).add(_month_start(row_date).isoformat())

    companion_rows = _aggregate_rows_across_months(monthly_rows, aggregate_months=aggregate_months)
    selected_agg_rows = _aggregate_rows_across_months(selected_monthly, aggregate_months=aggregate_months)

    if aggregate_companies:
        merged_map: Dict[Tuple[str, str, Any, str, str, Any], dict] = {}
        for row in selected_agg_rows:
            rmonth = row.get("report_month") if use_report_month_scope else None
            mkey = (
                _safe_str(row.get("item")),
                _safe_str(row.get("unit")),
                row.get("date"),
                _safe_str(row.get("period")),
                _safe_str(row.get("type")),
                rmonth,
            )
            val = row.get("value")
            if mkey not in merged_map:
                merged_map[mkey] = {
                    "company": "聚合口径",
                    "item": row.get("item"),
                    "unit": row.get("unit"),
                    "value": _to_float(val) if val is not None else None,
                    "date": row.get("date"),
                    "period": row.get("period"),
                    "type": row.get("type"),
                    "report_month": rmonth,
                    "operation_time": row.get("operation_time"),
                }
            elif val is not None:
                curr_val = merged_map[mkey]["value"]
                merged_map[mkey]["value"] = _to_float(curr_val) + _to_float(val)
                if row.get("operation_time") is not None:
                    prev_op = merged_map[mkey]["operation_time"]
                    merged_map[mkey]["operation_time"] = max(prev_op, row.get("operation_time")) if prev_op else row.get("operation_time")
        output_scope_rows = list(merged_map.values())
    else:
        output_scope_rows = selected_agg_rows

    def _serialize_dates(rows_list: List[dict]) -> List[dict]:
        serialized: List[dict] = []
        for row in rows_list:
            copy_row = dict(row)
            dt_val = copy_row.get("date")
            rm_val = copy_row.get("report_month")
            op_val = copy_row.get("operation_time")
            copy_row["date"] = dt_val.isoformat() if hasattr(dt_val, "isoformat") else dt_val
            copy_row["report_month"] = rm_val.isoformat() if hasattr(rm_val, "isoformat") else rm_val
            copy_row["operation_time"] = op_val.isoformat() if hasattr(op_val, "isoformat") else op_val
            serialized.append(copy_row)
        return serialized

    return _serialize_dates(output_scope_rows), _serialize_dates(companion_rows), month_coverage


def _build_companion_metrics_lookup(
    companion_rows: List[dict],
) -> Dict[Tuple[str, str], Dict[str, Dict[str, float]]]:
    lookup: Dict[Tuple[str, str], Dict[str, Dict[str, float]]] = {}
    for row in companion_rows:
        win_key = (_safe_str(row.get("period")), _safe_str(row.get("type")))
        comp_name = _safe_str(row.get("company"))
        item_name = _safe_str(row.get("item"))
        if not comp_name or not item_name:
            continue
        comp_metrics = lookup.setdefault(win_key, {}).setdefault(comp_name, {})
        comp_metrics[item_name] = _to_float(comp_metrics.get(item_name)) + _to_float(row.get("value"))
    return lookup


def _fetch_compare_map(
    session,
    request: QueryRequest,
    start_date: date,
    end_date: date,
) -> Tuple[dict, Set[str]]:
    scope = _resolve_north_three_scope(request)
    exclude_eb_yjy = _resolve_exclude_eb_yjy_for_heating_power_rate(request)
    companies = _resolve_effective_companies(request)
    items = _normalize_text_list(request.items)
    periods = _normalize_text_list(request.periods)
    types = _normalize_text_list(request.types)
    aggregate_companies = bool(request.aggregate_companies)
    include_avg_temp = AVERAGE_TEMPERATURE_ITEM in items
    has_heating_season_overlap = bool(_iter_heating_season_segments(start_date, end_date))
    selected_calc_items = [x for x in items if x in CALCULATED_ITEM_SET]
    selected_base_items = [x for x in items if x not in CALCULATED_ITEM_SET and x != AVERAGE_TEMPERATURE_ITEM]
    required_base_items = _collect_required_base_items(selected_calc_items)
    query_base_items = sorted(set(selected_base_items + required_base_items))
    fetch_companies, fetch_items, need_reaggregate_full = _expand_fetch_companies_and_items(
        companies_selected=companies,
        selected_calc_items=selected_calc_items,
        query_base_items=query_base_items,
        north_three_scope=scope,
        exclude_eb_yjy_for_heating_power_rate=exclude_eb_yjy,
    )

    result_map: dict = {}
    complete_keys: Set[str] = set()
    base_rows: List[dict] = []
    companion_rows: List[dict] = []
    expected_month_dates = _iter_month_starts(start_date, end_date)
    expected_month_keys = {month.isoformat() for month in expected_month_dates}
    if companies and periods and types and fetch_companies and fetch_items:
        where_parts: List[str] = []
        params = {
            "companies": fetch_companies,
            "items": fetch_items,
            "periods": periods,
            "types": types,
        }
        bind_params = [
            bindparam("companies", expanding=True),
            bindparam("items", expanding=True),
            bindparam("periods", expanding=True),
            bindparam("types", expanding=True),
        ]
        _append_current_date_condition(
            where_parts,
            params,
            bind_params,
            request,
            start_date,
            end_date,
            types,
            prefix="compare_date",
        )
        where_parts.append("company IN :companies")
        where_parts.append("item IN :items")
        where_parts.append("period IN :periods")
        where_parts.append("type IN :types")
        where_sql = " AND ".join(where_parts)
        stmt = text(
            f"""
            SELECT
                company,
                item,
                unit,
                value,
                date,
                period,
                type,
                report_month,
                operation_time
            FROM monthly_data_show
            WHERE {where_sql}
            """
        ).bindparams(*bind_params)
        raw_rows = session.execute(stmt, params).mappings().all()

        base_rows, companion_rows, month_coverage = _process_fetched_base_rows(
            raw_rows,
            companies_selected=companies,
            fetch_items=fetch_items,
            need_reaggregate_full=need_reaggregate_full,
            aggregate_companies=aggregate_companies,
            aggregate_months=True,
            use_report_month_scope=False,
            has_heating_season_overlap=has_heating_season_overlap,
        )

        selected_base_set = set(selected_base_items)
        for base_row in base_rows:
            if base_row["item"] in selected_base_set:
                key = f"{base_row['company']}|{base_row['item']}|{base_row['period']}|{base_row['type']}|{base_row['unit']}"
                result_map[key] = dict(base_row)

        for key, base_row in result_map.items():
            coverage_key = (
                str(base_row.get("company") or ""),
                str(base_row.get("item") or ""),
                str(base_row.get("period") or ""),
                str(base_row.get("type") or ""),
            )
            if expected_month_keys.issubset(month_coverage.get(coverage_key, set())):
                complete_keys.add(key)

    if selected_calc_items and base_rows:
        day_count = (end_date - start_date).days + 1
        if day_count <= 0:
            day_count = 0
        companion_lookup = _build_companion_metrics_lookup(companion_rows)
        grouped_metrics: Dict[Tuple[str, str, str], Dict[str, float]] = {}
        for row in base_rows:
            group_key = (_safe_str(row.get("company")), _safe_str(row.get("period")), _safe_str(row.get("type")))
            metrics = grouped_metrics.setdefault(group_key, {})
            item = _safe_str(row.get("item"))
            metrics[item] = _to_float(metrics.get(item)) + _to_float(row.get("value"))
        for group_key, metrics in grouped_metrics.items():
            company, period, type_value = group_key
            calc_values = _compute_calculated_two_pass(
                metric_values=metrics,
                selected_calc_items=selected_calc_items,
                day_count=day_count,
                company_name=company,
                company_metrics_lookup=companion_lookup.get((period, type_value)),
                north_three_scope=scope,
                exclude_eb_yjy_for_heating_power_rate=exclude_eb_yjy,
            )
            for indicator in selected_calc_items:
                company_scope = CALCULATED_ITEM_COMPANY_MAP.get(indicator) or {"all"}
                if "all" not in company_scope and company not in company_scope:
                    continue
                calc_value = _to_float(calc_values.get(indicator))
                key = f"{company}|{indicator}|{period}|{type_value}|{CALCULATED_ITEM_UNITS.get(indicator, '')}"
                result_map[key] = {
                    "company": company,
                    "item": indicator,
                    "period": period,
                    "type": type_value,
                    "unit": CALCULATED_ITEM_UNITS.get(indicator, ""),
                    "value": calc_value,
                }
                # 计算指标缺失依赖时，公式求值阶段会按 0 处理；这里不再额外卡完整覆盖，
                # 避免出现“当前值已算出，但同比/计划值被判空”的不一致。
                complete_keys.add(key)

    if include_avg_temp and companies and ("month" in {x.lower() for x in periods}) and ("real" in {x.lower() for x in types}):
        avg_value = _compute_average_temperature_value(session, start_date, end_date)
        if avg_value is not None:
            key = f"{AVERAGE_TEMPERATURE_COMPANY}|{AVERAGE_TEMPERATURE_ITEM}|month|real|{AVERAGE_TEMPERATURE_UNIT}"
            result_map[key] = {
                "company": AVERAGE_TEMPERATURE_COMPANY,
                "item": AVERAGE_TEMPERATURE_ITEM,
                "period": "month",
                "type": "real",
                "unit": AVERAGE_TEMPERATURE_UNIT,
                "value": avg_value,
            }
            complete_keys.add(key)

    return result_map, complete_keys


def _fetch_plan_value_map(
    session,
    request: QueryRequest,
    start_date: date,
    end_date: date,
) -> Tuple[Dict[Tuple[str, str, str, str], Optional[float]], Set[Tuple[str, str, str, str]]]:
    scope = _resolve_north_three_scope(request)
    exclude_eb_yjy = _resolve_exclude_eb_yjy_for_heating_power_rate(request)
    companies = _resolve_effective_companies(request)
    items = _normalize_text_list(request.items)
    periods = _normalize_text_list(request.periods)
    aggregate_companies = bool(request.aggregate_companies)
    selected_calc_items = [x for x in items if x in CALCULATED_ITEM_SET]
    selected_base_items = [x for x in items if x not in CALCULATED_ITEM_SET and x != AVERAGE_TEMPERATURE_ITEM]
    required_base_items = _collect_required_base_items(selected_calc_items)
    query_base_items = sorted(set(selected_base_items + required_base_items))
    fetch_companies, fetch_items, need_reaggregate_full = _expand_fetch_companies_and_items(
        companies_selected=companies,
        selected_calc_items=selected_calc_items,
        query_base_items=query_base_items,
        north_three_scope=scope,
        exclude_eb_yjy_for_heating_power_rate=exclude_eb_yjy,
    )

    result_map: Dict[Tuple[str, str, str, str], Optional[float]] = {}
    complete_keys: Set[Tuple[str, str, str, str]] = set()
    base_rows: List[dict] = []
    companion_rows: List[dict] = []
    expected_month_keys = {month.isoformat() for month in _iter_month_starts(start_date, end_date)}
    if companies and periods and fetch_companies and fetch_items:
        where_sql = "date BETWEEN :date_from AND :date_to AND company IN :companies AND item IN :items AND period IN :periods AND type = 'plan'"
        params = {
            "date_from": start_date,
            "date_to": end_date,
            "companies": fetch_companies,
            "items": fetch_items,
            "periods": periods,
        }
        stmt = text(
            f"""
            SELECT
                company,
                item,
                unit,
                value,
                date,
                period,
                type,
                report_month,
                operation_time
            FROM monthly_data_show
            WHERE {where_sql}
            """
        ).bindparams(
            bindparam("companies", expanding=True),
            bindparam("items", expanding=True),
            bindparam("periods", expanding=True),
        )
        raw_rows = session.execute(stmt, params).mappings().all()
        base_rows, companion_rows, month_coverage = _process_fetched_base_rows(
            raw_rows,
            companies_selected=companies,
            fetch_items=fetch_items,
            need_reaggregate_full=need_reaggregate_full,
            aggregate_companies=aggregate_companies,
            aggregate_months=True,
            use_report_month_scope=False,
        )

        selected_base_set = set(selected_base_items)
        for base_row in base_rows:
            if base_row["item"] in selected_base_set:
                result_map[(base_row["company"], base_row["item"], base_row["period"], base_row["unit"])] = base_row["value"]

        for key in list(result_map.keys()):
            company, item, period, _unit = key
            if expected_month_keys.issubset(month_coverage.get((company, item, period, "plan"), set())):
                complete_keys.add(key)

    if selected_calc_items and base_rows:
        day_count = (end_date - start_date).days + 1
        if day_count <= 0:
            day_count = 0
        companion_lookup = _build_companion_metrics_lookup(companion_rows)
        grouped_metrics: Dict[Tuple[str, str], Dict[str, float]] = {}
        for row in base_rows:
            group_key = (_safe_str(row.get("company")), _safe_str(row.get("period")))
            metrics = grouped_metrics.setdefault(group_key, {})
            item = _safe_str(row.get("item"))
            metrics[item] = _to_float(metrics.get(item)) + _to_float(row.get("value"))
        for (company, period), metrics in grouped_metrics.items():
            calc_values = _compute_calculated_two_pass(
                metric_values=metrics,
                selected_calc_items=selected_calc_items,
                day_count=day_count,
                company_name=company,
                company_metrics_lookup=companion_lookup.get((period, "plan")),
                north_three_scope=scope,
                exclude_eb_yjy_for_heating_power_rate=exclude_eb_yjy,
            )
            for indicator in selected_calc_items:
                company_scope = CALCULATED_ITEM_COMPANY_MAP.get(indicator) or {"all"}
                if "all" not in company_scope and company not in company_scope:
                    continue
                unit = CALCULATED_ITEM_UNITS.get(indicator, "")
                result_key = (company, indicator, period, unit)
                result_map[result_key] = _to_float(calc_values.get(indicator))
                # 计划口径下的计算指标与查询/同比保持一致：只要能按现有依赖算出值，就允许返回。
                complete_keys.add(result_key)
    return result_map, complete_keys


def _should_include_annual_plan_comparison(request: QueryRequest, start_date: date, end_date: date) -> bool:
    periods = {str(x or "").strip().lower() for x in (request.periods or [])}
    types = {str(x or "").strip().lower() for x in (request.types or [])}
    return start_date.year == end_date.year and "month" in periods and "real" in types


def _format_annual_plan_window_label(target_year: int) -> str:
    return f"{target_year}年年计划"


def _fetch_annual_plan_value_map(
    session,
    request: QueryRequest,
    target_year: int,
) -> Tuple[Dict[Tuple[str, str, str], Optional[float]], Set[Tuple[str, str, str]]]:
    scope = _resolve_north_three_scope(request)
    exclude_eb_yjy = _resolve_exclude_eb_yjy_for_heating_power_rate(request)
    companies = _resolve_effective_companies(request)
    items = _normalize_text_list(request.items)
    aggregate_companies = bool(request.aggregate_companies)
    selected_calc_items = [x for x in items if x in CALCULATED_ITEM_SET]
    selected_base_items = [x for x in items if x not in CALCULATED_ITEM_SET and x != AVERAGE_TEMPERATURE_ITEM]
    required_base_items = _collect_required_base_items(selected_calc_items)
    query_base_items = sorted(set(selected_base_items + required_base_items))
    fetch_companies, fetch_items, need_reaggregate_full = _expand_fetch_companies_and_items(
        companies_selected=companies,
        selected_calc_items=selected_calc_items,
        query_base_items=query_base_items,
        north_three_scope=scope,
        exclude_eb_yjy_for_heating_power_rate=exclude_eb_yjy,
    )

    result_map: Dict[Tuple[str, str, str], Optional[float]] = {}
    complete_keys: Set[Tuple[str, str, str]] = set()
    base_rows: List[dict] = []
    companion_rows: List[dict] = []
    plan_date = date(target_year, 1, 1)

    if companies and fetch_companies and fetch_items:
        stmt = text(
            """
            SELECT
                company,
                item,
                unit,
                value,
                date,
                period,
                type,
                report_month,
                operation_time
            FROM monthly_data_show
            WHERE date = :plan_date
              AND company IN :companies
              AND item IN :items
              AND period = 'year'
              AND type = 'plan'
            """
        ).bindparams(
            bindparam("companies", expanding=True),
            bindparam("items", expanding=True),
        )
        raw_rows = session.execute(
            stmt,
            {
                "plan_date": plan_date,
                "companies": fetch_companies,
                "items": fetch_items,
            },
        ).mappings().all()
        base_rows, companion_rows, _cov = _process_fetched_base_rows(
            raw_rows,
            companies_selected=companies,
            fetch_items=fetch_items,
            need_reaggregate_full=need_reaggregate_full,
            aggregate_companies=aggregate_companies,
            aggregate_months=True,
            use_report_month_scope=False,
        )
        selected_base_set = set(selected_base_items)
        for row in base_rows:
            if row["item"] in selected_base_set:
                result_key = (row["company"], row["item"], row["unit"])
                result_map[result_key] = row["value"]
                complete_keys.add(result_key)

    if selected_calc_items and base_rows:
        companion_lookup = _build_companion_metrics_lookup(companion_rows)
        grouped_metrics: Dict[str, Dict[str, float]] = {}
        for row in base_rows:
            company = _safe_str(row.get("company"))
            metrics = grouped_metrics.setdefault(company, {})
            item = _safe_str(row.get("item"))
            metrics[item] = _to_float(metrics.get(item)) + _to_float(row.get("value"))
        annual_day_count = 366 if calendar.isleap(target_year) else 365
        for company, metrics in grouped_metrics.items():
            calc_values = _compute_calculated_two_pass(
                metric_values=metrics,
                selected_calc_items=selected_calc_items,
                day_count=annual_day_count,
                company_name=company,
                company_metrics_lookup=companion_lookup.get(("year", "plan")),
                north_three_scope=scope,
                exclude_eb_yjy_for_heating_power_rate=exclude_eb_yjy,
            )
            for indicator in selected_calc_items:
                company_scope = CALCULATED_ITEM_COMPANY_MAP.get(indicator) or {"all"}
                if "all" not in company_scope and company not in company_scope:
                    continue
                unit = CALCULATED_ITEM_UNITS.get(indicator, "")
                result_key = (company, indicator, unit)
                result_map[result_key] = _to_float(calc_values.get(indicator))
                complete_keys.add(result_key)

    return result_map, complete_keys


def _build_temperature_comparison_payload(
    session,
    current_start: date,
    current_end: date,
    yoy_start: date,
    yoy_end: date,
) -> TemperatureComparisonPayload:
    current_stmt = text(
        """
        SELECT date, aver_temp
        FROM calc_temperature_data
        WHERE date BETWEEN :date_from AND :date_to
        ORDER BY date
        """
    )
    yoy_stmt = text(
        """
        SELECT date, aver_temp
        FROM calc_temperature_data
        WHERE date BETWEEN :date_from AND :date_to
        ORDER BY date
        """
    )
    current_rows = session.execute(
        current_stmt,
        {"date_from": current_start, "date_to": current_end},
    ).mappings().all()
    yoy_rows = session.execute(
        yoy_stmt,
        {"date_from": yoy_start, "date_to": yoy_end},
    ).mappings().all()

    current_map: Dict[date, Optional[float]] = {}
    yoy_map: Dict[date, Optional[float]] = {}
    for row in current_rows:
        dt = row.get("date")
        if isinstance(dt, date) and _is_heating_season_date(dt):
            current_map[dt] = _to_optional_float(row.get("aver_temp"))
    for row in yoy_rows:
        dt = row.get("date")
        if isinstance(dt, date) and _is_heating_season_date(dt):
            yoy_map[dt] = _to_optional_float(row.get("aver_temp"))

    rows: List[TemperatureDailyComparisonRow] = []
    cursor = current_start
    current_values: List[float] = []
    yoy_values: List[float] = []
    while cursor <= current_end:
        if not _is_heating_season_date(cursor):
            cursor += timedelta(days=1)
            continue
        current_temp = current_map.get(cursor)
        yoy_date = _shift_year_safe(cursor, -1)
        yoy_temp = yoy_map.get(yoy_date)
        yoy_diff = None
        if current_temp is not None and yoy_temp is not None:
            yoy_diff = current_temp - yoy_temp
        yoy_rate = _calc_rate(current_temp, yoy_temp)
        if current_temp is not None:
            current_values.append(current_temp)
        if yoy_temp is not None:
            yoy_values.append(yoy_temp)
        rows.append(
            TemperatureDailyComparisonRow(
                current_date=cursor.isoformat(),
                current_temp=current_temp,
                yoy_date=yoy_date.isoformat(),
                yoy_temp=yoy_temp,
                yoy_diff=yoy_diff,
                yoy_rate=yoy_rate,
            )
        )
        cursor += timedelta(days=1)

    current_avg = sum(current_values) / len(current_values) if current_values else None
    yoy_avg = sum(yoy_values) / len(yoy_values) if yoy_values else None
    avg_diff = None
    if current_avg is not None and yoy_avg is not None:
        avg_diff = current_avg - yoy_avg
    summary = TemperatureComparisonSummary(
        current_avg_temp=current_avg,
        yoy_avg_temp=yoy_avg,
        yoy_avg_diff=avg_diff,
        yoy_avg_rate=_calc_rate(current_avg, yoy_avg),
    )
    return TemperatureComparisonPayload(rows=rows, summary=summary)


def _build_average_temperature_rows(
    session,
    request: QueryRequest,
    companies_selected: List[str],
    aggregate_companies: bool,
    aggregate_months: bool,
) -> List[dict]:
    items_selected = _normalize_text_list(request.items)
    periods_selected = {x.lower() for x in _normalize_text_list(request.periods)}
    types_selected = {x.lower() for x in _normalize_text_list(request.types)}
    if AVERAGE_TEMPERATURE_ITEM not in items_selected:
        return []
    if "month" not in periods_selected or "real" not in types_selected:
        return []
    if not companies_selected:
        return []

    range_start, range_end = _pick_temperature_date_range(request)
    if range_start is None or range_end is None:
        return []
    if range_start > range_end:
        return []
    if not _iter_heating_season_segments(range_start, range_end):
        return []

    target_companies = [AVERAGE_TEMPERATURE_COMPANY]
    rows: List[dict] = []

    if aggregate_months:
        value = _compute_average_temperature_value(session, range_start, range_end)
        if value is None:
            return []
        for company in target_companies:
            rows.append(
                {
                    "company": company,
                    "item": AVERAGE_TEMPERATURE_ITEM,
                    "unit": AVERAGE_TEMPERATURE_UNIT,
                    "value": value,
                    "date": None,
                    "period": "month",
                    "type": "real",
                    "report_month": None,
                    "operation_time": None,
                }
            )
        return rows

    month_starts = _iter_month_starts(range_start, range_end)
    for month_start in month_starts:
        month_end_date = date(
            month_start.year,
            month_start.month,
            calendar.monthrange(month_start.year, month_start.month)[1],
        )
        actual_start = max(range_start, month_start)
        actual_end = min(range_end, month_end_date)
        if actual_start > actual_end:
            continue
        value = _compute_average_temperature_value(session, actual_start, actual_end)
        if value is None:
            continue
        for company in target_companies:
            rows.append(
                {
                    "company": company,
                    "item": AVERAGE_TEMPERATURE_ITEM,
                    "unit": AVERAGE_TEMPERATURE_UNIT,
                    "value": value,
                    "date": month_start.isoformat(),
                    "period": "month",
                    "type": "real",
                    "report_month": month_start.isoformat(),
                    "operation_time": None,
                }
            )
    return rows


@router.get("/monthly-data-show/ping", summary="monthly_data_show 连通性检查")
def ping_monthly_data_show():
    return {"ok": True, "project_key": PROJECT_KEY, "message": "monthly_data_show ready"}


@router.post("/monthly-data-show/inspect", response_model=InspectResponse, summary="上传文件并读取可选口径与字段")
async def inspect_monthly_data_show_file(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=422, detail="文件名为空")
    _ensure_allowed_excel_file(file.filename)
    content = await file.read()
    if not content:
        raise HTTPException(status_code=422, detail="上传文件为空")
    try:
        companies = get_company_options(content)
        inferred_year, inferred_month = parse_report_period_from_filename(file.filename)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"解析文件失败：{exc}") from exc
    return InspectResponse(
        ok=True,
        project_key=PROJECT_KEY,
        companies=companies,
        blocked_companies=sorted(BLOCKED_COMPANIES),
        fields=list(ALLOWED_FIELDS),
        default_selected_fields=list(ALLOWED_FIELDS),
        source_columns=list(DEFAULT_SOURCE_COLUMNS),
        default_selected_source_columns=list(DEFAULT_SOURCE_COLUMNS),
        inferred_report_year=inferred_year,
        inferred_report_month=inferred_month,
        inferred_report_month_date=f"{inferred_year}-{inferred_month:02d}-01",
        constants_enabled_default=True,
        constant_rules=get_default_constant_rules(),
        extraction_rules=get_extraction_rule_options(),
    )


@router.post("/monthly-data-show/extract-csv", summary="按口径与字段提取并下载 CSV")
async def extract_monthly_data_show_csv(
    file: UploadFile = File(...),
    companies: List[str] = Form(default=[]),
    fields: List[str] = Form(default=[]),
    source_columns: List[str] = Form(default=[]),
    extraction_rule_ids: List[str] = Form(default=[]),
    report_year: Optional[int] = Form(default=None),
    report_month: Optional[int] = Form(default=None),
    constants_enabled: bool = Form(default=False),
    constant_rules_json: str = Form(default="[]"),
    session: Optional[AuthSession] = Depends(get_current_session_optional),
):
    _ensure_can_extract_xlsx(session)
    if not file.filename:
        raise HTTPException(status_code=422, detail="文件名为空")
    _ensure_allowed_excel_file(file.filename)
    content = await file.read()
    if not content:
        raise HTTPException(status_code=422, detail="上传文件为空")

    try:
        parsed_rules = json.loads(constant_rules_json or "[]")
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail=f"常量配置格式错误：{exc}") from exc

    normalized_rules = normalize_constant_rules(parsed_rules if isinstance(parsed_rules, list) else [])
    if report_year is not None and (report_year < 2000 or report_year > 2099):
        raise HTTPException(status_code=422, detail="report_year 必须在 2000-2099 之间")
    if report_month is not None and (report_month < 1 or report_month > 12):
        raise HTTPException(status_code=422, detail="report_month 必须在 1-12 之间")

    try:
        extracted_rows, stats = extract_rows(
            file_bytes=content,
            filename=file.filename,
            selected_companies=companies or None,
            selected_source_columns=source_columns or None,
            selected_rule_ids=extraction_rule_ids or None,
            constants_enabled=bool(constants_enabled),
            constant_rules=normalized_rules,
            report_year=report_year,
            report_month=report_month,
        )
        csv_rows = filter_fields(extracted_rows, fields)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"提取 CSV 失败：{exc}") from exc

    if not csv_rows:
        raise HTTPException(status_code=422, detail="未提取到数据，请检查所选口径与文件内容")

    selected_fields = [field for field in ALLOWED_FIELDS if field in set(fields)] or list(ALLOWED_FIELDS)
    selected_fields.extend([field for field in EXTRA_EXPORT_FIELDS if field not in selected_fields])
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    with tempfile.NamedTemporaryFile(prefix="monthly_data_show_", suffix=".csv", delete=False, mode="w", encoding="utf-8-sig", newline="") as tmp:
        writer = csv.DictWriter(tmp, fieldnames=selected_fields)
        writer.writeheader()
        writer.writerows(csv_rows)
        csv_path = tmp.name

    download_name = f"monthly_data_show_extract_{timestamp}.csv"
    semi_count = int((stats or {}).get("semi_calculated_completed") or 0)
    jinpu_count = int((stats or {}).get("jinpu_heating_area_adjusted") or 0)
    total_rows = int((stats or {}).get("total_rows") or len(extracted_rows))
    item_exclude_hits = int((stats or {}).get("item_exclude_hits") or 0)
    item_rename_hits = int((stats or {}).get("item_rename_hits") or 0)
    constants_injected = int((stats or {}).get("constants_injected") or 0)
    return FileResponse(
        path=csv_path,
        media_type="text/csv; charset=utf-8",
        filename=download_name,
        headers={
            "X-Monthly-Semi-Calculated-Completed": str(semi_count),
            "X-Monthly-Jinpu-Heating-Area-Adjusted": str(jinpu_count),
            "X-Monthly-Item-Exclude-Hits": str(item_exclude_hits),
            "X-Monthly-Item-Rename-Hits": str(item_rename_hits),
            "X-Monthly-Constants-Injected": str(constants_injected),
            "X-Monthly-Extracted-Total-Rows": str(total_rows),
            "Access-Control-Expose-Headers": (
                "Content-Disposition, "
                "X-Monthly-Semi-Calculated-Completed, "
                "X-Monthly-Jinpu-Heating-Area-Adjusted, "
                "X-Monthly-Item-Exclude-Hits, "
                "X-Monthly-Item-Rename-Hits, "
                "X-Monthly-Constants-Injected, "
                "X-Monthly-Extracted-Total-Rows"
            ),
        },
        background=BackgroundTask(_cleanup_file, csv_path),
    )


@router.post("/monthly-data-show/import-csv", response_model=ImportCsvResponse, summary="上传 CSV 并写入 monthly_data_show")
async def import_monthly_data_show_csv(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=422, detail="文件名为空")
    suffix = Path(str(file.filename)).suffix.lower()
    if suffix != ".csv":
        raise HTTPException(status_code=422, detail="仅支持 .csv 文件")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=422, detail="上传文件为空")

    rows, null_value_rows = _parse_import_csv_rows(content)
    if not rows:
        raise HTTPException(status_code=422, detail="CSV 无有效数据行")

    upsert_sql = text(
        """
        INSERT INTO monthly_data_show (
            company, item, unit, value, date, period, type, report_month
        ) VALUES (
            :company, :item, :unit, :value, :date, :period, :type, :report_month
        )
        ON CONFLICT (company, item, date, period, type)
        DO UPDATE SET
            unit = EXCLUDED.unit,
            value = EXCLUDED.value,
            report_month = EXCLUDED.report_month,
            operation_time = CURRENT_TIMESTAMP
        RETURNING (xmax = 0) AS inserted
        """
    )
    inserted_rows = 0
    updated_rows = 0
    try:
        with SessionLocal() as session:
            # 注意：部分驱动/批量执行场景下，executemany + RETURNING 结果集不可直接 fetchall。
            # 这里改为逐行执行，确保入库稳定且可统计新增/更新。
            for payload in rows:
                flag = session.execute(upsert_sql, payload).scalar_one_or_none()
                if bool(flag):
                    inserted_rows += 1
                else:
                    updated_rows += 1
            session.commit()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"CSV 入库失败：{exc}") from exc

    return ImportCsvResponse(
        ok=True,
        project_key=PROJECT_KEY,
        imported_rows=len(rows),
        null_value_rows=null_value_rows,
        inserted_rows=inserted_rows,
        updated_rows=updated_rows,
    )


@router.get("/monthly-data-show/query-options", response_model=QueryOptionsResponse, summary="月报查询筛选项")
def get_monthly_data_show_query_options():
    try:
        _refresh_indicator_runtime()
    except Exception:
        # 指标配置读取异常时降级为默认空配置，避免阻断页面初始化。
        pass
    sql = text(
        """
        SELECT
            ARRAY(SELECT DISTINCT company FROM monthly_data_show ORDER BY company) AS companies,
            ARRAY(
                SELECT item
                FROM monthly_data_show
                GROUP BY item
                ORDER BY MIN(id)
            ) AS items,
            ARRAY(SELECT DISTINCT period FROM monthly_data_show ORDER BY period) AS periods,
            ARRAY(SELECT DISTINCT type FROM monthly_data_show ORDER BY type) AS types
        """
    )
    row: Dict[str, Any] = {}
    try:
        with SessionLocal() as session:
            row = session.execute(sql).mappings().first() or {}
    except Exception:
        # 数据库异常时返回空筛选项，让前端页面可进入并继续排障。
        row = {}

    companies = [str(x) for x in (row.get("companies") or []) if str(x).strip()]

    items_from_db = [str(x) for x in (row.get("items") or []) if str(x).strip()]
    try:
        items = order_items_by_config(items_from_db, INDICATOR_RUNTIME_CFG)
    except Exception:
        items = list(items_from_db)
    for calc_name in INDICATOR_RUNTIME_CFG.get("calculated_item_names") or []:
        text_name = str(calc_name or "").strip()
        if text_name and text_name not in items:
            items.append(text_name)
    if AVERAGE_TEMPERATURE_ITEM not in items:
        items.append(AVERAGE_TEMPERATURE_ITEM)

    try:
        ai_flags = _safe_read_ai_settings()
    except Exception:
        ai_flags = {"show_chat_bubble": True}
    return QueryOptionsResponse(
        ok=True,
        project_key=PROJECT_KEY,
        companies=companies,
        items=items,
        periods=[str(x) for x in (row.get("periods") or []) if str(x).strip()],
        types=[str(x) for x in (row.get("types") or []) if str(x).strip()],
        indicator_config=build_indicator_config_payload(INDICATOR_RUNTIME_CFG),
        ai_chat_flags={"show_chat_bubble": bool(ai_flags.get("show_chat_bubble", True))},
    )


def _resolve_penetration_cycles(
    session,
    start_date: date,
    end_date: date,
) -> List[Tuple[date, date, str]]:
    stmt = text(
        """
        SELECT DISTINCT
            EXTRACT(YEAR FROM date)::int AS y,
            EXTRACT(MONTH FROM date)::int AS m
        FROM monthly_data_show
        WHERE period = 'month' AND type = 'real' AND date IS NOT NULL
        """
    )
    rows = session.execute(stmt).fetchall()
    available_year_months = {(r[0], r[1]) for r in rows}

    is_single_month = (start_date.year == end_date.year and start_date.month == end_date.month)
    month_count = (end_date.year - start_date.year) * 12 + (end_date.month - start_date.month) + 1
    if month_count <= 0:
        return []

    valid_cycles: List[Tuple[date, date, str]] = []
    MAX_LOOKBACK_YEARS = 30

    for k in range(MAX_LOOKBACK_YEARS):
        cycle_months: List[Tuple[int, int]] = []
        for i in range(month_count):
            y = start_date.year + (start_date.month - 1 + i) // 12 - k
            m = (start_date.month - 1 + i) % 12 + 1
            cycle_months.append((y, m))

        if all(cm in available_year_months for cm in cycle_months):
            first_y, first_m = cycle_months[0]
            last_y, last_m = cycle_months[-1]
            c_start = date(first_y, first_m, 1)
            c_end_day = calendar.monthrange(last_y, last_m)[1]
            c_end = date(last_y, last_m, c_end_day)

            if is_single_month:
                label = f"{first_y}-{str(first_m).zfill(2)}-01"
            else:
                label = f"{first_y}-{str(first_m).zfill(2)} ~ {last_y}-{str(last_m).zfill(2)}"

            valid_cycles.append((c_start, c_end, label))
        else:
            break

    return valid_cycles


def _fetch_cycle_query_rows(
    session,
    request: QueryRequest,
    cycle_label: Optional[str],
    aggregate_months: bool,
    aggregate_companies: bool,
    companies_selected: List[str],
    items_selected: List[str],
    selected_calc_items: List[str],
    selected_base_items: List[str],
    query_base_items: List[str],
    include_average_temperature: bool,
) -> List[dict]:
    scope = _resolve_north_three_scope(request)
    exclude_eb_yjy = _resolve_exclude_eb_yjy_for_heating_power_rate(request)
    fetch_companies, fetch_items, need_reaggregate_full = _expand_fetch_companies_and_items(
        companies_selected=companies_selected,
        selected_calc_items=selected_calc_items,
        query_base_items=query_base_items,
        north_three_scope=scope,
        exclude_eb_yjy_for_heating_power_rate=exclude_eb_yjy,
    )
    run_base_query = bool(fetch_companies and fetch_items)
    if run_base_query:
        base_request = request.model_copy(update={"companies": fetch_companies, "items": fetch_items})
        where_clause, params, bind_params = _build_query_sql_parts(base_request)
        where_sql = f"WHERE {where_clause}" if where_clause else ""
        list_sql = text(
            f"""
            SELECT
                company, item, unit, value, date, period, type, report_month, operation_time
            FROM monthly_data_show
            {where_sql}
            """
        )
        if bind_params:
            list_sql = list_sql.bindparams(*bind_params)
        row_mappings = session.execute(list_sql, params).mappings().all()
    else:
        row_mappings = []

    temp_rows = (
        _build_average_temperature_rows(
            session=session,
            request=request,
            companies_selected=companies_selected,
            aggregate_companies=aggregate_companies,
            aggregate_months=aggregate_months,
        )
        if include_average_temperature
        else []
    )

    use_report_month_scope = bool(
        _safe_str(request.report_month_from) or _safe_str(request.report_month_to)
    )
    base_rows_all, companion_rows, _cov = _process_fetched_base_rows(
        row_mappings,
        companies_selected=companies_selected,
        fetch_items=fetch_items,
        need_reaggregate_full=need_reaggregate_full,
        aggregate_companies=aggregate_companies,
        aggregate_months=aggregate_months,
        use_report_month_scope=use_report_month_scope,
    )

    calculated_rows = _build_calculated_rows(
        base_rows=base_rows_all,
        request=request,
        selected_calc_items=selected_calc_items,
        aggregate_months=aggregate_months,
        companion_rows=companion_rows,
        north_three_scope=scope,
        exclude_eb_yjy_for_heating_power_rate=exclude_eb_yjy,
    )
    selected_base_set = set(selected_base_items)
    output_base_rows = [row for row in base_rows_all if _safe_str(row.get("item")) in selected_base_set]

    if cycle_label:
        for r in output_base_rows:
            r["date"] = cycle_label
        for r in calculated_rows:
            r["date"] = cycle_label
        for r in temp_rows:
            r["date"] = cycle_label

    cycle_all: List[dict] = []
    cycle_all.extend(output_base_rows)
    cycle_all.extend(calculated_rows)
    cycle_all.extend(temp_rows)
    return cycle_all


@router.post("/monthly-data-show/query", response_model=QueryResponse, summary="月报数据查询")
def query_month_data_show(request: QueryRequest):
    _refresh_indicator_runtime()
    limit = max(1, min(1000, int(request.limit or 200)))
    offset = max(0, int(request.offset or 0))
    companies_selected = _resolve_effective_companies(request)
    items_selected = _normalize_text_list(request.items)
    periods_selected = _normalize_text_list(request.periods)
    types_selected = _normalize_text_list(request.types)
    if not companies_selected or not items_selected or not periods_selected or not types_selected:
        return QueryResponse(
            ok=True,
            project_key=PROJECT_KEY,
            total=0,
            limit=limit,
            offset=offset,
            rows=[],
            summary=QuerySummary(
                total_rows=0,
                value_non_null_rows=0,
                value_null_rows=0,
                value_sum=0.0,
            ),
        )
    include_average_temperature = AVERAGE_TEMPERATURE_ITEM in items_selected
    aggregate_companies = bool(request.aggregate_companies)
    aggregate_months = bool(request.aggregate_months)
    selected_calc_items = [x for x in items_selected if x in CALCULATED_ITEM_SET]
    selected_base_items = [x for x in items_selected if x not in CALCULATED_ITEM_SET and x != AVERAGE_TEMPERATURE_ITEM]
    required_base_items = _collect_required_base_items(selected_calc_items)
    query_base_items = sorted(set(selected_base_items + required_base_items))
    order_mode = str(request.order_mode or "company_first").strip().lower()
    if order_mode not in {"company_first", "item_first"}:
        raise HTTPException(status_code=422, detail="order_mode 仅支持 company_first 或 item_first")
    zero_filter_mode = _resolve_zero_filter_mode(request)
    resolved_order_fields = _resolve_order_fields(order_mode, request.order_fields, aggregate_companies)

    try:
        with SessionLocal() as session:
            if request.penetrate_history:
                start_dt, end_dt = _pick_temperature_date_range(request)
                if start_dt is None or end_dt is None:
                    valid_cycles = []
                else:
                    valid_cycles = _resolve_penetration_cycles(session, start_dt, end_dt)

                all_rows = []
                for c_start, c_end, c_label in valid_cycles:
                    is_sm = (c_start.year == c_end.year and c_start.month == c_end.month)
                    c_agg_months = not is_sm
                    c_request = request.model_copy(
                        update={
                            "date_from": c_start.isoformat(),
                            "date_to": c_end.isoformat(),
                            "aggregate_months": c_agg_months,
                        }
                    )
                    c_rows = _fetch_cycle_query_rows(
                        session=session,
                        request=c_request,
                        cycle_label=c_label,
                        aggregate_months=c_agg_months,
                        aggregate_companies=aggregate_companies,
                        companies_selected=companies_selected,
                        items_selected=items_selected,
                        selected_calc_items=selected_calc_items,
                        selected_base_items=selected_base_items,
                        query_base_items=query_base_items,
                        include_average_temperature=include_average_temperature,
                    )
                    all_rows.extend(c_rows)
            else:
                all_rows = _fetch_cycle_query_rows(
                    session=session,
                    request=request,
                    cycle_label=None,
                    aggregate_months=aggregate_months,
                    aggregate_companies=aggregate_companies,
                    companies_selected=companies_selected,
                    items_selected=items_selected,
                    selected_calc_items=selected_calc_items,
                    selected_base_items=selected_base_items,
                    query_base_items=query_base_items,
                    include_average_temperature=include_average_temperature,
                )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"查询月报数据失败：{exc}") from exc

    rank_maps = {
        "company": _build_rank_map(companies_selected),
        "item": _build_rank_map(items_selected),
        "period": _build_rank_map(periods_selected),
        "type": _build_rank_map(types_selected),
    }
    all_rows = _filter_rows_by_zero_mode(all_rows, zero_filter_mode)
    all_rows = _merge_and_sort_rows(
        all_rows,
        resolved_order_fields,
        aggregate_months,
        rank_maps=rank_maps,
        penetrate_history=request.penetrate_history,
    )
    total_count = len(all_rows)
    page_rows = all_rows[offset : offset + limit]
    value_non_null_rows = sum(1 for row in all_rows if row.get("value") is not None)
    value_sum = sum(_to_float(row.get("value")) for row in all_rows if row.get("value") is not None)

    summary = QuerySummary(
        total_rows=total_count,
        value_non_null_rows=value_non_null_rows,
        value_null_rows=total_count - value_non_null_rows,
        value_sum=value_sum,
    )

    return QueryResponse(
        ok=True,
        project_key=PROJECT_KEY,
        total=total_count,
        limit=limit,
        offset=offset,
        rows=page_rows,
        summary=summary,
    )


@router.post("/monthly-data-show/query-comparison", response_model=QueryComparisonResponse, summary="月报数据同比/环比查询")
def query_month_data_show_comparison(request: QueryRequest):
    _refresh_indicator_runtime()
    companies_selected = _resolve_effective_companies(request)
    items_selected = _normalize_text_list(request.items)
    periods_selected = _normalize_text_list(request.periods)
    types_selected = _normalize_text_list(request.types)
    order_mode = str(request.order_mode or "company_first").strip().lower()
    if order_mode not in {"company_first", "item_first"}:
        raise HTTPException(status_code=422, detail="order_mode 仅支持 company_first 或 item_first")
    aggregate_companies = bool(request.aggregate_companies)
    zero_filter_mode = _resolve_zero_filter_mode(request)
    resolved_order_fields = _resolve_order_fields(order_mode, request.order_fields, aggregate_companies)
    rank_maps = {
        "company": _build_rank_map(companies_selected),
        "item": _build_rank_map(items_selected),
        "period": _build_rank_map(periods_selected),
        "type": _build_rank_map(types_selected),
    }
    include_temperature_comparison = AVERAGE_TEMPERATURE_ITEM in set(items_selected)
    if not companies_selected or not items_selected or not periods_selected or not types_selected:
        return QueryComparisonResponse(
            ok=True,
            project_key=PROJECT_KEY,
            current_window_label="",
            yoy_window_label="",
            mom_window_label="",
            plan_window_label="",
            current_value_date_note="",
            yoy_value_date_note="",
            mom_value_date_note="",
            annual_plan_enabled=False,
            annual_plan_window_label="",
            rows=[],
            temperature_comparison=None,
        )

    current_start, current_end = _resolve_compare_window(request)
    if current_start is None or current_end is None:
        return QueryComparisonResponse(
            ok=True,
            project_key=PROJECT_KEY,
            current_window_label="",
            yoy_window_label="",
            mom_window_label="",
            plan_window_label="",
            current_value_date_note="",
            yoy_value_date_note="",
            mom_value_date_note="",
            annual_plan_enabled=False,
            annual_plan_window_label="",
            rows=[],
            temperature_comparison=None,
        )
    if current_start > current_end:
        raise HTTPException(status_code=422, detail="对比窗口无效：开始日期晚于结束日期")

    yoy_start = _shift_year_safe(current_start, -1)
    yoy_end = _shift_year_safe(current_end, -1)
    mom_start, mom_end = _resolve_mom_window(current_start, current_end)
    annual_plan_enabled = _should_include_annual_plan_comparison(request, current_start, current_end)
    annual_plan_window_label = ""
    annual_completion_map: Dict[str, dict] = {}
    annual_plan_map: Dict[Tuple[str, str, str], Optional[float]] = {}
    annual_plan_complete_keys: Set[Tuple[str, str, str]] = set()
    current_value_date_note = ""
    yoy_value_date_note = ""
    mom_value_date_note = ""

    try:
        with SessionLocal() as session:
            current_map, _current_complete_keys = _fetch_compare_map(session, request, current_start, current_end)
            yoy_map, yoy_complete_keys = _fetch_compare_map(session, request, yoy_start, yoy_end)
            mom_map, _mom_complete_keys = _fetch_compare_map(session, request, mom_start, mom_end)
            plan_map, plan_complete_keys = _fetch_plan_value_map(session, request, current_start, current_end)
            current_value_date_note = _build_april_value_date_note(session, request, current_start, current_end, "本期")
            yoy_value_date_note = _build_april_value_date_note(session, request, yoy_start, yoy_end, "同期")
            mom_value_date_note = _build_april_value_date_note(session, request, mom_start, mom_end, "环比期")
            if annual_plan_enabled:
                annual_request = request.model_copy(update={"periods": ["month"], "types": ["real"]})
                annual_completion_start = date(current_end.year, 1, 1)
                annual_completion_map, _annual_completion_keys = _fetch_compare_map(
                    session,
                    annual_request,
                    annual_completion_start,
                    current_end,
                )
                annual_plan_map, annual_plan_complete_keys = _fetch_annual_plan_value_map(
                    session,
                    request,
                    current_end.year,
                )
                annual_plan_window_label = _format_annual_plan_window_label(current_end.year)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"查询同比环比失败：{exc}") from exc

    rows: List[QueryComparisonRow] = []
    for key in current_map.keys():
        base = current_map.get(key) or {}
        current_value = base.get("value")
        yoy_value = (yoy_map.get(key) or {}).get("value") if key in yoy_complete_keys else None
        mom_value = (mom_map.get(key) or {}).get("value")
        company = str(base.get("company") or "")
        item = str(base.get("item") or "")
        period = str(base.get("period") or "")
        row_type = str(base.get("type") or "")
        unit = str(base.get("unit") or "")
        plan_lookup_key = (company, item, period, unit)
        plan_value = plan_map.get(plan_lookup_key) if plan_lookup_key in plan_complete_keys else None
        annual_completion_value = None
        annual_plan_value = None
        annual_plan_rate = None
        if annual_plan_enabled and period == "month" and row_type == "real":
            annual_base = annual_completion_map.get(key) or {}
            annual_completion_value = annual_base.get("value")
            annual_plan_lookup_key = (company, item, unit)
            annual_plan_value = (
                annual_plan_map.get(annual_plan_lookup_key)
                if annual_plan_lookup_key in annual_plan_complete_keys
                else None
            )
            annual_plan_rate = _calc_completion_rate(annual_completion_value, annual_plan_value)
        rows.append(
            QueryComparisonRow(
                company=company,
                item=item,
                period=period,
                type=row_type,
                unit=unit,
                current_value=current_value,
                yoy_value=yoy_value,
                yoy_rate=_calc_rate(current_value, yoy_value),
                mom_value=mom_value,
                mom_rate=_calc_rate(current_value, mom_value),
                plan_value=plan_value,
                plan_rate=_calc_rate(current_value, plan_value),
                annual_completion_value=annual_completion_value,
                annual_plan_value=annual_plan_value,
                annual_plan_rate=annual_plan_rate,
            )
        )
    if zero_filter_mode == "row":
        rows = [row for row in rows if not _is_effective_zero_value(row.current_value)]
    rows = _sort_comparison_rows(rows, resolved_order_fields, rank_maps)
    temperature_comparison: Optional[TemperatureComparisonPayload] = None
    if include_temperature_comparison:
        try:
            with SessionLocal() as session:
                temperature_comparison = _build_temperature_comparison_payload(
                    session=session,
                    current_start=current_start,
                    current_end=current_end,
                    yoy_start=yoy_start,
                    yoy_end=yoy_end,
                )
        except Exception:
            temperature_comparison = TemperatureComparisonPayload(rows=[], summary=None)

    return QueryComparisonResponse(
        ok=True,
        project_key=PROJECT_KEY,
        current_window_label=_format_window_label(current_start, current_end),
        yoy_window_label=_format_window_label(yoy_start, yoy_end),
        mom_window_label=_format_window_label(mom_start, mom_end),
        plan_window_label=_format_window_label(current_start, current_end),
        current_value_date_note=current_value_date_note,
        yoy_value_date_note=yoy_value_date_note,
        mom_value_date_note=mom_value_date_note,
        annual_plan_enabled=annual_plan_enabled,
        annual_plan_window_label=annual_plan_window_label,
        rows=rows,
        temperature_comparison=temperature_comparison,
    )


@router.post(
    "/monthly-data-show/ai-report/start",
    response_model=MonthlyAiReportStartResponse,
    summary="启动月报智能分析报告任务",
)
def start_monthly_ai_report(payload: MonthlyAiReportStartPayload):
    ai_payload = _build_monthly_ai_payload(payload)
    try:
        job_id = data_analysis_ai_report.enqueue_ai_report_job(ai_payload)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"启动月报 AI 报告失败：{exc}") from exc
    return MonthlyAiReportStartResponse(
        ok=True,
        project_key=PROJECT_KEY,
        ai_report_job_id=job_id,
        ai_mode_id=str(ai_payload.get("ai_mode_id") or "monthly_analysis_v1"),
    )


@router.get(
    "/monthly-data-show/ai-report/{job_id}",
    summary="查询月报智能分析报告任务状态",
)
def get_monthly_ai_report(job_id: str):
    job_payload = data_analysis_ai_report.get_report_job(job_id)
    if not job_payload:
        raise HTTPException(status_code=404, detail="报告不存在或已过期")
    response = {"ok": True, "project_key": PROJECT_KEY}
    response.update(job_payload)
    return response


@router.post(
    "/monthly-data-show/ai-chat/query",
    response_model=MonthlyAiChatResponse,
    summary="月报查询对话助手（受控工具调用）",
)
def chat_monthly_data_show_query(payload: MonthlyAiChatRequest):
    user_message = str(payload.message or "").strip()
    if not user_message:
        raise HTTPException(status_code=422, detail="message 不能为空")

    session_id = _chat_get_or_create_session(payload.session_id)
    merged_history = _chat_get_session_history(session_id, payload.history)
    query_request = _chat_build_query_request(payload)
    preview_limit = max(1, min(50, _chat_parse_top_n(user_message, payload.top_n or 12, 50)))

    tool_calls: List[MonthlyAiChatToolCall] = []
    web_sources: List[dict] = []
    preview_rows: List[dict] = []
    total_rows = 0
    tool_name = "query_month_data_show"
    tool_summary = ""
    extra_context = ""

    use_web_search = bool(payload.enable_web_search) and _chat_use_web_search_tool(user_message)
    if use_web_search:
        tool_name = "search_web_public"
        web_sources = _chat_execute_web_search(user_message, CHAT_WEB_SEARCH_LIMIT)
        total_rows = len(web_sources)
        preview_rows = web_sources[:preview_limit]
        if web_sources:
            tool_summary = f"联网检索命中 {total_rows} 条公开结果。"
            extra_context = f"联网来源：{json.dumps(web_sources, ensure_ascii=False)}"
        else:
            tool_summary = "已尝试联网检索，但未命中可用公开结果。"

        tool_calls.append(
            MonthlyAiChatToolCall(
                tool=tool_name,
                summary=tool_summary,
                total_rows=total_rows,
                details={"limit": CHAT_WEB_SEARCH_LIMIT},
            )
        )
    else:
        use_comparison = _chat_use_comparison_tool(user_message)

        if use_comparison:
            tool_name = "query_month_data_show_comparison"
            compare_payload = query_month_data_show_comparison(query_request)
            compare_rows = [row.model_dump(mode="json") for row in compare_payload.rows]
            total_rows = len(compare_rows)
            preview_rows = compare_rows[:preview_limit]
            tool_summary = (
                f"对比窗口={compare_payload.current_window_label or '未识别'}，"
                f"同比窗口={compare_payload.yoy_window_label or '未识别'}，"
                f"环比窗口={compare_payload.mom_window_label or '未识别'}，"
                f"计划窗口={compare_payload.plan_window_label or '未识别'}。"
            )
            data_summary = _chat_summarize_rows(compare_rows, top_n=preview_limit)
        else:
            tool_name = "query_month_data_show"
            query_payload = query_month_data_show(query_request)
            all_rows = list(query_payload.rows or [])
            total_rows = int(query_payload.total or 0)
            preview_rows = all_rows[:preview_limit]
            tool_summary = f"分页={query_payload.offset}-{query_payload.offset + len(all_rows)}，总条数={query_payload.total}。"
            data_summary = _chat_summarize_rows(all_rows, top_n=preview_limit)

        tool_calls.append(
            MonthlyAiChatToolCall(
                tool=tool_name,
                summary=tool_summary,
                total_rows=total_rows,
                details={
                    "aggregate_months": bool(query_request.aggregate_months),
                    "aggregate_companies": bool(query_request.aggregate_companies),
                },
            )
        )

        if int(data_summary.get("row_count") or 0) > 0:
            tool_calls.append(
                MonthlyAiChatToolCall(
                    tool="aggregate_rows",
                    summary=str(data_summary.get("summary") or "已完成结果聚合。"),
                    total_rows=int(data_summary.get("row_count") or 0),
                    details={
                        "group_summary": list(data_summary.get("group_summary") or []),
                        "top_rows": list(data_summary.get("top_rows") or []),
                    },
                )
            )
            extra_context = json.dumps(data_summary, ensure_ascii=False)

    try:
        answer = _chat_generate_answer_by_model(
            payload=payload,
            tool_name=tool_name,
            tool_summary=tool_summary,
            total_rows=total_rows,
            preview_rows=preview_rows,
            history=merged_history,
            query_request=query_request,
            extra_context=extra_context,
        )
    except Exception:
        answer = _chat_build_answer_fallback(
            tool_name=tool_name,
            total_rows=total_rows,
            user_message=user_message,
            preview_rows=preview_rows,
        )

    final_answer = answer or "已执行查询，但暂未生成可用分析结论。"
    _chat_append_session_history(session_id, user_message, final_answer)

    return MonthlyAiChatResponse(
        ok=True,
        project_key=PROJECT_KEY,
        session_id=session_id,
        answer=final_answer,
        tool_calls=tool_calls,
        preview_rows=preview_rows,
        web_sources=web_sources,
        applied_query=query_request.model_dump(mode="json"),
    )


@router.post(
    "/monthly-data-show/ai-chat/dialog",
    response_model=ai_chat_service.AiChatResponse,
    summary="月报查询页通用 AI 聊天",
)
def chat_monthly_data_show_dialog(payload: ai_chat_service.AiChatRequest):
    try:
        return ai_chat_service.run_chat_turn(
            project_key=PROJECT_KEY,
            scope="monthly_data_show_dialog",
            payload=payload,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # pylint: disable=broad-except
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/monthly-data-show/ai-chat/debug",
    response_model=ai_chat_service.AiChatDebugResponse,
    summary="月报查询页 AI 聊天调试回显",
)
def chat_monthly_data_show_debug(payload: ai_chat_service.AiChatRequest):
    try:
        return ai_chat_service.build_chat_debug_payload(
            project_key=PROJECT_KEY,
            scope="monthly_data_show_dialog_debug",
            payload=payload,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # pylint: disable=broad-except
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# =====================================================================
# 供暖期指标竞赛：自动取数与持久化接口
# =====================================================================

class SaveCompetitionRecordRequest(BaseModel):
    month: str
    status: str = "saved"
    base_reward: Optional[float] = None
    extra_reward: Optional[float] = None
    total_reward: float = 0.0
    disqualified_count: int = 0
    data_payload: List[Dict[str, Any]] = []
    summary_payload: Dict[str, Any] = {}


@router.get(
    "/monthly-data-show/competition/auto-fetch",
    summary="供暖期指标竞赛一键从系统自动提取月度指标",
)
@public_router.get(
    "/monthly-data-show/competition/auto-fetch",
    summary="供暖期指标竞赛一键从系统自动提取月度指标（公开通道）",
)
def get_competition_auto_fetch(month: str):
    """
    一键提取月度竞赛指标：
    - 标煤耗量、厂内水耗、供暖单耗、外购热量、全厂热效率：从 monthly_data_show（月报）提取计划与完成值；
    - 服务投诉率：从 daily_basic_data（日报）与 constant_data 提取月末累计净投诉量与收费面积并折算；
    - 非停、断管率、安全文明：预置标准填报缺省值。
    """
    try:
        return competition_service.get_auto_fetch_competition_data(month)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"自动提取指标数据失败: {exc}") from exc


@router.get(
    "/monthly-data-show/competition/record",
    summary="获取月度指标竞赛已保存打分测算记录",
)
@public_router.get(
    "/monthly-data-show/competition/record",
    summary="获取月度指标竞赛已保存打分测算记录（公开通道）",
)
def get_competition_monthly_record(month: str):
    """
    从 PostgreSQL 查询指定月份已归档保存的指标打分测算记录。
    """
    try:
        return competition_service.get_competition_record(month)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"读取竞赛测算记录失败: {exc}") from exc


@router.get(
    "/monthly-data-show/competition/records",
    summary="汇总供暖期各月指标竞赛定稿与兑现记录",
)
@public_router.get(
    "/monthly-data-show/competition/records",
    summary="汇总供暖期各月指标竞赛定稿与兑现记录（公开通道）",
)
def get_competition_season_records(
    months: str = "2026-11,2026-12,2027-01,2027-02,2027-03",
):
    """
    查询 2026-11 至 2027-03（或指定月份逗号列表）的竞赛归档记录、定稿状态与奖金拆解明细。
    """
    try:
        month_list = [m.strip() for m in str(months or "").split(",") if m.strip()]
        return competition_service.get_competition_records_summary(month_list or None)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"查询供暖期兑现汇总失败: {exc}") from exc


@router.post(
    "/monthly-data-show/competition/save",
    summary="持久化保存月度指标竞赛打分测算结果",
)
@public_router.post(
    "/monthly-data-show/competition/save",
    summary="持久化保存月度指标竞赛打分测算结果（公开通道）",
)
def post_competition_save_record(payload: SaveCompetitionRecordRequest):
    """
    将当前月份的 7 家单位指标测算结果持久化写入 PostgreSQL 表 competition_monthly_records。
    支持 status='saved'（暂存）与 status='final'（发布定稿）。
    """
    try:
        return competition_service.save_competition_record(
            month_str=payload.month,
            payload={
                "status": payload.status,
                "base_reward": payload.base_reward,
                "extra_reward": payload.extra_reward,
                "total_reward": payload.total_reward,
                "disqualified_count": payload.disqualified_count,
                "data_payload": payload.data_payload,
                "summary_payload": payload.summary_payload,
            },
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"保存竞赛测算记录失败: {exc}") from exc


class UnlockCompetitionRecordRequest(BaseModel):
    month: str


@router.post(
    "/monthly-data-show/competition/unlock",
    summary="解除月度指标竞赛正式定稿状态并恢复可编辑",
)
@public_router.post(
    "/monthly-data-show/competition/unlock",
    summary="解除月度指标竞赛正式定稿状态并恢复可编辑（公开通道）",
)
def post_competition_unlock_record(payload: UnlockCompetitionRecordRequest):
    """
    将指定月份已发布定稿（final）的竞赛记录退回为已保存暂存（saved），以恢复可编辑状态。
    """
    try:
        return competition_service.unlock_competition_record(payload.month)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"解除竞赛定稿失败: {exc}") from exc


class ExportCompetitionExcelRequest(BaseModel):
    month: str
    month_label: str = ""
    status_note: str = ""
    units_data: List[Dict[str, Any]] = []
    custom_extra_rewards: List[Dict[str, Any]] = []
    include_yoy_actual: bool = False


@router.post(
    "/monthly-data-show/competition/export",
    summary="导出供暖期指标竞赛 Excel 考评报表（3张联动工作表）",
)
@public_router.post(
    "/monthly-data-show/competition/export",
    summary="导出供暖期指标竞赛 Excel 考评报表（公开通道）",
)
def post_competition_export_excel(
    payload: ExportCompetitionExcelRequest,
    session: Optional[AuthSession] = Depends(get_current_session_optional),
):
    """
    接收前端当前月度竞赛测算结果，生成包含《考评兑现汇总》《指标得分矩阵》《计算过程明细》
    的 3-Sheet 联动 .xlsx 报表流并下载。
    """
    _ensure_can_extract_xlsx(session)
    try:
        xlsx_bytes, filename = competition_export_service.generate_competition_excel(
            payload.model_dump()
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"导出竞赛考评报表失败: {exc}") from exc

    quoted_name = quote(filename)
    return StreamingResponse(
        io.BytesIO(xlsx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"competition_report.xlsx\"; filename*=UTF-8''{quoted_name}"
            ),
        },
    )

