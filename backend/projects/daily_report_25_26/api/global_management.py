# -*- coding: utf-8 -*-
"""
daily_report_25_26 全局管理控制台专有 API：
包含业务操作记录检索、全网提交物理时间戳与 24h 操作计数统计。
"""
from __future__ import annotations

from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from backend.services.auth_manager import AuthSession, get_current_session
from backend.services.heating_metrics.unit_scope import (
    get_unit_scope_config,
    save_unit_scope_config,
)
from backend.projects.daily_report_25_26.services.audit_log_service import (
    CLIENT_REPORTABLE_ACTIONS,
    PROJECT_KEY,
    log_session_operation,
    query_submission_logs,
)

router = APIRouter()
public_router = APIRouter()


class UnitScopeConfigPayload(BaseModel):
    """北部三家单位（金州、北方、金普）集团口径三态模式配置请求体。"""

    mode: str = Field(..., description="运行模式: normal | stop_report | comparable")
    cutoff_date: Optional[str] = Field(default="", description="截断生效业务日期 YYYY-MM-DD")
    stop_denom_mode: str = Field(default="max", description="停报模式跨T累计分母原则: max | min | weighted")


def _ensure_unit_scope_operator(session: AuthSession) -> None:
    is_admin = (
        session.group == "Global_admin"
        or bool(getattr(session.permissions.actions, "can_access_admin_console", False))
    )
    if not is_admin:
        raise HTTPException(status_code=403, detail="仅系统管理员可修改集团口径运行模式。")


@public_router.get("/global-management/unit-scope", summary="获取北部三家单位口径三态运行模式配置")
def get_global_unit_scope_config() -> Dict[str, Any]:
    cfg = get_unit_scope_config(PROJECT_KEY)
    return {"ok": True, "project_key": PROJECT_KEY, **cfg}


@router.post("/global-management/unit-scope", summary="保存北部三家单位口径三态运行模式配置")
def update_global_unit_scope_config(
    payload: UnitScopeConfigPayload,
    request: Request,
    session: AuthSession = Depends(get_current_session),
) -> Dict[str, Any]:
    _ensure_unit_scope_operator(session)
    try:
        updated = save_unit_scope_config(
            mode=payload.mode,
            cutoff_date=payload.cutoff_date,
            stop_denom_mode=payload.stop_denom_mode,
            project_key=PROJECT_KEY,
            updated_by=session.username,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    mode_labels = {
        "normal": "正常模式",
        "stop_report": "停报模式",
        "comparable": "可比模式",
    }
    denom_labels = {
        "max": "最大分母",
        "min": "最小分母",
        "weighted": "按日加权分母",
    }
    desc = f"切换集团口径运行模式为【{mode_labels.get(updated['mode'], updated['mode'])}】"
    if updated["mode"] != "normal" and updated.get("cutoff_date"):
        desc += f"，生效日期 T={updated['cutoff_date']}"
    if updated["mode"] == "stop_report":
        desc += f"，跨T分母原则={denom_labels.get(updated['stop_denom_mode'], updated['stop_denom_mode'])}"

    log_session_operation(
        session=session,
        action_type="UPDATE_CONFIG",
        action_desc=desc,
        request=request,
        unit="集团全局管理",
        resource_id="unit_scope",
        after_value=updated,
    )
    return {"ok": True, "project_key": PROJECT_KEY, "message": f"{desc}（注：请手动清除旧看板缓存以立即刷新）", **updated}


class ClientOperationLogPayload(BaseModel):
    """前端纯客户端导出/关键操作上报载荷。"""

    action_type: str = Field(..., min_length=1, max_length=64, description="操作类型（需在白名单内）")
    action_desc: str = Field(..., min_length=1, max_length=500, description="操作说明")
    resource_id: Optional[str] = Field(default=None, max_length=128, description="关联资源标识")
    unit: Optional[str] = Field(default=None, max_length=128, description="可选覆盖所属单位")
    after_value: Optional[Dict[str, Any]] = Field(default=None, description="附加结构化详情")


@router.post("/global-management/operation-logs", summary="上报前端纯客户端业务操作日志")
def record_client_operation_log(
    payload: ClientOperationLogPayload,
    request: Request,
    session: AuthSession = Depends(get_current_session),
) -> Dict[str, Any]:
    """
    接收浏览器端完成的纯前端导出动作（如看板 PDF、每日简报 PDF、展示表 Excel/截图），
    写入 logs.daily_report_operation_logs。
    """
    action_type = str(payload.action_type or "").strip()
    if action_type not in CLIENT_REPORTABLE_ACTIONS:
        raise HTTPException(status_code=422, detail=f"不支持的前端日志上报类型: {action_type}")

    log_session_operation(
        session=session,
        action_type=action_type,
        action_desc=str(payload.action_desc or "").strip(),
        request=request,
        unit=payload.unit,
        resource_id=str(payload.resource_id or "").strip() or None,
        after_value=payload.after_value,
    )
    return {"ok": True}


@router.get("/global-management/submission-logs", summary="读取业务操作记录")
def get_global_management_submission_logs(
    category: Optional[str] = Query(None, description="操作大类: submission | workflow | query"),
    entity_type: Optional[str] = Query(None, description="生产单位或主体分类"),
    action_type: Optional[str] = Query(None, description="具体操作行为类型"),
    operator: Optional[str] = Query(None, description="操作人/账号模糊查询"),
    start_date: Optional[str] = Query(None, description="开始日期 (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="结束日期 (YYYY-MM-DD)"),
    page: int = Query(1, ge=1, description="页码"),
    limit: int = Query(50, ge=1, le=200, description="每页条数"),
    session: AuthSession = Depends(get_current_session),
) -> Dict[str, Any]:
    """
    专门为全局管理中心提供业务操作记录列表与聚合看板指标。
    """
    offset = (page - 1) * limit
    result = query_submission_logs(
        category=category,
        entity_type=entity_type,
        action_type=action_type,
        operator=operator,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=offset,
    )

    return {
        "ok": True,
        "project_key": PROJECT_KEY,
        "total": result["total"],
        "page": page,
        "limit": limit,
        "latest_submitted_at": result.get("latest_submitted_at"),
        "recent_24h_count": result.get("recent_24h_count", 0),
        "submission_24h_count": result.get("submission_24h_count", 0),
        "workflow_24h_count": result.get("workflow_24h_count", 0),
        "query_24h_count": result.get("query_24h_count", 0),
        "rows": result["logs"],
    }
