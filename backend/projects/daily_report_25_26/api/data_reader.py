# -*- coding: utf-8 -*-
"""
daily_report_25_26 只读日报数据读取接口（面向 MCP / 外部 AI 分析）。

说明：
- 完整复用「数据查询与分析」页面的配置与底层口径引擎（数据结构_数据分析表.json 与 legacy_full 查询逻辑）；
- 严格只读：禁止触发 AI 报告异步任务或任何写入操作；
- 双模鉴权：
  1. 若配置环境变量 `PHOENIX_DATA_READER_API_KEY`，支持通过 `X-API-Key` 或 `Authorization: Bearer <api_key>` 调用（仅授予只读能力）；
  2. 支持复用平台登录态 `Authorization: Bearer <session_token>` 并校验 `daily_report_25_26` 项目访问权限；
  3. 两者均未通过时拒绝访问（401/403）。
"""

from __future__ import annotations

import json
import os
import secrets
from datetime import date
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from backend.db.database_daily_report_25_26 import SessionLocal
from backend.projects.daily_report_25_26.api import legacy_full
from backend.services.auth_manager import AuthSession, auth_manager
from backend.services.heating_metrics.unit_scope import (
    get_unit_scope_config,
    normalize_north_three_scope,
    resolve_scope_policy,
)
from backend.services.workflow_status import workflow_status_manager

PROJECT_KEY = "daily_report_25_26"
API_KEY_ENV_VAR = "PHOENIX_DATA_READER_API_KEY"
MAX_RANGE_DAYS = 180
MAX_METRICS_PER_QUERY = 50
MAX_UNITS_PER_BATCH = 20

public_router = APIRouter(prefix="/data-reader", tags=["daily_report_data_reader"])


class DataReaderAccessContext(BaseModel):
    """数据读取调用方身份上下文（只读）。"""

    auth_type: str
    principal: str


class DataReaderQueryPayload(BaseModel):
    """单单位日报数据分析只读查询参数。"""

    unit_key: str = Field(..., min_length=1, description="单位键名，来自 /data-reader/schema")
    metrics: List[str] = Field(..., min_length=1, description="指标键名列表，来自 /data-reader/schema")
    analysis_mode: str = Field(default="daily", description="分析模式：daily（单日趋势）| range（区间累计）")
    start_date: date = Field(..., description="起始业务日期 YYYY-MM-DD")
    end_date: Optional[date] = Field(default=None, description="结束业务日期 YYYY-MM-DD，留空则等于 start_date")
    scope_key: Optional[str] = Field(default=None, description="可选子口径键名（如北海热电联产/水炉细分）")
    schema_unit_key: Optional[str] = Field(default=None, description="可选配置单位键名")
    north_three_scope: Optional[str] = Field(
        default=None,
        description="北部三家单位口径局部覆盖：include | exclude；留空沿用全局运行模式",
    )
    include_timeline: bool = Field(
        default=True,
        description="是否返回逐日明细 timeline 数组；关闭可大幅减少返回体积与 Token 消耗",
    )
    config: Optional[str] = Field(default=None, description="可选配置文件路径（相对 DATA_DIRECTORY）")


class DataReaderBatchQueryPayload(BaseModel):
    """多单位批量日报数据分析只读查询参数。"""

    unit_keys: List[str] = Field(..., min_length=1, description="单位键名列表，最多 20 个")
    metrics: List[str] = Field(..., min_length=1, description="指标键名列表，最多 50 个")
    analysis_mode: str = Field(default="daily", description="分析模式：daily（单日趋势）| range（区间累计）")
    start_date: date = Field(..., description="起始业务日期 YYYY-MM-DD")
    end_date: Optional[date] = Field(default=None, description="结束业务日期 YYYY-MM-DD，留空则等于 start_date")
    scope_key: Optional[str] = Field(default=None, description="可选子口径键名")
    schema_unit_key: Optional[str] = Field(default=None, description="可选配置单位键名")
    north_three_scope: Optional[str] = Field(
        default=None,
        description="北部三家单位口径局部覆盖：include | exclude；留空沿用全局运行模式",
    )
    include_timeline: bool = Field(
        default=False,
        description="批量查询默认关闭逐日 timeline 以控制体积，需要时显式传 true",
    )
    config: Optional[str] = Field(default=None, description="可选配置文件路径（相对 DATA_DIRECTORY）")


