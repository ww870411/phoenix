# -*- coding: utf-8 -*-
"""
智慧供热旁路精算与质检平台 —— 数据清洗与过滤透视 API
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.projects.smart_heating_platform.services.cleaning_audit_service import get_cleaning_pipeline_overview
from backend.services.auth_manager import AuthSession, get_current_session

router = APIRouter(prefix="/cleaning", tags=["smart_heating_platform_cleaning"])


def _require_admin(session: AuthSession) -> None:
    if session.group != "Global_admin":
        raise HTTPException(status_code=403, detail="数据清洗与过滤透视仅限 Global_admin 访问")


@router.get("/pipeline", summary="获取四大主体的数据清洗流水线、规则说明与命中对照明细")
def api_cleaning_pipeline(
    date: Optional[str] = Query(None, description="目标日期 YYYY-MM-DD（默认今日）"),
    hour: Optional[int] = Query(None, ge=0, le=23, description="可选小时 0~23；不传表示全天汇总"),
    day_mode: str = Query("net", description="全天统计口径: net(按最终能否出数) | strict(全天任一小时出错即计并在G层体现救回)"),
    session: AuthSession = Depends(get_current_session),
):
    """查询指定日期或单小时的原始输入、分层过滤清洗、兜底回退及最终阳面产出结构。"""
    _require_admin(session)
    if day_mode not in ("net", "strict"):
        raise HTTPException(status_code=400, detail="day_mode 仅支持 net 或 strict")
    try:
        data = get_cleaning_pipeline_overview(target_date_str=date, hour=hour, day_mode=day_mode)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"参数格式错误: {exc}") from exc
    return {"ok": True, "data": data}
