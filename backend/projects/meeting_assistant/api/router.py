# -*- coding: utf-8 -*-
"""会议助手项目路由（严格仅限 Global_admin 访问）。"""

from __future__ import annotations

from typing import Any, List, Optional, Union

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from backend.projects.meeting_assistant.services.speech_service import (
    create_entry,
    create_session,
    delete_entry,
    delete_session,
    get_meta,
    get_session_doc,
    import_speeches,
    query_entries,
    update_entry,
    update_session,
)
from backend.services.auth_manager import AuthSession, get_current_session, get_session_groups

router = APIRouter(tags=["meeting_assistant"])
public_router = None


def _require_global_admin(session: AuthSession) -> None:
    """严格校验会话属于 Global_admin 用户组。"""
    groups = get_session_groups(session)
    if session.group != "Global_admin" and "Global_admin" not in groups:
        raise HTTPException(status_code=403, detail="会议助手仅限 Global_admin 访问")


class SessionPayload(BaseModel):
    """新建/更新会议主记录请求体。"""

    meeting_date: Optional[str] = Field(None, description="会议日期 YYYY-MM-DD")
    meeting_title: Optional[str] = Field(None, max_length=120, description="会议名称")
    meeting_type: Optional[str] = Field(None, max_length=60, description="会议类型")
    target_unit: Optional[str] = Field(None, max_length=80, description="主对象/被调研单位")
    raw_markdown: Optional[str] = Field(None, description="原始语录整理稿")
    notes: Optional[str] = Field(None, description="备注")


class EntryCreatePayload(BaseModel):
    """新增单条语录请求体。"""

    session_id: Optional[int] = Field(None, description="已有会议 ID")
    meeting_date: Optional[str] = Field(None, description="新会议日期 YYYY-MM-DD")
    meeting_title: Optional[str] = Field(None, max_length=120, description="新会议名称")
    meeting_type: Optional[str] = Field(None, max_length=60, description="新会议类型")
    target_unit: Optional[str] = Field(None, max_length=80, description="新会议对象")
    seq: Optional[int] = Field(None, description="会内顺序")
    speaker: str = Field("王总", max_length=40, description="发言人")
    section_title: str = Field("", max_length=160, description="所属议题小标题")
    quote: str = Field(..., min_length=1, description="完整原话")
    is_golden: bool = Field(False, description="是否为金句")
    golden_line: str = Field("", description="金句短摘录")
    topics: Union[List[str], str] = Field(default_factory=list, description="主题短标签")
    units: Union[List[str], str] = Field(default_factory=list, description="涉及单位简称")
    note: str = Field("", description="补充备注")


class EntryUpdatePayload(BaseModel):
    """局部更新单条语录请求体。"""

    seq: Optional[int] = Field(None, description="会内顺序")
    speaker: Optional[str] = Field(None, max_length=40, description="发言人")
    section_title: Optional[str] = Field(None, max_length=160, description="所属议题小标题")
    quote: Optional[str] = Field(None, description="完整原话")
    is_golden: Optional[bool] = Field(None, description="是否为金句")
    golden_line: Optional[str] = Field(None, description="金句短摘录")
    topics: Optional[Union[List[str], str]] = Field(None, description="主题短标签")
    units: Optional[Union[List[str], str]] = Field(None, description="涉及单位简称")
    note: Optional[str] = Field(None, description="补充备注")


class ImportSpeechesRequest(BaseModel):
    """批量 JSON 导入语录请求体。"""

    data: Any = Field(..., description="单个会议对象或会议对象数组")
    replace_existing: bool = Field(False, description="同场会议已存在时是否先清空旧条目再重写")


@router.get("/speeches/meta", summary="获取讲话记录筛选项与统计元数据")
def api_get_speeches_meta(session: AuthSession = Depends(get_current_session)):
    _require_global_admin(session)
    return {"ok": True, **get_meta()}


@router.get("/speeches/entries", summary="多维查询讲话记录与金句速览")
def api_query_speech_entries(
    only_golden: bool = Query(False, description="仅看金句"),
    session_id: Optional[int] = Query(None, description="按单场会议筛选（向后兼容）"),
    session_ids: Optional[str] = Query(None, description="按多场会议筛选（逗号分隔 ID）"),
    speaker: Optional[str] = Query(None, description="按发言人筛选"),
    topic: Optional[str] = Query(None, description="按主题短标签筛选"),
    unit: Optional[str] = Query(None, description="按单位简称筛选"),
    keyword: Optional[str] = Query(None, description="全文关键词搜索"),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: AuthSession = Depends(get_current_session),
):
    _require_global_admin(session)
    parsed_session_ids: List[int] = []
    if session_ids:
        for part in session_ids.split(","):
            s = part.strip()
            if s.isdigit() and int(s) > 0:
                val = int(s)
                if val not in parsed_session_ids:
                    parsed_session_ids.append(val)
    result = query_entries(
        only_golden=only_golden,
        session_id=session_id,
        session_ids=parsed_session_ids or None,
        speaker=speaker,
        topic=topic,
        unit=unit,
        keyword=keyword,
        limit=limit,
        offset=offset,
    )
    return {"ok": True, **result}


@router.get("/speeches/sessions/{session_id}/doc", summary="获取指定会议完整纪要文本")
def api_get_session_doc(
    session_id: int,
    session: AuthSession = Depends(get_current_session),
):
    _require_global_admin(session)
    try:
        doc = get_session_doc(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "doc": doc}


@router.post("/speeches/sessions", summary="新建会议主记录")
def api_create_session(
    payload: SessionPayload = Body(...),
    session: AuthSession = Depends(get_current_session),
):
    _require_global_admin(session)
    try:
        item = create_session(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "session": item}


@router.put("/speeches/sessions/{session_id}", summary="更新会议主记录")
def api_update_session(
    session_id: int,
    payload: SessionPayload = Body(...),
    session: AuthSession = Depends(get_current_session),
):
    _require_global_admin(session)
    try:
        item = update_session(session_id, payload.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "session": item}


@router.delete("/speeches/sessions/{session_id}", summary="删除会议及其全部语录")
def api_delete_session(
    session_id: int,
    session: AuthSession = Depends(get_current_session),
):
    _require_global_admin(session)
    try:
        delete_session(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True}


@router.post("/speeches/entries", summary="新增单条讲话语录")
def api_create_entry(
    payload: EntryCreatePayload = Body(...),
    session: AuthSession = Depends(get_current_session),
):
    _require_global_admin(session)
    try:
        item = create_entry(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "entry": item}


@router.put("/speeches/entries/{entry_id}", summary="更新单条讲话语录")
def api_update_entry(
    entry_id: int,
    payload: EntryUpdatePayload = Body(...),
    session: AuthSession = Depends(get_current_session),
):
    _require_global_admin(session)
    try:
        item = update_entry(entry_id, payload.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "entry": item}


@router.delete("/speeches/entries/{entry_id}", summary="删除单条讲话语录")
def api_delete_entry(
    entry_id: int,
    session: AuthSession = Depends(get_current_session),
):
    _require_global_admin(session)
    try:
        delete_entry(entry_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True}


@router.post("/speeches/import", summary="批量 JSON 导入会议与语录")
def api_import_speeches(
    payload: ImportSpeechesRequest = Body(...),
    session: AuthSession = Depends(get_current_session),
):
    _require_global_admin(session)
    try:
        result = import_speeches(payload.data, replace_existing=payload.replace_existing)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, **result}
