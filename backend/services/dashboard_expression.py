# -*- coding: utf-8 -*-
"""
数据看板渲染引擎（初版）

职责：
- 读取数据看板配置（backend_data/projects/<project_key>/config/数据结构_数据看板.json，兼容旧路径回退）
- 解析 show_date / push_date，处理默认日期回退逻辑
- 为 /dashboard API 提供统一的数据载体，后续可扩展数据库查询与指标计算

当前实现仍返回静态配置，未来会在 evaluate_dashboard 中补充数据库取数与表达式求值。
"""

from __future__ import annotations

from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple
import re

from fastapi import HTTPException

from backend.config import DATA_DIRECTORY
from backend.db.database_daily_report_25_26 import (
    DailyBasicData,
    SessionLocal,
    TemperatureData,
    CoalInventoryData,
)
from backend.services.project_data_paths import (
    get_project_config_dir,
    resolve_global_date_path,
    resolve_project_config_path,
)
from backend.services.heating_metrics.unit_scope import (
    NORTH_THREE_SET,
    build_scope_signature,
    normalize_north_three_scope,
    resolve_scope_policy,
)


NORTH_THREE_DISPLAY_NAMES = {"金州热电", "北方热电", "金普热电", "金州", "北方", "金普", "金州热电厂", "北方热电厂", "金普热电厂"}
COAL_BURN_DAYS_META_KEY = "预计可烧天数"
COAL_BURN_DAYS_WINDOW = 5
COAL_BURN_DAYS_TARGETS: Tuple[Tuple[str, str], ...] = (
    ("北海热电厂", "BeiHai"),
    ("香海热电厂", "XiangHai"),
)


def _strip_north_three_keys(mapping: Any) -> None:
    if not isinstance(mapping, dict):
        return
    for key in list(mapping.keys()):
        if str(key).strip() in NORTH_THREE_DISPLAY_NAMES or str(key).strip() in NORTH_THREE_SET:
            mapping.pop(key, None)


def _strip_north_three_from_dashboard(data: Dict[str, Any]) -> None:
    """可比模式下从看板各板块中动态移除北部三家单位展示项，不改配置文件与数据库。"""
    if not isinstance(data, dict):
        return
    phase_keys = ("本期", "同期", "本月累计", "同期月累计", "本供暖期累计", "同供暖期累计")
    for section_key, section in data.items():
        if not isinstance(section, dict):
            continue
        section_idx = str(section_key).split(".", 1)[0].strip()
        if section_idx in {"2", "4", "5"} or any(
            kw in section_key for kw in ("边际利润", "供暖单耗", "标煤耗量")
        ):
            for phase in phase_keys:
                _strip_north_three_keys(section.get(phase))
        elif section_idx == "6" or "投诉" in section_key:
            for metric_name, metric_bucket in section.items():
                if metric_name in {"数据来源", "查询结构", "计量单位"} or not isinstance(metric_bucket, dict):
                    continue
                _strip_north_three_keys(metric_bucket.get("本期"))
                _strip_north_three_keys(metric_bucket.get("同期"))
        elif section_idx == "7" or "煤炭库存" in section_key:
            _strip_north_three_keys(section)
        elif section_idx == "11" or "运行设备" in section_key:
            if isinstance(section.get("单位"), list):
                section["单位"] = [
                    u for u in section["单位"]
                    if str(u).strip() not in NORTH_THREE_DISPLAY_NAMES and str(u).strip() not in NORTH_THREE_SET
                ]
            _strip_north_three_keys(section.get("本期数据"))
            _strip_north_three_keys(section.get("同期数据"))
from backend.services.project_registry import get_default_project_key
from backend.services import project_settings
from backend.services.project_settings import get_settings_section
from backend.services.runtime_expression import _fetch_metrics_from_view, _to_decimal
from sqlalchemy import func, or_, select, text

DATA_ROOT = Path(DATA_DIRECTORY)
DEFAULT_PROJECT_KEY = get_default_project_key()
EAST_8 = timezone(timedelta(hours=8))
# 支持 `0.5.xxx` 这类小数序号板块，避免并行抽取时漏掉折叠详表。
SECTION_PREFIX_PATTERN = re.compile(r"^(\d+(?:\.\d+)?)")
from backend.services.heating_metrics.season_utils import get_season_windows, get_season_period, parse_date
from backend.services.heating_season_service import get_period_settings, get_calculation_signature


@dataclass
class DashboardResult:
    """标准化后的数据看板响应。"""

    project_key: str
    show_date: str
    push_date: str
    generated_at: str
    source: str
    data: Dict[str, Any]
    temperature_revision: str = ""
    unit_scope_signature: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "project_key": self.project_key,
            "show_date": self.show_date,
            "push_date": self.push_date,
            "generated_at": self.generated_at,
            "source": self.source,
            "calculation_signature": get_calculation_signature(self.project_key),
            "temperature_revision": self.temperature_revision,
            "unit_scope_signature": self.unit_scope_signature,
            "data": self.data,
        }


def _read_json(path: Path) -> Any:
    """尝试使用常见编码读取 JSON 文件。"""
    for enc in ("utf-8", "utf-8-sig", "gbk", "gb2312"):
        try:
            with path.open("r", encoding=enc) as fh:
                import json  # 局部导入，避免模块顶部不必要依赖

                return json.load(fh)
        except Exception:
            continue
    raise FileNotFoundError(f"无法读取 JSON：{path}")


def normalize_show_date(value: Optional[str]) -> str:
    """将 show_date 正规化为 YYYY-MM-DD 或空字符串。"""
    if value is None:
        return ""
    normalized = value.strip()
    if not normalized:
        return ""
    try:
        from datetime import datetime as _dt

        parsed = _dt.strptime(normalized, "%Y-%m-%d").date()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="show_date 需为 YYYY-MM-DD 格式") from exc
    return parsed.isoformat()


def _resolve_date_config_path(project_key: str) -> Path:
    project_date_path = (get_project_config_dir(project_key) / "date.json").resolve()
    if project_date_path.exists():
        return project_date_path
    return resolve_global_date_path()


def _resolve_dashboard_config_path(project_key: str) -> Path:
    return resolve_project_config_path(project_key, "数据结构_数据看板.json")


def load_default_push_date(project_key: str = DEFAULT_PROJECT_KEY) -> str:
    """优先从综合配置 project_settings.json 读取默认 push_date，未配置时回退旧 date.json。"""
    payload: Optional[Dict[str, Any]] = None
    settings_path = project_settings.get_project_settings_path(project_key)
    if settings_path.exists():
        try:
            section = get_settings_section("biz_date", project_key=project_key)
            if isinstance(section, dict) and section.get("set_biz_date"):
                payload = section
        except Exception as exc:  # pragma: no cover
            raise HTTPException(status_code=500, detail=f"读取日期配置失败: {exc}") from exc

    if payload is None:
        date_config_path = _resolve_date_config_path(project_key)
        if not date_config_path.exists():
            raise HTTPException(status_code=500, detail="日期配置文件不存在")
        try:
            payload = _read_json(date_config_path)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        except Exception as exc:  # pragma: no cover
            raise HTTPException(status_code=500, detail=f"读取日期配置失败: {exc}") from exc

    value = payload.get("set_biz_date")
    if not isinstance(value, str) or not value.strip():
        raise HTTPException(status_code=500, detail="日期配置缺少 set_biz_date 或格式不正确")
    normalized = value.strip()
    try:
        from datetime import datetime as _dt

        parsed = _dt.strptime(normalized, "%Y-%m-%d").date()
    except ValueError as exc:
        raise HTTPException(status_code=500, detail="日期配置 set_biz_date 需为 YYYY-MM-DD 格式") from exc
    return parsed.isoformat()