def _extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        token = parts[1].strip()
        return token or None
    return None


def _matches_configured_api_key(candidate: Optional[str]) -> bool:
    configured = os.getenv(API_KEY_ENV_VAR, "").strip()
    if not configured or not candidate:
        return False
    return secrets.compare_digest(configured, candidate.strip())


def require_data_reader_access(
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    authorization: Optional[str] = Header(default=None, alias="Authorization"),
) -> DataReaderAccessContext:
    """校验只读数据读取凭证：优先匹配独立只读 API Key，否则回退至平台登录态。"""

    bearer_token = _extract_bearer_token(authorization)
    if _matches_configured_api_key(x_api_key) or _matches_configured_api_key(bearer_token):
        return DataReaderAccessContext(auth_type="api_key", principal="data_reader_api_key")

    if authorization:
        try:
            session: AuthSession = auth_manager.require_session_from_header(authorization)
        except HTTPException as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        if not session.has_project_access(PROJECT_KEY):
            raise HTTPException(status_code=403, detail=f"当前账号无项目 {PROJECT_KEY} 的访问权限")
        return DataReaderAccessContext(auth_type="session", principal=session.username)

    raise HTTPException(
        status_code=401,
        detail=f"缺少有效凭证：请提供只读 X-API-Key（环境变量 {API_KEY_ENV_VAR}）或登录态 Authorization Bearer Token",
    )


def _load_schema_or_raise(config: Optional[str]) -> Dict[str, Any]:
    schema_payload, error = legacy_full._build_data_analysis_schema_payload(config)
    if error is not None:
        body = _decode_json_response(error)
        raise HTTPException(
            status_code=error.status_code,
            detail=body.get("message") or "无法加载数据分析配置文件",
        )
    if not schema_payload:
        raise HTTPException(status_code=500, detail="无法生成数据分析配置")
    return schema_payload


def _decode_json_response(response: JSONResponse) -> Dict[str, Any]:
    raw_body = (
        response.body.decode("utf-8")
        if isinstance(response.body, (bytes, bytearray))
        else str(response.body)
    )
    if not raw_body:
        return {}
    parsed = json.loads(raw_body)
    return parsed if isinstance(parsed, dict) else {"ok": response.status_code < 400, "data": parsed}


def _normalize_and_validate_params(
    *,
    analysis_mode: str,
    start_date: date,
    end_date: Optional[date],
    metrics: List[str],
    north_three_scope: Optional[str],
) -> Tuple[str, date, date, List[str], Optional[str]]:
    mode = str(analysis_mode or "daily").strip().lower()
    if mode not in ("daily", "range"):
        raise HTTPException(status_code=422, detail="analysis_mode 仅支持 'daily' 或 'range'")

    effective_end = end_date or start_date
    if effective_end < start_date:
        raise HTTPException(status_code=422, detail="end_date 不能早于 start_date")

    span_days = (effective_end - start_date).days + 1
    if span_days > MAX_RANGE_DAYS:
        raise HTTPException(
            status_code=422,
            detail=f"单次查询日期跨度不能超过 {MAX_RANGE_DAYS} 天（当前 {span_days} 天），请分段查询",
        )

    cleaned_metrics: List[str] = []
    seen_metrics: Set[str] = set()
    for item in metrics or []:
        key = str(item or "").strip()
        if not key or key in seen_metrics:
            continue
        seen_metrics.add(key)
        cleaned_metrics.append(key)
    if not cleaned_metrics:
        raise HTTPException(status_code=422, detail="至少需要指定一个有效的指标键名")
    if len(cleaned_metrics) > MAX_METRICS_PER_QUERY:
        raise HTTPException(
            status_code=422,
            detail=f"单次查询指标数量不能超过 {MAX_METRICS_PER_QUERY} 个（当前 {len(cleaned_metrics)} 个）",
        )

    normalized_scope = None
    if north_three_scope is not None and str(north_three_scope).strip():
        raw_scope = str(north_three_scope).strip().lower()
        if raw_scope not in ("include", "exclude"):
            raise HTTPException(
                status_code=422,
                detail="north_three_scope 仅支持 'include'、'exclude' 或留空",
            )
        normalized_scope = normalize_north_three_scope(raw_scope)

    return mode, start_date, effective_end, cleaned_metrics, normalized_scope


def _strip_timeline_if_needed(body: Dict[str, Any], include_timeline: bool) -> Dict[str, Any]:
    if include_timeline:
        return body
    rows = body.get("rows")
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict) and "timeline" in row:
                row.pop("timeline", None)
    return body


def _query_available_date_bounds() -> Dict[str, Optional[str]]:
    min_date: Optional[str] = None
    max_date: Optional[str] = None
    try:
        with SessionLocal() as db:
            row = db.execute(
                text("SELECT MIN(date) AS min_date, MAX(date) AS max_date FROM daily_basic_data WHERE date IS NOT NULL")
            ).mappings().first()
            if row:
                if row.get("min_date") is not None:
                    min_date = row["min_date"].isoformat()
                if row.get("max_date") is not None:
                    max_date = row["max_date"].isoformat()
    except Exception:
        min_date = None
        max_date = None

    latest_published: Optional[str] = None
    try:
        published = workflow_status_manager.list_published_dates(PROJECT_KEY)
        if published:
            latest_published = published[0]
    except Exception:
        latest_published = None

    return {
        "min_date": min_date,
        "max_date": max_date,
        "latest_published_date": latest_published,
    }


def _build_reader_meta(
    *,
    access: DataReaderAccessContext,
    north_three_scope: Optional[str],
    include_timeline: bool,
) -> Dict[str, Any]:
    policy = resolve_scope_policy(PROJECT_KEY, north_three_scope=north_three_scope)
    return {
        "project_key": PROJECT_KEY,
        "read_only": True,
        "auth_type": access.auth_type,
        "unit_scope_mode": policy.mode,
        "unit_scope_cutoff_date": policy.cutoff_date.isoformat() if policy.cutoff_date else None,
        "requested_north_three_scope": north_three_scope,
        "include_timeline": include_timeline,
        "limits": {
            "max_range_days": MAX_RANGE_DAYS,
            "max_metrics_per_query": MAX_METRICS_PER_QUERY,
            "max_units_per_batch": MAX_UNITS_PER_BATCH,
        },
    }


@public_router.get("/schema", summary="读取日报数据分析目录（单位、指标、口径与可用日期范围）")
def read_data_analysis_schema(
    config: Optional[str] = Query(
        default=None,
        description="可选配置文件路径（相对 DATA_DIRECTORY），默认加载 数据结构_数据分析表.json",
    ),
    access: DataReaderAccessContext = Depends(require_data_reader_access),
) -> Dict[str, Any]:
    schema_payload = _load_schema_or_raise(config)
    unit_scope_cfg = get_unit_scope_config(PROJECT_KEY)
    date_bounds = _query_available_date_bounds()

    return {
        "ok": True,
        "project_key": PROJECT_KEY,
        "config_path": schema_payload.get("config_path"),
        "unit_options": schema_payload.get("unit_options") or [],
        "display_unit_keys": schema_payload.get("display_unit_keys") or [],
        "display_unit_options": schema_payload.get("display_unit_options") or [],
        "metric_groups": schema_payload.get("metric_groups") or [],
        "metric_decimals": schema_payload.get("metric_decimals") or {},
        "analysis_modes": schema_payload.get("analysis_modes") or [],
        "unit_scope": unit_scope_cfg,
        "available_dates": date_bounds,
        "reader_meta": _build_reader_meta(
            access=access,
            north_three_scope=None,
            include_timeline=True,
        ),
    }