def load_dashboard_config(project_key: str = DEFAULT_PROJECT_KEY) -> Dict[str, Any]:
    """读取数据看板配置。"""
    dashboard_config_path = _resolve_dashboard_config_path(project_key)
    if not dashboard_config_path.exists():
        raise HTTPException(status_code=404, detail="数据看板配置文件不存在")
    try:
        payload = _read_json(dashboard_config_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:  # pragma: no cover
        raise HTTPException(status_code=500, detail=f"读取数据看板配置失败: {exc}") from exc

    if not isinstance(payload, dict):
        raise HTTPException(status_code=500, detail="数据看板配置需为对象类型")
    return payload


def _generate_label_variants(label: str) -> List[str]:
    """生成多种同义写法，便于匹配“其中：暖收入”等标签。"""
    variants = set()
    text = str(label or "").strip()
    if not text:
        return []
    variants.add(text)

    # 去除常见前缀
    for prefix in ("其中：", "其中:", "其中", "当日", "当期", "本期", "同期"):
        if text.startswith(prefix):
            variants.add(text[len(prefix):].strip())

    # 替换全角括号
    normalized = text.replace("（", "(").replace("）", ")")
    variants.add(normalized)

    # 去除括号及其内容
    no_paren = re.sub(r"[（(].*?[）)]", "", normalized).strip()
    if no_paren:
        variants.add(no_paren)

    return [v for v in variants if v]


def _reverse_mapping(mapping: Dict[str, str]) -> Dict[str, str]:
    """构造 value -> key 的反向映射，包含常见同义写法。"""
    reversed_map: Dict[str, str] = {}
    for key, value in mapping.items():
        if not value:
            continue
        code = str(key).strip()
        for variant in _generate_label_variants(value):
            reversed_map.setdefault(variant, code)
    return reversed_map


def _decimal_to_float(number) -> float:
    """辅助：将 Decimal/字符串 转换为 float，避免 JSON 序列化问题。"""
    if number is None:
        return 0.0
    try:
        return float(number)
    except (TypeError, ValueError):
        return 0.0


def _to_float_or_none(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if numeric != numeric:  # NaN
        return None
    return numeric


def _fetch_daily_temperature_stats_map(
    session,
    start_date: date,
    end_date: date,
) -> Dict[date, Dict[str, Optional[float]]]:
    """从 calc_temperature_data 视图按日读取最高/最低/平均气温。"""
    if start_date > end_date:
        return {}
    try:
        from backend.services.heating_metrics.daily_engine import DailyDashboardEngine
        engine = DailyDashboardEngine(session)
        recs = engine.compute_temperature_data(start_date, end_date)
        return {
            r["date"]: {
                "max": _to_float_or_none(r.get("max_temp")),
                "min": _to_float_or_none(r.get("min_temp")),
                "avg": _to_float_or_none(r.get("aver_temp")),
            }
            for r in recs if r.get("date")
        }
    except Exception:
        pass


    stmt = text(
        """
        SELECT date, max_temp, min_temp, aver_temp
          FROM calc_temperature_data
         WHERE date BETWEEN :start_date AND :end_date
         ORDER BY date
        """,
    )
    rows = session.execute(
        stmt,
        {"start_date": start_date, "end_date": end_date},
    ).all()

    stats_map: Dict[date, Dict[str, Optional[float]]] = {}
    for row_date, max_temp, min_temp, avg_temp in rows:
        if row_date is None:
            continue
        try:
            cast_date = row_date if isinstance(row_date, date) else date.fromisoformat(str(row_date))
        except ValueError:
            continue
        stats_map[cast_date] = {
            "max": _to_float_or_none(max_temp),
            "min": _to_float_or_none(min_temp),
            "avg": _to_float_or_none(avg_temp),
        }
    return stats_map


def _fill_temperature_block(
    session,
    bucket: Dict[str, Any],
    dates: List[date],
) -> None:
    """按照指定日期列表填充日级气温数据（最高/最低/平均）。"""
    if not dates:
        return
    stats_map = _fetch_daily_temperature_stats_map(session, min(dates), max(dates))
    for dt in dates:
        key = dt.isoformat()
        stats = stats_map.get(dt, {})
        bucket[key] = {
            "max": _to_float_or_none(stats.get("max")),
            "min": _to_float_or_none(stats.get("min")),
            "avg": _to_float_or_none(stats.get("avg")),
        }


def _resolve_company_codes(
    source_config: Dict[str, Iterable[str]],
    company_cn_to_code: Dict[str, str],
) -> Dict[str, List[str]]:
    """解析数据来源中的公司列表，映射为英文编码。"""
    resolved: Dict[str, List[str]] = {}
    for table_name, companies in source_config.items():
        codes: List[str] = []
        for company_cn in companies:
            code = company_cn_to_code.get(str(company_cn).strip())
            if code:
                codes.append(code)
        resolved[table_name] = codes
    return resolved


def _build_section_index_map(payload: Dict[str, Any]) -> Dict[str, str]:
    """根据配置键的序号前缀构建映射，支持名称调整。"""
    index_map: Dict[str, str] = {}
    if not isinstance(payload, dict):
        return index_map
    for key in payload.keys():
        if not isinstance(key, str):
            continue
        match = SECTION_PREFIX_PATTERN.match(key)
        if match:
            index = match.group(1)
            index_map.setdefault(index, key)
    return index_map


def _extract_dashboard_subset(payload: Dict[str, Any], section_indexes: Iterable[str]) -> Dict[str, Any]:
    """按板块索引抽取结果子集，用于并行计算后合并。"""
    if not isinstance(payload, dict):
        return {}
    selected = {str(item).strip() for item in section_indexes if str(item).strip()}
    if not selected:
        return dict(payload)

    section_index_map = _build_section_index_map(payload)
    result: Dict[str, Any] = {}
    for key in ("push_date", "展示日期", "口径别名", "项目字典", "单位字典"):
        if key in payload:
            result[key] = deepcopy(payload[key])

    for index in selected:
        section_key = section_index_map.get(index)
        if section_key and section_key in payload:
            result[section_key] = deepcopy(payload[section_key])
    return result


def _evaluate_expression(
    metrics: Dict[str, Any],
    item_expression: str,
    item_cn_to_code: Dict[str, str],
    frame_key: str,
) -> float:
    """支持简单的加号表达式，将中文指标组合求和。"""
    if not item_expression:
        return 0.0
    total = _to_decimal(0)
    parts = [part.strip() for part in item_expression.split("+")]
    for part in parts:
        if not part:
            continue
        item_code = item_cn_to_code.get(part, part)
        bucket = metrics.get(item_code, {})
        total += _to_decimal(bucket.get(frame_key))
    return _decimal_to_float(total)


def _fill_metric_panel(
    session,
    section: Dict[str, Any],
    project_key: str,
    push_date: str,
    phase_key: str,
    company_cn_to_code: Dict[str, str],
    company_code_to_cn: Dict[str, str],
    item_cn_to_code: Dict[str, str],
    frame_key: str,
    fetcher: Optional[Callable[[Any, str, str, str], Dict[str, Any]]] = None,
) -> None:
    """通用填充逻辑：处理按单位/指标展开的面板（边际利润、单耗等）。"""
    source_config = section.get("数据来源")
    data_bucket = section.get(phase_key)
    if not isinstance(source_config, dict) or not isinstance(data_bucket, dict):
        return

    _fetch = fetcher if fetcher else _fetch_metrics_from_view

    resolved_sources = _resolve_company_codes(source_config, company_cn_to_code)
    for table_name, company_codes in resolved_sources.items():
        for company_code in company_codes:
            metrics = _fetch(session, table_name, company_code, push_date)
            company_cn = company_code_to_cn.get(company_code, company_code)
            company_bucket = data_bucket.get(company_cn)
            if not isinstance(company_bucket, dict):
                continue
            for label, expr in list(company_bucket.items()):
                value = _evaluate_expression(metrics, expr or label, item_cn_to_code, frame_key)
                company_bucket[label] = value


def _fill_simple_metric(
    session,
    section: Dict[str, Any],
    phase_key: str,
    company_cn_to_code: Dict[str, str],
    company_code_to_cn: Dict[str, str],
    item_cn_to_code: Dict[str, str],
    frame_key: str,
    push_date: str,
    fetcher: Optional[Callable[[Any, str, str, str], Dict[str, Any]]] = None,
) -> None:
    """填充只有单个根指标的面板（标煤耗量、投诉量等）。"""
    root_item_cn = section.get("根指标")
    if not root_item_cn:
        return
    item_code = item_cn_to_code.get(root_item_cn, root_item_cn)

    source_config = section.get("数据来源")
    data_bucket = section.get(phase_key)
    if not isinstance(source_config, dict) or not isinstance(data_bucket, dict):
        return

    _fetch = fetcher if fetcher else _fetch_metrics_from_view

    # “研究院”不参与标煤耗量统计，确保配置与响应保持一致
    if root_item_cn == "标煤耗量" and "研究院" in data_bucket:
        data_bucket.pop("研究院", None)

    resolved_sources = _resolve_company_codes(source_config, company_cn_to_code)
    for table_name, company_codes in resolved_sources.items():
        for company_code in company_codes:
            metrics = _fetch(session, table_name, company_code, push_date)
            company_cn = company_code_to_cn.get(company_code, company_code)
            if root_item_cn == "标煤耗量" and company_cn == "研究院":
                continue
            if company_cn not in data_bucket:
                continue
            raw_expr = data_bucket[company_cn]
            expression = raw_expr.strip() if isinstance(raw_expr, str) else ""
            if expression:
                data_bucket[company_cn] = _evaluate_expression(
                    metrics,
                    expression,
                    item_cn_to_code,
                    frame_key,
                )
            else:
                bucket = metrics.get(item_code, {})
                data_bucket[company_cn] = _decimal_to_float(bucket.get(frame_key))


def _fill_complaint_section(
    session,
    section: Dict[str, Any],
    company_cn_to_code: Dict[str, str],
    company_code_to_cn: Dict[str, str],
    item_cn_to_code: Dict[str, str],
    push_date: str,
    fetcher: Optional[Callable[[Any, str, str, str], Dict[str, Any]]] = None,
) -> None:
    """填充投诉量板块，支持多个指标并区分本期/同期。"""

    if not isinstance(section, dict):
        return

    source_config = section.get("数据来源")
    if not isinstance(source_config, dict):
        return

    _fetch = fetcher if fetcher else _fetch_metrics_from_view

    resolved_sources = _resolve_company_codes(source_config, company_cn_to_code)
    metric_keys = [
        key
        for key in section.keys()
        if key not in {"数据来源", "查询结构", "计量单位"}
    ]

    for metric_name in metric_keys:
        metric_bucket = section.get(metric_name)
        if not isinstance(metric_bucket, dict):
            continue

        item_code = item_cn_to_code.get(metric_name, metric_name)
        for phase_key, frame_key in (("本期", "value_biz_date"), ("同期", "value_peer_date")):
            company_bucket = metric_bucket.get(phase_key)
            if not isinstance(company_bucket, dict):
                continue

            for table_name, company_codes in resolved_sources.items():
                for company_code in company_codes:
                    metrics = _fetch(session, table_name, company_code, push_date)
                    company_cn = company_code_to_cn.get(company_code, company_code)
                    if company_cn not in company_bucket:
                        continue
                    bucket = metrics.get(item_code, {})
                    company_bucket[company_cn] = _decimal_to_float(bucket.get(frame_key))


def _fill_device_status_section(
    session,
    section: Dict[str, Any],
    push_date: str,
    company_cn_to_code: Dict[str, str],
    item_cn_to_code: Dict[str, str],
    fetcher: Optional[Callable[[Any, str, str, str], Dict[str, Any]]] = None,
) -> None:
    """填充“各单位运行设备数量明细表”板块。"""
    if not isinstance(section, dict):
        return

    companies = section.get("单位")
    if not isinstance(companies, list):
        return
    
    _fetch = fetcher if fetcher else _fetch_metrics_from_view

    # 从配置中获取本期和同期的指标列表
    current_metrics_list = section.get("本期")
    peer_metrics_list = section.get("同期")

    if not isinstance(current_metrics_list, list) and not isinstance(peer_metrics_list, list):
        return

    table_name = "sum_basic_data"
    source_config = section.get("数据来源") or {}
    if isinstance(source_config, dict):
        for t, _ in source_config.items():
            table_name = t
            break

    # 初始化本期和同期的数据桶
    current_bucket = section.setdefault("本期数据", {}) # 避免与配置的 "本期" 列表冲突，改名为 "本期数据"
    peer_bucket = section.setdefault("同期数据", {})   # 新增同期数据桶

    for company_cn in companies:
        company_cn_str = str(company_cn).strip()
        if not company_cn_str:
            continue
        
        company_code = company_cn_to_code.get(company_cn_str, company_cn_str)
        metrics_data = _fetch(session, table_name, company_code, push_date)
        
        # 填充本期数据
        if isinstance(current_metrics_list, list):
            current_company_bucket = current_bucket.setdefault(company_cn_str, {})
            for item_cn in current_metrics_list:
                item_cn_str = str(item_cn).strip()
                if not item_cn_str:
                    continue
                item_code = item_cn_to_code.get(item_cn_str, item_cn_str)
                item_payload = metrics_data.get(item_code, {})
                val = _decimal_to_float(item_payload.get("value_biz_date"))
                current_company_bucket[item_cn_str] = val
        
        # 填充同期数据
        if isinstance(peer_metrics_list, list):
            peer_company_bucket = peer_bucket.setdefault(company_cn_str, {})
            for item_cn in peer_metrics_list:
                item_cn_str = str(item_cn).strip()
                if not item_cn_str:
                    continue
                item_code = item_cn_to_code.get(item_cn_str, item_cn_str)
                item_payload = metrics_data.get(item_code, {})
                val = _decimal_to_float(item_payload.get("value_peer_date")) # 同期数据取 value_peer_date
                peer_company_bucket[item_cn_str] = val


def evaluate_dashboard(
    project_key: str,
    show_date: str = "",
    check_abort: Optional[Callable[[], bool]] = None,
    on_progress: Optional[Callable[[str], None]] = None,
    shared_metrics_cache: Optional[Dict[str, Dict[str, Any]]] = None,
    only_section_indexes: Optional[Iterable[str]] = None,
    north_three_scope: Optional[str] = None,
) -> DashboardResult:
    """核心入口：组装数据看板结果。目前直接返回配置，后续可在此进行数据库查询。"""
    from backend.services.dashboard_cache import get_temperature_revision
    # 必须在查询开始前取版本；计算期间更新气温后，旧计算结果会自然失效。
    temperature_revision = get_temperature_revision(project_key)
    normalized_show_date = normalize_show_date(show_date)
    push_date = normalized_show_date or load_default_push_date(project_key)
    payload = load_dashboard_config(project_key)
    dashboard_config_path = _resolve_dashboard_config_path(project_key)

    data = dict(payload)
    data["push_date"] = push_date
    data["展示日期"] = push_date

    if check_abort and check_abort():
        raise InterruptedError("Dashboard evaluation aborted by user")

    project_items = data.get("项目字典", {})
    project_units = data.get("单位字典", {})
    item_cn_to_item = _reverse_mapping(project_items)
    company_cn_to_code = _reverse_mapping(project_units)
    company_code_to_cn = {code: cn for cn, code in company_cn_to_code.items()}

    section_index_map = _build_section_index_map(data)
    selected_section_indexes = {
        str(item).strip() for item in (only_section_indexes or []) if str(item).strip()
    }

    def _should_run(index: str) -> bool:
        return not selected_section_indexes or index in selected_section_indexes

    def get_section_by_index(index: str, *aliases: str) -> Optional[Dict[str, Any]]:
        key = section_index_map.get(index)
        if key:
            section = data.get(key)
            if isinstance(section, dict):
                return section
        for alias in aliases:
            section = data.get(alias)
            if isinstance(section, dict):
                return section
        return None

    def _tick(msg: str = ""):
        if check_abort and check_abort():
            raise InterruptedError("Dashboard evaluation aborted by user")
        if on_progress and msg:
            on_progress(msg)

    normalized_scope = normalize_north_three_scope(north_three_scope)
    policy = resolve_scope_policy(project_key, north_three_scope=normalized_scope)
    scope_cache_tag = normalized_scope or "default"
    unit_scope_signature = build_scope_signature(policy)

    metrics_cache: Dict[str, Dict[str, Any]] = (
        shared_metrics_cache if isinstance(shared_metrics_cache, dict) else {}
    )

    def _get_metrics(session, table: str, company: str, date_str: str) -> Dict[str, Any]:
        key = f"{table}:{company}:{date_str}:{scope_cache_tag}"
        if key in metrics_cache:
            return metrics_cache[key]
        source_cn = "分组数据" if "group" in table.lower() else "基础数据"
        _tick(f"正在加载：{company} {source_cn}...")
        fetched = _fetch_metrics_from_view(
            session,
            table,
            company,
            date_str,
            north_three_scope=normalized_scope,
        )
        metrics_cache[key] = fetched
        return fetched

    with SessionLocal() as session:
        if _should_run("1"):
            _tick("正在获取：日均气温...")
        temp_section = get_section_by_index("1", "1.日均气温", "1.逐小时气温")
        if _should_run("1") and isinstance(temp_section, dict):
            forecast_days = max(int(temp_section.get("预测天数", 0)), 0)
            raw_lookback_days = temp_section.get("回溯天数", 7)
            try:
                lookback_days = int(raw_lookback_days)
            except (TypeError, ValueError):
                lookback_days = 7
            lookback_days = max(1, min(lookback_days, 31))
            main_bucket = temp_section.get("本期")
            peer_bucket = temp_section.get("同期")
            if isinstance(main_bucket, dict) and isinstance(peer_bucket, dict):
                try:
                    push_dt = date.fromisoformat(push_date)
                except ValueError:
                    push_dt = date.today()
                start_main = push_dt - timedelta(days=lookback_days - 1)
                total_days = lookback_days + forecast_days
                main_dates = [start_main + timedelta(days=i) for i in range(total_days)]
                main_bucket.clear()
                peer_bucket.clear()
                for dt in main_dates:
                    main_bucket[dt.isoformat()] = []
                peer_dates = [_add_years(dt, -1) for dt in main_dates]
                for dt in peer_dates:
                    peer_bucket[dt.isoformat()] = []
                _fill_temperature_block(session, main_bucket, main_dates)
                _fill_temperature_block(session, peer_bucket, peer_dates)

        if _should_run("2"):
            _tick("正在计算：边际利润...")
        margin_section = get_section_by_index("2", "2.边际利润")
        if _should_run("2") and isinstance(margin_section, dict):
            _fill_metric_panel(session, margin_section, project_key, push_date, "本期", company_cn_to_code, company_code_to_cn, item_cn_to_item, "value_biz_date", _get_metrics)
            _fill_metric_panel(session, margin_section, project_key, push_date, "同期", company_cn_to_code, company_code_to_cn, item_cn_to_item, "value_peer_date", _get_metrics)

        if _should_run("3"):
            _tick("正在计算：集团收入明细...")
        income_section = get_section_by_index("3", "3.集团汇总收入明细", "3.集团全口径收入明细")
        if _should_run("3") and isinstance(income_section, dict):
            income_items = list(income_section.get("本期", {}).keys())
            metrics = _get_metrics(session, "groups", "Group", push_date)
            for label in income_items:
                item_code = item_cn_to_item.get(label, label)
                bucket = metrics.get(item_code, {})
                income_section["本期"][label] = _decimal_to_float(bucket.get("value_biz_date"))
                income_section["同期"][label] = _decimal_to_float(bucket.get("value_peer_date"))

        if _should_run("4"):
            _tick("正在计算：供暖单耗...")
        heating_section = get_section_by_index("4", "4.供暖单耗")
        if _should_run("4") and isinstance(heating_section, dict):
            _fill_metric_panel(session, heating_section, project_key, push_date, "本期", company_cn_to_code, company_code_to_cn, item_cn_to_item, "value_biz_date", _get_metrics)
            _fill_metric_panel(session, heating_section, project_key, push_date, "同期", company_cn_to_code, company_code_to_cn, item_cn_to_item, "value_peer_date", _get_metrics)
            _fill_metric_panel(session, heating_section, project_key, push_date, "本月累计", company_cn_to_code, company_code_to_cn, item_cn_to_item, "sum_month_biz", _get_metrics)
            _fill_metric_panel(session, heating_section, project_key, push_date, "同期月累计", company_cn_to_code, company_code_to_cn, item_cn_to_item, "sum_month_peer", _get_metrics)
            _fill_metric_panel(session, heating_section, project_key, push_date, "本供暖期累计", company_cn_to_code, company_code_to_cn, item_cn_to_item, "sum_ytd_biz", _get_metrics)
            _fill_metric_panel(session, heating_section, project_key, push_date, "同供暖期累计", company_cn_to_code, company_code_to_cn, item_cn_to_item, "sum_ytd_peer", _get_metrics)

        if _should_run("5"):
            _tick("正在计算：标煤耗量...")
        coal_section = get_section_by_index("5", "5.标煤耗量")
        if _should_run("5") and isinstance(coal_section, dict):
            coal_phase_frames = (
                ("本期", "value_biz_date"),
                ("同期", "value_peer_date"),
                ("本月累计", "sum_month_biz"),
                ("同期月累计", "sum_month_peer"),
                ("本供暖期累计", "sum_ytd_biz"),
                ("同供暖期累计", "sum_ytd_peer"),
            )
            for phase_name, frame_key in coal_phase_frames:
                _fill_simple_metric(
                    session,
                    coal_section,
                    phase_name,
                    company_cn_to_code,
                    company_code_to_cn,
                    item_cn_to_item,
                    frame_key,
                    push_date,
                    _get_metrics,
                )

            # 不含北部三家单位模式下：集团汇总与主城区重合且庄河环海不烧煤，
            # 改展示「集团汇总 / 北海热电厂 / 香海热电厂」三个口径，与顶部计划完成率卡片严格对齐。
            try:
                coal_push_dt = date.fromisoformat(push_date)
            except ValueError:
                coal_push_dt = None
            if policy.should_hide_north_three(coal_push_dt):
                coal_item_code = item_cn_to_item.get(coal_section.get("根指标") or "标煤耗量", "consumption_std_coal")
                beihai_metrics = _get_metrics(session, "sum_basic_data", "BeiHai", push_date)
                xianghai_metrics = _get_metrics(session, "sum_basic_data", "XiangHai", push_date)
                beihai_bucket = beihai_metrics.get(coal_item_code, {}) if isinstance(beihai_metrics, dict) else {}
                xianghai_bucket = xianghai_metrics.get(coal_item_code, {}) if isinstance(xianghai_metrics, dict) else {}
                for phase_name, frame_key in coal_phase_frames:
                    orig_bucket = coal_section.get(phase_name)
                    group_val = orig_bucket.get("集团汇总") if isinstance(orig_bucket, dict) else None
                    coal_section[phase_name] = {
                        "集团汇总": group_val,
                        "北海热电厂": _decimal_to_float(beihai_bucket.get(frame_key)),
                        "香海热电厂": _decimal_to_float(xianghai_bucket.get(frame_key)),
                    }

        if _should_run("6"):
            _tick("正在获取：投诉量数据...")
        complaint_section = get_section_by_index("6", "6.当日省市平台服务投诉量")
        if _should_run("6") and isinstance(complaint_section, dict):
            _fill_complaint_section(session, complaint_section, company_cn_to_code, company_code_to_cn, item_cn_to_item, push_date, _get_metrics)

        if _should_run("7"):
            _tick("正在获取：煤炭库存...")
        coal_detail_section = get_section_by_index("7", "7.煤炭库存明细")
        if _should_run("7") and isinstance(coal_detail_section, dict):
            try:
                inventory_date = date.fromisoformat(push_date)
            except ValueError:
                inventory_date = date.today()
            _fill_coal_inventory(session, coal_detail_section, inventory_date, scope_policy=policy)

        if _should_run("8"):
            _tick("正在计算：分中心单耗...")
        branch_consumption_section = get_section_by_index("8", "8.供热分中心单耗明细")
        if _should_run("8") and isinstance(branch_consumption_section, dict):
            _fill_heating_branch_consumption(session, branch_consumption_section, "本期", "value_biz_date", push_date, company_cn_to_code, item_cn_to_item, _get_metrics)
            _fill_heating_branch_consumption(session, branch_consumption_section, "同期", "value_peer_date", push_date, company_cn_to_code, item_cn_to_item, _get_metrics)
            _fill_heating_branch_consumption(session, branch_consumption_section, "本月累计", "sum_month_biz", push_date, company_cn_to_code, item_cn_to_item, _get_metrics)
            _fill_heating_branch_consumption(session, branch_consumption_section, "同期月累计", "sum_month_peer", push_date, company_cn_to_code, item_cn_to_item, _get_metrics)
            _fill_heating_branch_consumption(session, branch_consumption_section, "本供暖期累计", "sum_ytd_biz", push_date, company_cn_to_code, item_cn_to_item, _get_metrics)
            _fill_heating_branch_consumption(session, branch_consumption_section, "同供暖期累计", "sum_ytd_peer", push_date, company_cn_to_code, item_cn_to_item, _get_metrics)

        if _should_run("0.5"):
            _tick("正在生成：折叠详情表...")
        summary_fold_section = get_section_by_index("0.5", "0.5卡片详细信数据表（折叠）")
        if _should_run("0.5") and isinstance(summary_fold_section, dict):
            _fill_summary_fold_section(session, summary_fold_section, push_date, item_cn_to_item, _get_metrics)

        if _should_run("9"):
            _tick("正在生成：累计卡片...")
        cumulative_section = get_section_by_index("9", "9.累计卡片")
        if _should_run("9") and isinstance(cumulative_section, dict):
            _fill_cumulative_cards(session, cumulative_section, push_date, _get_metrics)

        if _should_run("10"):
            _tick("正在生成：趋势图表...")
        daily_trend_section = get_section_by_index("10", "10.每日对比趋势")
        if _should_run("10") and isinstance(daily_trend_section, dict):
            _fill_daily_trend_section(
                session,
                daily_trend_section,
                push_date,
                item_cn_to_item,
                metrics_cache,
                _tick,
                project_key=project_key,
                north_three_scope=normalized_scope,
            )

        if _should_run("11"):
            _tick("正在获取：设备运行状态...")
        device_status_section = get_section_by_index("11", "11.各单位运行设备数量明细表")
        if _should_run("11") and isinstance(device_status_section, dict):
            _fill_device_status_section(session, device_status_section, push_date, company_cn_to_code, item_cn_to_item, _get_metrics)

    try:
        push_dt_val = date.fromisoformat(push_date)
    except ValueError:
        push_dt_val = None
    if policy.should_hide_north_three(push_dt_val):
        _strip_north_three_from_dashboard(data)

    if selected_section_indexes:
        data = _extract_dashboard_subset(data, selected_section_indexes)

    generated_at = datetime.now(EAST_8).isoformat()
    source = (
        str(dashboard_config_path.relative_to(DATA_ROOT))
        if dashboard_config_path.exists()
        else str(dashboard_config_path)
    )

    return DashboardResult(
        project_key=project_key,
        show_date=normalized_show_date,
        push_date=push_date,
        generated_at=generated_at,
        source=source,
        data=data,
        temperature_revision=temperature_revision,
        unit_scope_signature=unit_scope_signature,
    )

def _fill_coal_inventory(
    session,
    section: Dict[str, Any],
    target_date: date,
    *,
    scope_policy=None,
) -> None:
    """填充煤炭库存明细模块。"""
    if not isinstance(section, dict):
        return

    source = str(section.get("数据来源") or "").strip()
    if source != "coal_inventory_data":
        return

    root_label = section.get("根指标", "")
    if root_label != "煤炭库存明细":
        return

    policy = scope_policy or resolve_scope_policy()
    mask_north_three = policy.is_comparable or (
        policy.is_stop_report and policy.cutoff_date is not None and target_date >= policy.cutoff_date
    )

    stmt = select(
        CoalInventoryData.company,
        CoalInventoryData.company_cn,
        CoalInventoryData.storage_type_cn,
        CoalInventoryData.value,
    ).where(CoalInventoryData.date == target_date)
    rows = session.execute(stmt).all()

    inventory: Dict[str, Dict[str, float]] = {}
    inventory_by_code: Dict[str, Dict[str, float]] = {}
    for company_code, company_cn, storage_type_cn, value in rows:
        company_key = str(company_cn or "").strip()
        company_code_key = str(company_code or "").strip()
        storage_key = str(storage_type_cn or "").strip()
        if not storage_key or value is None:
            continue
        if mask_north_three and (
            policy.is_north_three(company_code_key) or company_key in NORTH_THREE_DISPLAY_NAMES
        ):
            continue
        value_float = _decimal_to_float(value)
        if company_key:
            storage_map = inventory.setdefault(company_key, {})
            storage_map[storage_key] = storage_map.get(storage_key, 0.0) + value_float
        if company_code_key:
            code_storage_map = inventory_by_code.setdefault(company_code_key, {})
            code_storage_map[storage_key] = code_storage_map.get(storage_key, 0.0) + value_float

    def resolve_value(company_cn: str, storage_type: str) -> float:
        return inventory.get(company_cn, {}).get(storage_type, 0.0)

    for company_cn, storage_map in section.items():
        if not isinstance(storage_map, dict):
            continue
        if company_cn in {"数据来源", "查询结构", "根指标", "计量单位", COAL_BURN_DAYS_META_KEY}:
            continue

        for storage_type, expr in list(storage_map.items()):
            expression = str(expr or "").strip()
            if not expression:
                storage_map[storage_type] = resolve_value(company_cn, storage_type)
                continue

            total = 0.0
            for part in expression.split("+"):
                company_name = part.strip()
                if not company_name:
                    continue
                total += resolve_value(company_name, storage_type)
            storage_map[storage_type] = total

    # 仅在“不含”北部三家单位模式（comparable）下测算北海、香海两电厂预计可烧天数。
    if policy.is_comparable:
        section[COAL_BURN_DAYS_META_KEY] = _compute_coal_burn_days(
            session,
            target_date,
            inventory_by_code,
        )
    else:
        section.pop(COAL_BURN_DAYS_META_KEY, None)


def _round_half_up_int(value: Decimal) -> int:
    """按标准四舍五入（ROUND_HALF_UP）取整，避免银行家舍入导致的 .5 偏差。"""
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _compute_coal_burn_days(
    session,
    target_date: date,
    inventory_by_code: Dict[str, Dict[str, float]],
) -> Dict[str, Any]:
    """测算北海、香海两个电厂基于前 5 日（含业务 T 日）平均实际原煤耗量的预计可烧天数。

    口径说明：
    1. 原煤耗量按 company + item='consumption_amount_raw_coal' 按日 SUM，
       自动合并北海热电厂热电联产表与水炉表的原煤耗量；
    2. 窗口严格为 [target_date - 4 天, target_date]，不读取未来日期；
    3. 仅统计有效正消耗日（daily_total > 0）求平均，避免漏报/停炉导致均值被稀释；
    4. 库存不考虑“在途煤炭”，分别计算厂内存煤与厂内+港口存煤两个口径，四舍五入到整天。
    """
    window_start = target_date - timedelta(days=COAL_BURN_DAYS_WINDOW - 1)
    target_codes = tuple(code for _, code in COAL_BURN_DAYS_TARGETS)

    stmt = (
        select(
            DailyBasicData.company,
            DailyBasicData.date,
            func.sum(DailyBasicData.value).label("daily_raw_coal"),
        )
        .where(
            DailyBasicData.company.in_(target_codes),
            DailyBasicData.item == "consumption_amount_raw_coal",
            DailyBasicData.date >= window_start,
            DailyBasicData.date <= target_date,
        )
        .group_by(DailyBasicData.company, DailyBasicData.date)
    )
    rows = session.execute(stmt).all()

    daily_consumption: Dict[str, List[Decimal]] = {code: [] for code in target_codes}
    for company_code, _biz_date, daily_raw_coal in rows:
        if company_code not in daily_consumption or daily_raw_coal is None:
            continue
        amount = Decimal(str(daily_raw_coal))
        if amount > 0:
            daily_consumption[company_code].append(amount)

    details: Dict[str, Dict[str, Any]] = {}
    for company_cn, company_code in COAL_BURN_DAYS_TARGETS:
        valid_values = daily_consumption.get(company_code, [])
        valid_days = len(valid_values)
        avg_dec: Optional[Decimal] = (
            sum(valid_values, Decimal("0")) / Decimal(valid_days) if valid_days > 0 else None
        )

        storage_map = inventory_by_code.get(company_code, {})
        has_plant = "厂内存煤" in storage_map
        has_port = "港口存煤" in storage_map
        plant_stock_val = float(storage_map["厂内存煤"]) if has_plant else None
        port_stock_val = float(storage_map["港口存煤"]) if has_port else None
        with_port_stock_val: Optional[float] = (
            (plant_stock_val or 0.0) + (port_stock_val or 0.0)
            if (has_plant or has_port)
            else None
        )

        plant_days: Optional[int] = None
        with_port_days: Optional[int] = None
        plant_days_exact: Optional[float] = None
        with_port_days_exact: Optional[float] = None

        if avg_dec is not None and avg_dec > 0:
            if plant_stock_val is not None:
                ratio_plant = Decimal(str(plant_stock_val)) / avg_dec
                plant_days = _round_half_up_int(ratio_plant)
                plant_days_exact = float(ratio_plant.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
            if with_port_stock_val is not None:
                ratio_full = Decimal(str(with_port_stock_val)) / avg_dec
                with_port_days = _round_half_up_int(ratio_full)
                with_port_days_exact = float(ratio_full.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))

        details[company_cn] = {
            "company": company_code,
            "plant_stock": round(plant_stock_val, 2) if plant_stock_val is not None else None,
            "port_stock": round(port_stock_val, 2) if port_stock_val is not None else None,
            "with_port_stock": round(with_port_stock_val, 2) if with_port_stock_val is not None else None,
            "avg_daily_raw_coal": (
                float(avg_dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
                if avg_dec is not None
                else None
            ),
            "valid_days": valid_days,
            "plant_days": plant_days,
            "with_port_days": with_port_days,
            "plant_days_exact": plant_days_exact,
            "with_port_days_exact": with_port_days_exact,
        }

    return {
        "测算窗口天数": COAL_BURN_DAYS_WINDOW,
        "窗口起止": [window_start.isoformat(), target_date.isoformat()],
        "完整库存口径": "厂内+港口",
        "单位明细": details,
    }


def _fill_heating_branch_consumption(
    session,
    section: Dict[str, Any],
    phase_key: str,
    frame_key: str,
    push_date: str,
    company_cn_to_code: Dict[str, str],
    item_cn_to_code: Dict[str, str],
    fetcher: Optional[Callable[[Any, str, str, str], Dict[str, Any]]] = None,
) -> None:
    """填充供热分中心单耗明细，支持多阶段框架。"""
    if not isinstance(section, dict):
        return

    source_table = str(section.get("数据来源") or "").strip()
    if not source_table:
        return

    data_bucket = section.get(phase_key)
    if not isinstance(data_bucket, dict):
        return

    _fetch = fetcher if fetcher else _fetch_metrics_from_view

    for center_name, metrics_map in data_bucket.items():
        if not isinstance(metrics_map, dict):
            continue
        company_code = company_cn_to_code.get(str(center_name).strip(), str(center_name).strip())
        if not company_code:
            continue
        metrics = _fetch(session, source_table, company_code, push_date)
        for label, expr in list(metrics_map.items()):
            expression = str(expr).strip() if isinstance(expr, str) else ""
            target = expression or label
            value = _evaluate_expression(metrics, target, item_cn_to_code, frame_key)
            metrics_map[label] = value


def _add_years(origin: date, years: int) -> date:
    """安全地为日期加减年份，处理闰年场景。"""
    try:
        return origin.replace(year=origin.year + years)
    except ValueError:
        # 对于闰年 2 月 29 日，退回至当年最后一天
        interim = origin.replace(day=1, month=3, year=origin.year + years)
        return interim - timedelta(days=1)


def _fetch_daily_average_temperature_map(
    session,
    start_date: date,
    end_date: date,
) -> Dict[date, Optional[float]]:
    """按日从 calc_temperature_data 视图聚合平均气温，缺失日期以 None 填充。"""
    if start_date > end_date:
        return {}
    try:
        from backend.services.heating_metrics.daily_engine import DailyDashboardEngine
        raw_map = DailyDashboardEngine(session).get_temperature_daily_avg_map(start_date, end_date)
        ordered_engine: Dict[date, Optional[float]] = {}
        total_days = (end_date - start_date).days + 1
        for idx in range(total_days):
            current = start_date + timedelta(days=idx)
            ordered_engine[current] = raw_map.get(current.isoformat())
        return ordered_engine
    except Exception:
        pass


    stmt = text(
        """
        SELECT date, aver_temp
          FROM calc_temperature_data
         WHERE date BETWEEN :start_date AND :end_date
         ORDER BY date
        """,
    )
    rows = session.execute(
        stmt,
        {"start_date": start_date, "end_date": end_date},
    ).all()

    daily_map: Dict[date, Optional[float]] = {}
    for row_date, avg_temp in rows:
        if row_date is None:
            continue
        try:
            cast_date = row_date if isinstance(row_date, date) else date.fromisoformat(str(row_date))
        except ValueError:
            continue

        if avg_temp is None:
            daily_map[cast_date] = None
            continue
        try:
            daily_map[cast_date] = float(avg_temp)
        except (TypeError, ValueError):
            daily_map[cast_date] = None

    total_days = (end_date - start_date).days + 1
    if total_days <= 0:
        return {}

    ordered: Dict[date, Optional[float]] = {}
    for idx in range(total_days):
        current = start_date + timedelta(days=idx)
        ordered[current] = daily_map.get(current)

    return ordered


def _normalize_metric_entries(raw_config: Any) -> List[Dict[str, Any]]:
    """将配置指标列表标准化为 {key, axis} 结构。"""
    entries: List[Dict[str, Any]] = []
    if isinstance(raw_config, list):
        iterable = raw_config
    elif raw_config:
        iterable = [raw_config]
    else:
        iterable = []
    for item in iterable:
        if isinstance(item, str):
            key = item.strip()
            axis = None
        elif isinstance(item, dict):
            key = str(item.get("指标") or item.get("key") or item.get("label") or "").strip()
            axis = str(item.get("轴") or item.get("axis") or "").strip().lower() or None
        else:
            continue
        if key:
            entries.append({"key": key, "axis": axis})
    return entries


def _is_temperature_metric(metric_key: str) -> bool:
    return "温" in metric_key


def _resolve_metric_axis(metric_key: str, preferred: Optional[str]) -> str:
    axis = (preferred or "").lower()
    if axis in {"left", "right"}:
        return axis
    return "right" if _is_temperature_metric(metric_key) else "left"


def _build_group_metric_cache(
    dates: Sequence[date],
    shared_cache: Optional[Dict[str, Dict[str, Any]]] = None,
    tick_callback: Optional[Callable[[str], None]] = None,
    *,
    north_three_scope: Optional[str] = None,
) -> Dict[str, Dict[str, Any]]:
    ordered_dates: List[str] = []
    seen_dates: set[str] = set()
    cache: Dict[str, Dict[str, Any]] = {}
    shared_bucket = shared_cache if isinstance(shared_cache, dict) else {}
    scope_cache_tag = normalize_north_three_scope(north_three_scope) or "default"

    for dt in dates:
        iso_key = dt.isoformat()
        if iso_key in seen_dates:
            continue
        seen_dates.add(iso_key)
        ordered_dates.append(iso_key)

        shared_key = f"groups:Group:{iso_key}:{scope_cache_tag}"
        if shared_key in shared_bucket:
            cache[iso_key] = shared_bucket[shared_key]

    pending_dates = [iso_key for iso_key in ordered_dates if iso_key not in cache]
    if pending_dates:
        if tick_callback:
            tick_callback(f"正在装载趋势数据，共 {len(pending_dates)} 天...")

        def _fetch_one(date_str: str) -> Tuple[str, Dict[str, Any]]:
            with SessionLocal() as scoped_session:
                fetched = _fetch_metrics_from_view(
                    scoped_session,
                    "groups",
                    "Group",
                    date_str,
                    north_three_scope=north_three_scope,
                )
            return date_str, fetched

        max_workers = min(4, len(pending_dates))
        if max_workers <= 1:
            for iso_key in pending_dates:
                date_str, fetched = _fetch_one(iso_key)
                cache[date_str] = fetched
                shared_bucket[f"groups:Group:{date_str}:{scope_cache_tag}"] = fetched
        else:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                future_map = {executor.submit(_fetch_one, iso_key): iso_key for iso_key in pending_dates}
                for future in as_completed(future_map):
                    date_str, fetched = future.result()
                    cache[date_str] = fetched
                    shared_bucket[f"groups:Group:{date_str}:{scope_cache_tag}"] = fetched

        if tick_callback:
            tick_callback(f"趋势数据装载完成（{len(pending_dates)} 天）")

    return {iso_key: cache.get(iso_key, {}) for iso_key in ordered_dates}


def _extract_group_metric_series(
    cache: Dict[str, Dict[str, Any]],
    iso_dates: Sequence[str],
    item_code: str,
) -> List[Optional[float]]:
    series: List[Optional[float]] = []
    for iso_key in iso_dates:
        metrics = cache.get(iso_key)
        bucket = metrics.get(item_code, {}) if metrics else {}
        value = bucket.get("value_biz_date")
        series.append(_to_float_or_none(value))
    return series


FAST_GROUP_DAILY_METRIC_RULES: Dict[str, Dict[str, Any]] = {
    "consumption_std_coal": {
        "default_item": "consumption_std_coal",
        "default_companies": ["BeiHai", "XiangHai", "GongRe", "JinZhou", "BeiFang", "JinPu", "ZhuangHe"],
        "extra_pairs": [],
    },
    "sum_consumption_std_coal_zhangtun": {
        "default_item": "consumption_std_coal",
        "default_companies": ["BeiHai", "XiangHai", "GongRe", "JinZhou", "BeiFang", "JinPu"],
        "extra_pairs": [("ZhuangHe", "consumption_std_coal_zhangtun")],
    },
}


def _fetch_fast_group_daily_metric_map(
    session,
    item_code: str,
    dates: Sequence[date],
    *,
    scope_policy=None,
) -> Optional[Dict[str, Optional[float]]]:
    rule = FAST_GROUP_DAILY_METRIC_RULES.get(item_code)
    if not rule:
        return None
    policy = scope_policy or resolve_scope_policy()

    ordered_dates: List[date] = []
    seen_dates: set[date] = set()
    for dt in dates:
        if dt in seen_dates:
            continue
        seen_dates.add(dt)
        ordered_dates.append(dt)
    if not ordered_dates:
        return {}

    default_item = str(rule.get("default_item") or "").strip()
    default_companies = [
        str(item).strip()
        for item in (rule.get("default_companies") or [])
        if str(item).strip() and not (policy.is_comparable and policy.is_north_three(item))
    ]
    extra_pairs = [
        (str(company).strip(), str(metric).strip())
        for company, metric in (rule.get("extra_pairs") or [])
        if str(company).strip() and str(metric).strip()
        and not (policy.is_comparable and policy.is_north_three(company))
    ]
    if not default_item or not default_companies:
        return None

    conditions = [
        (DailyBasicData.company.in_(default_companies)) & (DailyBasicData.item == default_item),
    ]
    for company, metric in extra_pairs:
        conditions.append((DailyBasicData.company == company) & (DailyBasicData.item == metric))

    query = (
        session.query(DailyBasicData.date, func.sum(DailyBasicData.value).label("total_value"))
        .filter(DailyBasicData.date.in_(ordered_dates))
        .filter(or_(*conditions))
    )
    if policy.is_stop_report and policy.cutoff_date:
        query = query.filter(
            ~((DailyBasicData.company.in_(tuple(NORTH_THREE_SET))) & (DailyBasicData.date >= policy.cutoff_date))
        )
    rows = query.group_by(DailyBasicData.date).all()

    value_map: Dict[date, Optional[float]] = {}
    for row_date, total_value in rows:
        if row_date is None:
            continue
        try:
            cast_date = row_date if isinstance(row_date, date) else date.fromisoformat(str(row_date))
        except ValueError:
            continue
        value_map[cast_date] = _to_float_or_none(total_value)

    return {dt.isoformat(): value_map.get(dt) for dt in ordered_dates}


def _build_temperature_series(
    temp_map: Dict[date, Optional[float]],
    ordered_dates: Sequence[date],
) -> List[Optional[float]]:
    values: List[Optional[float]] = []
    for day in ordered_dates:
        value = temp_map.get(day)
        values.append(None if value is None else round(value, 2))
    return values


def _fill_daily_trend_section(
    session,
    section: Dict[str, Any],
    push_date: str,
    item_cn_to_code: Dict[str, str],
    shared_metrics_cache: Optional[Dict[str, Dict[str, Any]]] = None,
    tick_callback: Optional[Callable[[str], None]] = None,
    *,
    project_key: str = DEFAULT_PROJECT_KEY,
    north_three_scope: Optional[str] = None,
) -> None:
    """填充“10.每日对比趋势”板块的时间序列数据。"""
    if not isinstance(section, dict):
        return

    current_config = _normalize_metric_entries(section.get("本期"))
    peer_config = _normalize_metric_entries(section.get("同期"))
    if not current_config:
        return

    try:
        push_dt = date.fromisoformat(push_date)
    except ValueError:
        push_dt = date.today()
    
    # 标煤耗量与平均气温趋势时间序列：
    # 完整呈现从供暖期开始（若非供暖期则取最近30天）至当前业务日期的连续演变趋势
    season_settings = get_period_settings(get_season_period(push_dt))
    season_start_dt = parse_date(season_settings["start_date"]) if season_settings else None
    if season_start_dt and season_start_dt <= push_dt:
        start_dt = season_start_dt
    else:
        start_dt = push_dt - timedelta(days=29)
    
    if start_dt > push_dt:
        start_dt = push_dt

    total_days = (push_dt - start_dt).days + 1
    if total_days <= 0:
        total_days = 1
    date_range = [start_dt + timedelta(days=idx) for idx in range(total_days)]
    labels = [dt.isoformat() for dt in date_range]
    peer_dates = [_add_years(dt, -1) for dt in date_range]
    peer_labels = [dt.isoformat() for dt in peer_dates]

    units_bucket = section.get("计量单位")
    units_map = units_bucket if isinstance(units_bucket, dict) else {}

    has_current_temp = any(_is_temperature_metric(entry["key"]) for entry in current_config)
    has_peer_temp = any(_is_temperature_metric(entry["key"]) for entry in peer_config)
    if has_current_temp and not has_peer_temp:
        for entry in current_config:
            if _is_temperature_metric(entry["key"]):
                peer_config.append({"key": entry["key"], "axis": entry.get("axis")})
        has_peer_temp = True

    temp_series_map = _fetch_daily_average_temperature_map(session, start_dt, push_dt)
    peer_temp_map: Optional[Dict[date, Optional[float]]] = None
    if has_peer_temp:
        peer_start = peer_dates[0] if peer_dates else start_dt
        peer_end = peer_dates[-1] if peer_dates else peer_start
        peer_temp_map = _fetch_daily_average_temperature_map(session, peer_start, peer_end)

    needs_group_current = any(not _is_temperature_metric(entry["key"]) for entry in current_config)
    needs_group_peer = any(not _is_temperature_metric(entry["key"]) for entry in peer_config)

    metric_code_by_label: Dict[str, str] = {}
    fast_metric_series_map: Dict[str, Dict[str, Optional[float]]] = {}
    required_group_codes: set[str] = set()
    for entry in current_config + peer_config:
        metric_key = entry["key"]
        if _is_temperature_metric(metric_key):
            continue
        item_code = item_cn_to_code.get(metric_key, metric_key)
        metric_code_by_label[metric_key] = item_code
        required_group_codes.add(item_code)

    combined_group_dates: List[date] = []
    if needs_group_current:
        combined_group_dates.extend(date_range)
    if needs_group_peer:
        combined_group_dates.extend(peer_dates)

    fallback_group_codes = set(required_group_codes)
    if combined_group_dates:
        policy = resolve_scope_policy(project_key, north_three_scope=north_three_scope)
        for item_code in list(required_group_codes):
            direct_series = _fetch_fast_group_daily_metric_map(
                session, item_code, combined_group_dates, scope_policy=policy
            )
            if isinstance(direct_series, dict):
                fast_metric_series_map[item_code] = direct_series
                fallback_group_codes.discard(item_code)

    fallback_group_dates = combined_group_dates if fallback_group_codes else []
    combined_group_cache = (
        _build_group_metric_cache(
            fallback_group_dates,
            shared_cache=shared_metrics_cache,
            tick_callback=tick_callback,
            north_three_scope=north_three_scope,
        )
        if fallback_group_dates
        else {}
    )

    current_cache = {}
    if needs_group_current:
        current_cache = {dt.isoformat(): combined_group_cache.get(dt.isoformat(), {}) for dt in date_range}

    peer_cache = {}
    if needs_group_peer:
        peer_cache = {dt.isoformat(): combined_group_cache.get(dt.isoformat(), {}) for dt in peer_dates}

    def build_series(
        entries: List[Dict[str, Any]],
        iso_dates: List[str],
        dates_obj: List[date],
        cache: Dict[str, Dict[str, Any]],
        temp_map: Optional[Dict[date, Optional[float]]],
    ) -> List[Dict[str, Any]]:
        series: List[Dict[str, Any]] = []
        for entry in entries:
            metric_key = entry["key"]
            axis = _resolve_metric_axis(metric_key, entry.get("axis"))
            unit_label = units_map.get(metric_key, "")
            if _is_temperature_metric(metric_key):
                values = _build_temperature_series(temp_map or {}, dates_obj)
            else:
                item_code = metric_code_by_label.get(metric_key, item_cn_to_code.get(metric_key, metric_key))
                if item_code in fast_metric_series_map:
                    fast_map = fast_metric_series_map[item_code]
                    values = [fast_map.get(iso_key) for iso_key in iso_dates]
                else:
                    values = _extract_group_metric_series(cache, iso_dates, item_code)
            series.append(
                {
                    "key": metric_key,
                    "axis": axis,
                    "unit": unit_label,
                    "values": [None if v is None else round(v, 2) for v in values],
                },
            )
        return series

    current_series = build_series(current_config, labels, date_range, current_cache, temp_series_map)
    peer_series = build_series(peer_config, peer_labels, peer_dates, peer_cache, peer_temp_map)

    section["本期"] = {
        "labels": labels,
        "series": current_series,
    }
    section["同期"] = {
        "labels": labels,
        "series": peer_series,
    }
    section["meta"] = {
        "start_date": start_dt.isoformat(),
        "end_date": push_dt.isoformat(),
        "peer_start_date": peer_dates[0].isoformat() if peer_dates else "",
        "peer_end_date": peer_dates[-1].isoformat() if peer_dates else "",
    }


def _fetch_average_temperature_between(
    session,
    start_date: date,
    end_date: date,
) -> Optional[float]:
    """直接从 calc_temperature_data 视图求指定日期区间的平均气温。"""
    if start_date > end_date:
        return None
    try:
        from backend.services.heating_metrics.daily_engine import DailyDashboardEngine
        avg_map = DailyDashboardEngine(session).get_temperature_daily_avg_map(start_date, end_date)
        valid_vals = [v for v in avg_map.values() if v is not None]
        if valid_vals:
            return sum(valid_vals) / len(valid_vals)
    except Exception:
        pass


    stmt = text(
        """
        SELECT AVG(aver_temp) AS avg_temp
          FROM calc_temperature_data
         WHERE date BETWEEN :start_date AND :end_date
        """,
    )
    result = session.execute(
        stmt,
        {"start_date": start_date, "end_date": end_date},
    ).scalar()
    if result is None:
        return None
    try:
        return float(result)
    except (TypeError, ValueError):
        return None


def _fetch_temperature_value_from_view(session, target_date: Optional[date]) -> Optional[float]:
    """读取 calc_temperature_data 中指定日期的平均气温。"""
    if target_date is None:
        return None
    try:
        from backend.services.heating_metrics.daily_engine import DailyDashboardEngine
        avg_map = DailyDashboardEngine(session).get_temperature_daily_avg_map(target_date, target_date)
        if target_date.isoformat() in avg_map:
            return avg_map[target_date.isoformat()]
    except Exception:
        pass

    stmt = text(
        """
        SELECT aver_temp
          FROM calc_temperature_data
         WHERE date = :target_date
        """,
    )
    result = session.execute(stmt, {"target_date": target_date}).scalar()
    if result is None:
        return None
    try:
        return float(result)
    except (TypeError, ValueError):
        return None


def _resolve_heating_season_start(anchor: date) -> date:
    """按查询日期所属供暖期读取气温起算日。"""
    return parse_date(get_period_settings(get_season_period(anchor))["temperature_start_date"])


SUMMARY_PERIOD_CANONICAL = {
    "本日": "daily",
    "本月累计": "monthly",
    "本供暖期累计": "seasonal",
}

SUMMARY_PERIOD_FIELD_MAP = {
    "本日": ("value_biz_date", "value_peer_date"),
    "本月累计": ("sum_month_biz", "sum_month_peer"),
    "本供暖期累计": ("sum_ytd_biz", "sum_ytd_peer"),
}


def _resolve_period_field_pair(period_label: str, override_mode: Optional[str]) -> Optional[Tuple[str, str]]:
    if override_mode == "value":
        return ("value_biz_date", "value_peer_date")
    return SUMMARY_PERIOD_FIELD_MAP.get(period_label)


SUMMARY_PERIOD_ITEM_OVERRIDES = {
    # “净投诉量”在不同窗口需要独立指标，且月/供暖期值属于状态量
    "净投诉量": {
        "本日": {"item": "当日净投诉量", "mode": "value"},
        "本月累计": {"item": "本月累计净投诉量", "mode": "value"},
        "本供暖期累计": {"item": "本供暖期累计净投诉量", "mode": "value"},
    },
}

def _split_metric_label(label: str) -> Tuple[str, str]:
    """拆分“指标（单位）”格式的标签。"""
    text_label = str(label or "").strip()
    if not text_label:
        return "", ""
    match = re.match(r"^(.*?)(?:（(.*)）)?$", text_label)
    if not match:
        return text_label, ""
    base = match.group(1).strip()
    unit = (match.group(2) or "").strip()
    return base or text_label, unit


def _build_temperature_summary_metrics(session, target_date: Optional[date]) -> Dict[str, Optional[float]]:
    """气温日值独立显示；月均和期均按所属期设置截断。"""
    if target_date is None:
        return {"daily": None, "monthly": None, "seasonal": None}
    windows = get_season_windows(target_date)
    values = {
        "daily": _fetch_temperature_value_from_view(session, target_date),
        "monthly": _fetch_average_temperature_between(session, windows["biz_month_start"], windows["biz_month_end"]),
        "seasonal": _fetch_average_temperature_between(session, windows["biz_temperature_start"], windows["biz_ytd_end"]),
    }
    return {key: None if value is None else round(value, 2) for key, value in values.items()}


def _build_group_summary_metrics(
    metrics: Dict[str, Dict[str, Decimal]],
    item_cn_to_code: Dict[str, str],
    base_label: str,
    phase_name: str,
    mapping_source: Dict[str, Any],
) -> Dict[str, Optional[float]]:
    """根据配置映射获取 groups 指标的本期/同期多窗口值。"""

    def _resolve_item_code(raw_value: Any) -> str:
        candidate = str(raw_value or "").strip() or base_label
        return item_cn_to_code.get(candidate, candidate)

    canonical: Dict[str, Optional[float]] = {"daily": None, "monthly": None, "seasonal": None}
    period_overrides = SUMMARY_PERIOD_ITEM_OVERRIDES.get(base_label)

    for period_label, canonical_key in SUMMARY_PERIOD_CANONICAL.items():
        override_payload = period_overrides.get(period_label) if period_overrides else None
        override_mode: Optional[str] = None

        if isinstance(override_payload, dict):
            mapping_value = override_payload.get("item") or override_payload.get("value")
            override_mode = override_payload.get("mode")
        elif override_payload:
            mapping_value = override_payload
        else:
            mapping_value = mapping_source.get(period_label)

        item_code = _resolve_item_code(mapping_value)
        bucket = metrics.get(item_code)
        if not bucket:
            continue

        field_pair = _resolve_period_field_pair(period_label, override_mode)
        if not field_pair:
            continue
        field_name = field_pair[0 if phase_name == "本期" else 1]
        canonical[canonical_key] = _decimal_to_float(bucket.get(field_name))
    return canonical


def _fill_summary_fold_section(
    session,
    section: Dict[str, Any],
    push_date: str,
    item_cn_to_code: Dict[str, str],
    fetcher: Optional[Callable[[Any, str, str, str], Dict[str, Any]]] = None,
) -> None:
    """填充“0.5卡片详细信息数据表（折叠）”内容。"""
    if not isinstance(section, dict):
        return

    _fetch = fetcher if fetcher else _fetch_metrics_from_view

    try:
        push_dt = date.fromisoformat(push_date)
    except ValueError:
        push_dt = date.today()
    peer_dt = _add_years(push_dt, -1)

    metrics = _fetch(session, "groups", "Group", push_date)

    for phase_label, target_date in (("本期", push_dt), ("同期", peer_dt)):
        phase_bucket = section.get(phase_label)
        if not isinstance(phase_bucket, dict):
            continue
        for raw_label, metric_map in phase_bucket.items():
            if not isinstance(metric_map, dict):
                continue
            base_label, _ = _split_metric_label(raw_label)
            mapping_source = {
                period_label: metric_map.get(period_label)
                for period_label in SUMMARY_PERIOD_CANONICAL
            }
            if base_label == "平均气温":
                values = _build_temperature_summary_metrics(session, target_date)
            else:
                values = _build_group_summary_metrics(
                    metrics,
                    item_cn_to_code,
                    base_label,
                    phase_label,
                    mapping_source,
                )
            metric_map["本日"] = values.get("daily")
            metric_map["本月累计"] = values.get("monthly")
            metric_map["本供暖期累计"] = values.get("seasonal")


def _fill_cumulative_cards(
    session,
    section: Dict[str, Any],
    push_date: str,
    fetcher: Optional[Callable[[Any, str, str, str], Dict[str, Any]]] = None,
) -> None:
    """填充“累计卡片”板块（平均气温 + 供暖期累计指标）。"""
    if not isinstance(section, dict):
        return

    _fetch = fetcher if fetcher else _fetch_metrics_from_view

    try:
        push_dt = date.fromisoformat(push_date)
    except ValueError:
        push_dt = parse_date(None)

    # 计算供暖期平均气温（本期/同期），返回逐日列表
    temp_bucket = section.get("供暖期平均气温")
    if isinstance(temp_bucket, dict):
        windows = get_season_windows(push_dt)
        season_start = windows["biz_temperature_start"]
        main_series = _fetch_daily_average_temperature_map(session, season_start, windows["biz_ytd_end"])

        peer_start = windows["peer_temperature_start"]
        peer_end = windows["peer_ytd_end"]
        peer_series = _fetch_daily_average_temperature_map(session, peer_start, peer_end)

        temp_bucket["本期"] = [
            {
                "date": day.isoformat(),
                "value": None if value is None else round(value, 2),
            }
            for day, value in main_series.items()
        ]
        temp_bucket["同期"] = [
            {
                "date": day.isoformat(),
                "value": None if value is None else round(value, 2),
            }
            for day, value in peer_series.items()
        ]

    # 其余累计指标根据配置读取 groups 视图，区分字段模式
    metrics = _fetch(session, "groups", "Group", push_date)
    mapping: Dict[str, Tuple[str, str]] = {
        "集团汇总供暖期标煤耗量": ("consumption_std_coal", "sum_ytd"),
        "集团汇总供暖期可比煤价边际利润": ("eco_comparable_marginal_profit", "sum_ytd"),
        "集团汇总供暖期省市平台投诉量": ("amount_daily_service_complaints", "sum_ytd"),
        "集团汇总净投诉量": ("sum_season_total_net_complaints", "value"),
    }

    field_mode_map = {
        "sum_ytd": ("sum_ytd_biz", "sum_ytd_peer"),
        "value": ("value_biz_date", "value_peer_date"),
    }

    for label, (item_code, mode) in mapping.items():
        bucket = section.get(label)
        if not isinstance(bucket, dict):
            continue
        metric_payload = metrics.get(item_code, {})
        biz_field, peer_field = field_mode_map.get(mode, ("sum_ytd_biz", "sum_ytd_peer"))
        bucket["本期"] = _decimal_to_float(metric_payload.get(biz_field))
        bucket["同期"] = _decimal_to_float(metric_payload.get(peer_field))