@public_router.post("/query", summary="读取单单位日报数据分析结果（严格只读）")
def read_data_analysis_query(
    payload: DataReaderQueryPayload,
    access: DataReaderAccessContext = Depends(require_data_reader_access),
) -> JSONResponse:
    mode, start_date, end_date, cleaned_metrics, normalized_scope = _normalize_and_validate_params(
        analysis_mode=payload.analysis_mode,
        start_date=payload.start_date,
        end_date=payload.end_date,
        metrics=payload.metrics,
        north_three_scope=payload.north_three_scope,
    )
    schema_payload = _load_schema_or_raise(payload.config)

    unit_key = str(payload.unit_key or "").strip()
    unit_dict = schema_payload.get("unit_dict") or {}
    if unit_key not in unit_dict:
        raise HTTPException(
            status_code=400,
            detail=f"未知单位键名: {unit_key}，请先调用 /data-reader/schema 查看可用单位",
        )

    legacy_payload = legacy_full.DataAnalysisQueryPayload(
        unit_key=unit_key,
        metrics=cleaned_metrics,
        analysis_mode=mode,
        start_date=start_date,
        end_date=end_date,
        scope_key=payload.scope_key,
        schema_unit_key=payload.schema_unit_key,
        request_ai_report=False,
        profile=False,
        north_three_scope=normalized_scope,
    )
    response = legacy_full._execute_data_analysis_query_legacy(legacy_payload, schema_payload, None)
    body = _decode_json_response(response)
    if response.status_code < 400:
        _strip_timeline_if_needed(body, payload.include_timeline)
        body["reader_meta"] = _build_reader_meta(
            access=access,
            north_three_scope=normalized_scope,
            include_timeline=payload.include_timeline,
        )
    return JSONResponse(status_code=response.status_code, content=body)


@public_router.post("/query-batch", summary="批量读取多单位日报数据分析结果（严格只读）")
def read_data_analysis_query_batch(
    payload: DataReaderBatchQueryPayload,
    access: DataReaderAccessContext = Depends(require_data_reader_access),
) -> JSONResponse:
    mode, start_date, end_date, cleaned_metrics, normalized_scope = _normalize_and_validate_params(
        analysis_mode=payload.analysis_mode,
        start_date=payload.start_date,
        end_date=payload.end_date,
        metrics=payload.metrics,
        north_three_scope=payload.north_three_scope,
    )

    cleaned_units: List[str] = []
    seen_units: Set[str] = set()
    for item in payload.unit_keys or []:
        key = str(item or "").strip()
        if not key or key in seen_units:
            continue
        seen_units.add(key)
        cleaned_units.append(key)
    if not cleaned_units:
        raise HTTPException(status_code=422, detail="至少需要指定一个有效的单位键名")
    if len(cleaned_units) > MAX_UNITS_PER_BATCH:
        raise HTTPException(
            status_code=422,
            detail=f"批量查询单位数量不能超过 {MAX_UNITS_PER_BATCH} 个（当前 {len(cleaned_units)} 个）",
        )

    schema_payload = _load_schema_or_raise(payload.config)
    unit_dict = schema_payload.get("unit_dict") or {}
    invalid_units = [u for u in cleaned_units if u not in unit_dict]
    if invalid_units:
        raise HTTPException(
            status_code=400,
            detail=f"存在未知单位键名: {', '.join(invalid_units)}，请先调用 /data-reader/schema 查看可用单位",
        )

    batch_payload = legacy_full.DataAnalysisBatchQueryPayload(
        unit_keys=cleaned_units,
        metrics=cleaned_metrics,
        analysis_mode=mode,
        start_date=start_date,
        end_date=end_date,
        scope_key=payload.scope_key,
        schema_unit_key=payload.schema_unit_key,
        profile=False,
        north_three_scope=normalized_scope,
    )
    response = legacy_full._execute_data_analysis_batch_query(batch_payload, schema_payload)
    body = _decode_json_response(response)
    if response.status_code < 400:
        results = body.get("results")
        if isinstance(results, dict):
            for unit_body in results.values():
                if isinstance(unit_body, dict):
                    _strip_timeline_if_needed(unit_body, payload.include_timeline)
        body["reader_meta"] = _build_reader_meta(
            access=access,
            north_three_scope=normalized_scope,
            include_timeline=payload.include_timeline,
        )
    return JSONResponse(status_code=response.status_code, content=body)


__all__ = ["public_router", "require_data_reader_access"]
