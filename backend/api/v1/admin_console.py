# -*- coding: utf-8 -*-
"""全局管理后台接口。"""

from __future__ import annotations

import ipaddress
import logging
import json
import platform
import re
import shutil
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import quote, urlparse

import threading
import uuid
import os

import httpx
from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from backend.config import DATA_DIRECTORY
from backend.db.database_daily_report_25_26 import SessionLocal
from backend.services import audit_log
from backend.services import ai_runtime
from backend.services import dashboard_cache
from backend.services import r2_backup
from backend.services.auth_manager import AuthSession, auth_manager, get_current_session
from backend.services.dashboard_cache_job import cache_publish_job_manager
from backend.services.dashboard_expression import evaluate_dashboard
from backend.services.project_data_paths import resolve_project_list_path
from backend.projects.daily_report_25_26.api.dashboard import PROJECT_KEY
from backend.projects.daily_report_25_26.api.legacy_full import (
    _can_manage_ai_settings,
    _ensure_manage_ai_settings_permission,
    _ensure_manage_validation_permission,
    _load_master_validation_config,
    _persist_ai_settings,
    _persist_master_validation_switch,
    _safe_read_ai_settings,
)


logger = logging.getLogger(__name__)
router = APIRouter(tags=["admin"])
DATA_ROOT = Path(DATA_DIRECTORY).resolve()
APP_START_TS = time.time()
MONTHLY_DATA_SHOW_PROJECT_KEY = "monthly_data_show"
MONTHLY_DATA_SHOW_QUERY_TOOL_PAGE_KEY = "projects_monthly_data_show_query_tool"
MAX_EDITABLE_FILE_SIZE = 2 * 1024 * 1024  # 2MB
EDITABLE_EXTENSIONS = {
    ".json",
    ".md",
    ".txt",
    ".html",
    ".htm",
    ".yaml",
    ".yml",
    ".ini",
    ".toml",
    ".py",
    ".js",
    ".ts",
    ".vue",
    ".css",
    ".sql",
    ".csv",
}
IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class DbTableQueryPayload(BaseModel):
    table: str
    limit: int = Field(default=200, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)
    search: str = ""
    filters: List[Dict[str, Any]] = Field(default_factory=list)
    order_by: str = ""
    order_dir: str = "asc"


class DbTableBatchUpdatePayload(BaseModel):
    table: str
    updates: List[Dict[str, Any]] = Field(default_factory=list)


class ValidationSwitchPayload(BaseModel):
    validation_enabled: bool


class SubmitPermissionPayload(BaseModel):
    group_name: str
    can_submit: bool


class GroupPageAccessPayload(BaseModel):
    group_name: str
    has_access: bool


class AiSettingsPayload(BaseModel):
    api_keys: List[str] = Field(default_factory=list)
    model: str = ""
    provider: Optional[str] = "gemini"
    newapi_base_url: Optional[str] = None
    newapi_api_keys: Optional[List[str]] = None
    newapi_model: Optional[str] = None
    newapi_backup_models: Optional[List[str]] = None
    providers: Optional[List[Dict[str, Any]]] = None
    active_provider_id: Optional[str] = None
    instruction_daily: Optional[str] = None
    instruction: Optional[str] = None
    instruction_monthly: Optional[str] = None
    report_mode: str = "full"
    enable_validation: bool = True
    allow_non_admin_report: bool = False
    show_chat_bubble: bool = True


class AiSettingsConnectionTestPayload(BaseModel):
    provider: Optional[str] = "gemini"
    api_keys: Optional[List[str]] = None
    model: Optional[str] = None
    newapi_base_url: Optional[str] = None
    newapi_api_keys: Optional[List[str]] = None
    newapi_model: Optional[str] = None
    providers: Optional[List[Dict[str, Any]]] = None
    active_provider_id: Optional[str] = None


class FileSavePayload(BaseModel):
    path: str
    content: str


class AuditEventPayload(BaseModel):
    category: str = "ui"
    action: str
    page: str = ""
    target: str = ""
    detail: Dict[str, Any] = Field(default_factory=dict)
    ts: str = ""
    os_name: str = ""
    browser_info: str = ""
    gpu_renderer: str = ""
    screen_resolution: str = ""
    cpu_cores: Optional[int] = None
    device_memory: Optional[float] = None


class AuditBatchPayload(BaseModel):
    events: List[AuditEventPayload] = Field(default_factory=list)


class SuperExecPayload(BaseModel):
    command: str
    cwd: str = ""
    timeout_seconds: int = 20


class SuperFileWritePayload(BaseModel):
    path: str
    content: str


class SuperMkdirPayload(BaseModel):
    path: str


class SuperMovePayload(BaseModel):
    source: str
    destination: str


def _is_safe_identifier(name: str) -> bool:
    return bool(IDENTIFIER_PATTERN.fullmatch(str(name or "").strip()))


def _parse_schema_and_table(raw_name: str) -> tuple[str, str]:
    clean_name = str(raw_name or "").strip()
    if "." in clean_name:
        parts = clean_name.split(".", 1)
        return parts[0], parts[1]
    return "public", clean_name


def _quote_identifier(name: str) -> str:
    raw = str(name or "").strip()
    if "." in raw:
        schema_part, table_part = _parse_schema_and_table(raw)
        if not _is_safe_identifier(schema_part) or not _is_safe_identifier(table_part):
            raise HTTPException(status_code=400, detail=f"非法标识符：{raw}")
        return f'"{schema_part}"."{table_part}"'
    if not _is_safe_identifier(raw):
        raise HTTPException(status_code=400, detail=f"非法标识符：{raw}")
    return f'"{raw}"'


def _to_json_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    return value


def _load_table_meta(db, table: str) -> Dict[str, Any]:
    safe_table = str(table or "").strip()
    schema_name, table_name = _parse_schema_and_table(safe_table)
    if not _is_safe_identifier(schema_name) or not _is_safe_identifier(table_name):
        raise HTTPException(status_code=400, detail="表名不合法。")

    columns_sql = text(
        """
        SELECT
            c.column_name,
            c.data_type
        FROM information_schema.columns c
        WHERE c.table_schema = :schema
          AND c.table_name = :table
        ORDER BY c.ordinal_position
        """
    )
    columns_rows = db.execute(columns_sql, {"schema": schema_name, "table": table_name}).mappings().all()
    if not columns_rows:
        raise HTTPException(status_code=404, detail="数据表不存在或无字段。")
    columns = [
        {"name": str(row.get("column_name") or ""), "data_type": str(row.get("data_type") or "")}
        for row in columns_rows
    ]
    column_names = [col["name"] for col in columns if col["name"]]

    pk_sql = text(
        """
        SELECT a.attname AS column_name
        FROM pg_index i
        JOIN pg_class t ON t.oid = i.indrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = ANY(i.indkey)
        WHERE n.nspname = :schema
          AND t.relname = :table
          AND i.indisprimary
        ORDER BY array_position(i.indkey, a.attnum)
        """
    )
    pk_rows = db.execute(pk_sql, {"schema": schema_name, "table": table_name}).mappings().all()
    pk_columns = [str(row.get("column_name") or "") for row in pk_rows if row.get("column_name")]
    full_table = f"{schema_name}.{table_name}" if schema_name != "public" else table_name
    return {
        "table": full_table,
        "raw_table": table_name,
        "schema": schema_name,
        "columns": columns,
        "column_names": column_names,
        "pk_columns": pk_columns,
    }


def _ensure_admin_console_access(session: AuthSession) -> None:
    if not session.permissions.actions.can_access_admin_console:
        raise HTTPException(status_code=403, detail="当前账号无全局后台访问权限。")


def _extract_forwarded_client_ip(request: Request) -> str:
    x_forwarded_for = str(request.headers.get("x-forwarded-for") or "").strip()
    if x_forwarded_for:
        # X-Forwarded-For: client, proxy1, proxy2
        first_ip = x_forwarded_for.split(",")[0].strip()
        if first_ip:
            return first_ip
    x_real_ip = str(request.headers.get("x-real-ip") or "").strip()
    if x_real_ip:
        return x_real_ip
    return ""


def _normalize_ip(raw_ip: str) -> str:
    text = str(raw_ip or "").strip()
    if not text:
        return ""
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        return text


def _resolve_client_ip(request: Request) -> str:
    forwarded_ip = _normalize_ip(_extract_forwarded_client_ip(request))
    if forwarded_ip:
        return forwarded_ip
    direct_ip = request.client.host if request.client else ""
    return _normalize_ip(direct_ip)


def _ensure_cache_operator(session: AuthSession) -> None:
    actions = session.get_project_action_flags(PROJECT_KEY)
    if not bool(actions.can_publish):
        raise HTTPException(status_code=403, detail="当前账号无缓存管理权限。")


def _resolve_safe_data_path(relative_path: str) -> Path:
    raw = str(relative_path or "").strip()
    if not raw:
        raise HTTPException(status_code=400, detail="缺少文件路径。")
    path_obj = Path(raw)
    if path_obj.is_absolute():
        raise HTTPException(status_code=400, detail="文件路径必须是 backend_data 下的相对路径。")
    resolved = (DATA_ROOT / path_obj).resolve()
    try:
        resolved.relative_to(DATA_ROOT)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="不允许访问 backend_data 目录外文件。") from exc
    return resolved


def _normalize_upload_filename(filename: str) -> str:
    normalized = Path(str(filename or "").strip()).name
    if not normalized:
        raise HTTPException(status_code=400, detail="上传文件名不能为空。")
    suffix = Path(normalized).suffix.lower()
    if suffix not in EDITABLE_EXTENSIONS:
        allowed = ", ".join(sorted(EDITABLE_EXTENSIONS))
        raise HTTPException(status_code=400, detail=f"仅允许上传以下可编辑文件：{allowed}")
    return normalized


def _load_project_entries() -> Dict[str, Dict[str, Any]]:
    path = resolve_project_list_path()
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    if not isinstance(raw, dict):
        return {}
    entries: Dict[str, Dict[str, Any]] = {}
    for key, value in raw.items():
        if isinstance(key, str) and isinstance(value, dict):
            entries[key] = value
    return entries


def _mask_api_key(raw_key: str) -> str:
    key = str(raw_key or "").strip()
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}***{key[-4:]}"


def _collect_ai_settings_summary() -> Dict[str, Any]:
    settings = _safe_read_ai_settings()
    raw_keys = settings.get("api_keys")
    api_keys: List[str] = raw_keys if isinstance(raw_keys, list) else []
    raw_newapi_keys = settings.get("newapi_api_keys")
    newapi_api_keys: List[str] = raw_newapi_keys if isinstance(raw_newapi_keys, list) else []
    provider = str(settings.get("provider") or "gemini").strip().lower()
    if provider not in {"gemini", "newapi"}:
        provider = "gemini"
    providers_raw = settings.get("providers")
    providers = providers_raw if isinstance(providers_raw, list) else []
    active_provider_id = str(settings.get("active_provider_id") or "").strip()
    active_provider = None
    for item in providers:
        if not isinstance(item, dict):
            continue
        if str(item.get("id") or "") == active_provider_id:
            active_provider = item
            break
    return {
        "provider": provider,
        "providers_count": len([p for p in providers if isinstance(p, dict)]),
        "active_provider_id": active_provider_id,
        "active_provider_name": str((active_provider or {}).get("name") or ""),
        "model": str(settings.get("model") or ""),
        "newapi_model": str(settings.get("newapi_model") or ""),
        "newapi_base_url": str(settings.get("newapi_base_url") or ""),
        "report_mode": str(settings.get("report_mode") or "full"),
        "enable_validation": bool(settings.get("enable_validation", True)),
        "allow_non_admin_report": bool(settings.get("allow_non_admin_report", False)),
        "api_key_count": len([item for item in api_keys if str(item or "").strip()]),
        "newapi_api_key_count": len([item for item in newapi_api_keys if str(item or "").strip()]),
        "api_keys_masked": [_mask_api_key(item) for item in api_keys[:3]],
        "newapi_api_keys_masked": [_mask_api_key(item) for item in newapi_api_keys[:3]],
    }


def _collect_system_metrics() -> Dict[str, Any]:
    now = datetime.now(timezone.utc).astimezone().isoformat()
    result: Dict[str, Any] = {
        "timestamp": now,
        "uptime_seconds": max(0, int(time.time() - APP_START_TS)),
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        "cpu": {"percent": None, "logical_cores": None, "physical_cores": None},
        "memory": {"total_bytes": None, "used_bytes": None, "percent": None},
        "disk": {"total_bytes": None, "used_bytes": None, "percent": None},
        "process": {
            "pid": None,
            "cpu_percent": None,
            "memory_rss_bytes": None,
            "threads": None,
            "open_files": None,
        },
        "metrics_provider": "stdlib_fallback",
    }
    try:
        import psutil  # type: ignore

        cpu_percent = psutil.cpu_percent(interval=0.1)
        vm = psutil.virtual_memory()
        disk = psutil.disk_usage("/")
        proc = psutil.Process()
        with proc.oneshot():
            proc_cpu = proc.cpu_percent(interval=0.0)
            proc_mem = proc.memory_info().rss
            proc_threads = proc.num_threads()
            try:
                proc_open_files = len(proc.open_files())
            except Exception:
                proc_open_files = None
        result["cpu"] = {
            "percent": round(float(cpu_percent), 2),
            "logical_cores": psutil.cpu_count(logical=True),
            "physical_cores": psutil.cpu_count(logical=False),
        }
        result["memory"] = {
            "total_bytes": int(vm.total),
            "used_bytes": int(vm.used),
            "percent": round(float(vm.percent), 2),
        }
        result["disk"] = {
            "total_bytes": int(disk.total),
            "used_bytes": int(disk.used),
            "percent": round(float(disk.percent), 2),
        }
        result["process"] = {
            "pid": int(proc.pid),
            "cpu_percent": round(float(proc_cpu), 2),
            "memory_rss_bytes": int(proc_mem),
            "threads": int(proc_threads),
            "open_files": proc_open_files if proc_open_files is None else int(proc_open_files),
        }
        result["metrics_provider"] = "psutil"
    except Exception:
        pass
    return result


def _normalize_local_path(path: str) -> Path:
    raw = str(path or "").strip()
    if not raw:
        raise HTTPException(status_code=400, detail="缺少路径参数。")
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        candidate = (Path.cwd() / candidate).resolve()
    else:
        candidate = candidate.resolve()
    return candidate


def _render_local_path(path_obj: Path) -> str:
    return str(path_obj)


def _exec_local_command(command: str, cwd: str, timeout_seconds: int) -> Dict[str, Any]:
    try:
        completed = subprocess.run(
            command,
            shell=True,
            cwd=(str(_normalize_local_path(cwd)) if str(cwd or "").strip() else None),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
        )
        return {
            "ok": True,
            "timeout": False,
            "stdout": completed.stdout or "",
            "stderr": completed.stderr or "",
            "returncode": int(completed.returncode),
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "ok": False,
            "timeout": True,
            "stdout": str(exc.stdout or ""),
            "stderr": str(exc.stderr or ""),
            "returncode": None,
        }
    except Exception as exc:
        return {
            "ok": False,
            "timeout": False,
            "stdout": "",
            "stderr": str(exc),
            "returncode": None,
        }


@router.get("/admin/overview", summary="获取全局管理后台概览")
def get_admin_overview(
    session: AuthSession = Depends(get_current_session),
    project_key: str = Query(default=PROJECT_KEY),
):
    _ensure_admin_console_access(session)
    normalized_project_key = str(project_key or "").strip()
    if normalized_project_key != PROJECT_KEY:
        return {
            "ok": True,
            "project_key": normalized_project_key,
            "supported": False,
            "message": "当前项目后台设定暂未接入。",
        }
    actions = session.get_project_action_flags(PROJECT_KEY)
    can_manage_validation = bool(actions.can_manage_validation)
    can_manage_ai = bool(_can_manage_ai_settings(session))
    can_publish = bool(actions.can_publish)

    validation_enabled = None
    if can_manage_validation:
        validation_enabled, _ = _load_master_validation_config()

    ai_settings_summary = None
    if can_manage_ai:
        ai_settings_summary = _collect_ai_settings_summary()

    cache_status = None
    cache_publish_job = None
    if can_publish:
        cache_status = dashboard_cache.get_cache_status(PROJECT_KEY)
        cache_publish_job = cache_publish_job_manager.snapshot(PROJECT_KEY)

    return {
        "ok": True,
        "project_key": PROJECT_KEY,
        "supported": True,
        "actions": {
            "can_manage_validation": can_manage_validation,
            "can_manage_ai_settings": can_manage_ai,
            "can_publish_cache": can_publish,
            "can_manage_submit_permissions": True,
        },
        "validation": {"master_enabled": validation_enabled},
        "ai_settings": ai_settings_summary,
        "dashboard_cache": cache_status,
        "cache_publish_job": cache_publish_job,
    }


@router.get("/admin/projects", summary="获取项目后台设定列表")
def list_admin_projects(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    entries = _load_project_entries()
    projects: List[Dict[str, str]] = []
    for project_key, cfg in entries.items():
        raw_name = (
            cfg.get("project_name")
            or cfg.get("项目名称")
            or cfg.get("名称")
            or project_key
        )
        try:
            from backend.services.heating_season_service import format_project_display_name
            project_name = format_project_display_name(project_key, str(raw_name))
        except Exception:
            project_name = str(raw_name)
        projects.append(
            {
                "project_key": project_key,
                "project_name": str(project_name),
            }
        )
    if not projects:
        projects = [{"project_key": PROJECT_KEY, "project_name": "2025-2026供暖期生产日报"}]
    return {"ok": True, "projects": projects}


@router.get("/admin/projects/{project_key}/submit-permissions", summary="获取项目提交权限列表")
def list_project_submit_permissions(
    project_key: str,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    normalized_project_key = str(project_key or "").strip()
    if normalized_project_key != PROJECT_KEY:
        raise HTTPException(status_code=400, detail="当前仅支持日报项目提交权限管理。")
    return {
        "ok": True,
        "project_key": normalized_project_key,
        "groups": auth_manager.list_project_submit_groups(normalized_project_key),
    }


@router.post("/admin/projects/{project_key}/submit-permissions", summary="更新用户组项目提交权限")
def update_project_submit_permission(
    project_key: str,
    payload: SubmitPermissionPayload,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    normalized_project_key = str(project_key or "").strip()
    if normalized_project_key != PROJECT_KEY:
        raise HTTPException(status_code=400, detail="当前仅支持日报项目提交权限管理。")
    updated = auth_manager.update_group_project_action(
        group_name=payload.group_name,
        project_key=normalized_project_key,
        action_key="can_submit",
        enabled=payload.can_submit,
    )
    return {
        "ok": True,
        "project_key": normalized_project_key,
        **updated,
    }


@router.get("/admin/projects/{project_key}/page-access-groups", summary="获取项目页面访问用户组列表")
def list_project_page_access_groups(
    project_key: str,
    page_key: str = Query(..., description="页面访问权限键"),
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    normalized_project_key = str(project_key or "").strip()
    normalized_page_key = str(page_key or "").strip()
    if normalized_project_key != MONTHLY_DATA_SHOW_PROJECT_KEY:
        raise HTTPException(status_code=400, detail="当前仅支持月度查询页访问权限管理。")
    if normalized_page_key != MONTHLY_DATA_SHOW_QUERY_TOOL_PAGE_KEY:
        raise HTTPException(status_code=400, detail="当前仅支持月度查询工具页面访问权限管理。")
    return {
        "ok": True,
        "project_key": normalized_project_key,
        "page_key": normalized_page_key,
        "groups": auth_manager.list_group_page_access(normalized_project_key, normalized_page_key),
    }


@router.post("/admin/projects/{project_key}/page-access-groups", summary="更新项目页面访问用户组权限")
def update_project_page_access_group(
    project_key: str,
    payload: GroupPageAccessPayload,
    page_key: str = Query(..., description="页面访问权限键"),
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    normalized_project_key = str(project_key or "").strip()
    normalized_page_key = str(page_key or "").strip()
    if normalized_project_key != MONTHLY_DATA_SHOW_PROJECT_KEY:
        raise HTTPException(status_code=400, detail="当前仅支持月度查询页访问权限管理。")
    if normalized_page_key != MONTHLY_DATA_SHOW_QUERY_TOOL_PAGE_KEY:
        raise HTTPException(status_code=400, detail="当前仅支持月度查询工具页面访问权限管理。")
    updated = auth_manager.update_group_page_access(
        group_name=payload.group_name,
        project_key=normalized_project_key,
        page_key=normalized_page_key,
        enabled=payload.has_access,
    )
    return {
        "ok": True,
        "project_key": normalized_project_key,
        "page_key": normalized_page_key,
        **updated,
    }


@router.get("/admin/files/directories", summary="列出 backend_data 子目录")
def list_backend_data_directories(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    if not DATA_ROOT.exists() or not DATA_ROOT.is_dir():
        raise HTTPException(status_code=500, detail="backend_data 目录不存在。")
    directories = [
        item.relative_to(DATA_ROOT).as_posix()
        for item in sorted(DATA_ROOT.rglob("*"), key=lambda p: str(p).lower())
        if item.is_dir()
    ]
    return {"ok": True, "directories": directories}


@router.get("/admin/files", summary="列出目录下可编辑文件")
def list_backend_files(
    session: AuthSession = Depends(get_current_session),
    directory: str = Query(default=""),
):
    _ensure_admin_console_access(session)
    target = _resolve_safe_data_path(directory)
    if not target.exists() or not target.is_dir():
        raise HTTPException(status_code=404, detail="目录不存在。")
    files: List[Dict[str, str]] = []
    for file_path in sorted(target.rglob("*"), key=lambda p: str(p).lower()):
        if not file_path.is_file():
            continue
        if file_path.suffix.lower() not in EDITABLE_EXTENSIONS:
            continue
        if file_path.stat().st_size > MAX_EDITABLE_FILE_SIZE:
            continue
        rel_path = file_path.relative_to(DATA_ROOT).as_posix()
        files.append({"path": rel_path, "name": file_path.name})
    return {"ok": True, "directory": target.relative_to(DATA_ROOT).as_posix(), "files": files}


@router.get("/admin/files/content", summary="读取文件内容")
def read_backend_file_content(
    session: AuthSession = Depends(get_current_session),
    path: str = Query(...),
):
    _ensure_admin_console_access(session)
    target = _resolve_safe_data_path(path)
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="文件不存在。")
    if target.stat().st_size > MAX_EDITABLE_FILE_SIZE:
        raise HTTPException(status_code=400, detail="文件过大，不支持在线编辑。")
    try:
        content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="文件不是 UTF-8 文本，无法在线编辑。") from exc
    return {"ok": True, "path": target.relative_to(DATA_ROOT).as_posix(), "content": content}


@router.post("/admin/files/content", summary="保存文件内容")
def save_backend_file_content(
    payload: FileSavePayload,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    target = _resolve_safe_data_path(payload.path)
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="文件不存在。")
    encoded = payload.content.encode("utf-8")
    if len(encoded) > MAX_EDITABLE_FILE_SIZE:
        raise HTTPException(status_code=400, detail="文件内容过大，拒绝保存。")
    target.write_text(payload.content, encoding="utf-8")
    return {"ok": True, "path": target.relative_to(DATA_ROOT).as_posix(), "size": len(encoded)}


@router.post("/admin/files/upload", summary="上传后台可编辑文件")
async def upload_backend_file(
    session: AuthSession = Depends(get_current_session),
    directory: str = Query(default="", description="backend_data 下的目标目录相对路径"),
    file: UploadFile = File(..., description="待上传的可编辑文件"),
):
    _ensure_admin_console_access(session)
    target_dir = _resolve_safe_data_path(directory)
    if not target_dir.exists() or not target_dir.is_dir():
        raise HTTPException(status_code=404, detail="目标目录不存在。")
    if not file.filename:
        raise HTTPException(status_code=400, detail="上传文件名为空。")
    safe_name = _normalize_upload_filename(file.filename)
    target = (target_dir / safe_name).resolve()
    try:
        target.relative_to(target_dir.resolve())
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="不允许写入目标目录外文件。") from exc
    content = await file.read()
    if len(content) > MAX_EDITABLE_FILE_SIZE:
        raise HTTPException(status_code=400, detail="上传文件过大，拒绝写入。")
    try:
        content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="仅支持 UTF-8 文本文件上传。") from exc
    existed = target.exists()
    target.write_bytes(content)
    return {
        "ok": True,
        "path": target.relative_to(DATA_ROOT).as_posix(),
        "size": len(content),
        "overwritten": existed,
    }


@router.delete("/admin/files", summary="删除后台文件")
def delete_backend_file(
    session: AuthSession = Depends(get_current_session),
    path: str = Query(..., description="backend_data 下待删除文件的相对路径"),
):
    _ensure_admin_console_access(session)
    target = _resolve_safe_data_path(path)
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="文件不存在。")
    target.unlink()
    return {"ok": True, "path": target.relative_to(DATA_ROOT).as_posix()}


@router.delete("/admin/files/directories", summary="删除后台目录")
def delete_backend_directory(
    session: AuthSession = Depends(get_current_session),
    path: str = Query(..., description="backend_data 下待删除目录的相对路径"),
):
    _ensure_admin_console_access(session)
    target = _resolve_safe_data_path(path)
    if target == DATA_ROOT:
        raise HTTPException(status_code=400, detail="不允许删除 backend_data 根目录。")
    if not target.exists() or not target.is_dir():
        raise HTTPException(status_code=404, detail="目录不存在。")
    if any(target.iterdir()):
        raise HTTPException(status_code=400, detail="目录非空，请先删除目录内文件。")
    target.rmdir()
    return {"ok": True, "path": target.relative_to(DATA_ROOT).as_posix()}


@router.get("/admin/db/tables", summary="获取可编辑数据库表清单")
def list_database_tables(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    with SessionLocal() as db:
        url = db.get_bind().url
        db_host = str(url.host or "localhost")
        db_port = str(url.port or 5432)
        db_name = str(url.database or "phoenix")
        db_user = str(url.username or "postgres")

        db_info_stmt = text("SELECT current_database() AS db_name, version() AS db_version")
        db_info_row = db.execute(db_info_stmt).mappings().first() or {}
        real_db_name = str(db_info_row.get("db_name") or db_name)
        db_version_raw = str(db_info_row.get("db_version") or "")
        db_version_short = db_version_raw.split(",")[0] if db_version_raw else "PostgreSQL"

        stmt = text(
            """
            SELECT 
                t.table_schema, 
                t.table_name,
                COALESCE(c.reltuples::bigint, 0) AS estimated_rows,
                pg_size_pretty(pg_total_relation_size(quote_ident(t.table_schema) || '.' || quote_ident(t.table_name))) AS size_pretty
            FROM information_schema.tables t
            LEFT JOIN pg_class c ON c.relname = t.table_name
            LEFT JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = t.table_schema
            WHERE t.table_schema NOT IN ('pg_catalog', 'information_schema', 'pg_toast')
              AND t.table_type = 'BASE TABLE'
            ORDER BY t.table_schema, t.table_name
            """
        )
        rows = db.execute(stmt).mappings().all()

        tables: List[str] = []
        schemas_map: Dict[str, List[str]] = {}
        table_meta_map: Dict[str, Dict[str, Any]] = {}

        for row in rows:
            schema = str(row.get("table_schema") or "public")
            table_name = str(row.get("table_name") or "")
            if not table_name:
                continue
            full_name = f"{schema}.{table_name}" if schema != "public" else table_name

            try:
                real_count_stmt = text(f'SELECT count(*) FROM "{schema}"."{table_name}"')
                real_count = db.execute(real_count_stmt).scalar() or 0
            except Exception:
                real_count = int(row.get("estimated_rows") or 0)

            size_pretty = str(row.get("size_pretty") or "0 B")
            table_meta_map[full_name] = {
                "schema": schema,
                "table_name": table_name,
                "full_name": full_name,
                "row_count": real_count,
                "size_pretty": size_pretty,
            }

            tables.append(full_name)
            if schema not in schemas_map:
                schemas_map[schema] = []
            schemas_map[schema].append(table_name)

    return {
        "ok": True,
        "db_info": {
            "database_name": real_db_name,
            "host": db_host,
            "port": db_port,
            "user": db_user,
            "database_version": db_version_short,
            "total_tables": len(tables),
        },
        "tables": tables,
        "schemas": list(schemas_map.keys()),
        "schema_tables_map": schemas_map,
        "table_meta_map": table_meta_map,
    }



@router.post("/admin/db/table/query", summary="查询数据表内容")
def query_database_table(
    payload: DbTableQueryPayload,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    with SessionLocal() as db:
        meta = _load_table_meta(db, payload.table)
        table_ident = _quote_identifier(meta["table"])
        column_names = list(meta["column_names"])
        if not column_names:
            return {
                "ok": True,
                "table": meta["table"],
                "columns": meta["columns"],
                "pk_columns": meta["pk_columns"],
                "total": 0,
                "rows": [],
            }

        select_cols = ", ".join(_quote_identifier(name) for name in column_names)
        where_clauses: List[str] = []
        query_params: Dict[str, Any] = {"limit": int(payload.limit), "offset": int(payload.offset)}

        search_text = str(payload.search or "").strip()
        if search_text:
            search_param = f"%{search_text}%"
            search_parts: List[str] = []
            for idx, col in enumerate(column_names):
                param_name = f"search_{idx}"
                search_parts.append(f"CAST({_quote_identifier(col)} AS TEXT) ILIKE :{param_name}")
                query_params[param_name] = search_param
            if search_parts:
                where_clauses.append("(" + " OR ".join(search_parts) + ")")

        allowed_ops = {
            "eq",
            "ne",
            "contains",
            "starts_with",
            "ends_with",
            "gt",
            "gte",
            "lt",
            "lte",
            "is_null",
            "not_null",
        }
        for idx, item in enumerate(payload.filters or []):
            if not isinstance(item, dict):
                continue
            col_name = str(item.get("column") or "").strip()
            op = str(item.get("op") or "").strip().lower()
            raw_value = item.get("value")
            if not col_name or col_name not in column_names or op not in allowed_ops:
                continue
            ident = _quote_identifier(col_name)
            param_name = f"flt_{idx}"
            if op == "is_null":
                where_clauses.append(f"{ident} IS NULL")
                continue
            if op == "not_null":
                where_clauses.append(f"{ident} IS NOT NULL")
                continue
            if op == "eq":
                where_clauses.append(f"{ident} = :{param_name}")
                query_params[param_name] = raw_value
                continue
            if op == "ne":
                where_clauses.append(f"{ident} <> :{param_name}")
                query_params[param_name] = raw_value
                continue
            if op == "contains":
                where_clauses.append(f"CAST({ident} AS TEXT) ILIKE :{param_name}")
                query_params[param_name] = f"%{'' if raw_value is None else str(raw_value)}%"
                continue
            if op == "starts_with":
                where_clauses.append(f"CAST({ident} AS TEXT) ILIKE :{param_name}")
                query_params[param_name] = f"{'' if raw_value is None else str(raw_value)}%"
                continue
            if op == "ends_with":
                where_clauses.append(f"CAST({ident} AS TEXT) ILIKE :{param_name}")
                query_params[param_name] = f"%{'' if raw_value is None else str(raw_value)}"
                continue
            if op == "gt":
                where_clauses.append(f"{ident} > :{param_name}")
                query_params[param_name] = raw_value
                continue
            if op == "gte":
                where_clauses.append(f"{ident} >= :{param_name}")
                query_params[param_name] = raw_value
                continue
            if op == "lt":
                where_clauses.append(f"{ident} < :{param_name}")
                query_params[param_name] = raw_value
                continue
            if op == "lte":
                where_clauses.append(f"{ident} <= :{param_name}")
                query_params[param_name] = raw_value

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        order_by = str(payload.order_by or "").strip()
        order_dir = str(payload.order_dir or "asc").strip().lower()
        if order_by and order_by in column_names:
            order_cols = [order_by]
        else:
            order_cols = meta["pk_columns"] or column_names[:1]
        safe_order_dir = "DESC" if order_dir == "desc" else "ASC"
        order_sql = ", ".join(f"{_quote_identifier(name)} {safe_order_dir}" for name in order_cols)
        query_stmt = text(
            f"""
            SELECT {select_cols}
            FROM {table_ident}
            {where_sql}
            ORDER BY {order_sql}
            LIMIT :limit OFFSET :offset
            """
        )
        count_stmt = text(f"SELECT COUNT(*) AS total FROM {table_ident} {where_sql}")
        raw_rows = db.execute(query_stmt, query_params).mappings().all()
        total = int(db.execute(count_stmt, query_params).scalar() or 0)

    rows: List[Dict[str, Any]] = []
    for row in raw_rows:
        normalized: Dict[str, Any] = {}
        for col in column_names:
            normalized[col] = _to_json_value(row.get(col))
        rows.append(normalized)

    return {
        "ok": True,
        "table": meta["table"],
        "columns": meta["columns"],
        "pk_columns": meta["pk_columns"],
        "total": total,
        "limit": int(payload.limit),
        "offset": int(payload.offset),
        "rows": rows,
        "search": search_text,
        "order_by": order_by,
        "order_dir": safe_order_dir.lower(),
    }


@router.post("/admin/db/table/batch-update", summary="批量保存数据表修改")
def batch_update_database_table(
    payload: DbTableBatchUpdatePayload,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    updates = payload.updates if isinstance(payload.updates, list) else []
    if not updates:
        return {"ok": True, "updated": 0, "matched": 0, "skipped": 0, "failed": []}

    with SessionLocal() as db:
        meta = _load_table_meta(db, payload.table)
        table_ident = _quote_identifier(meta["table"])
        pk_columns = list(meta["pk_columns"])
        if not pk_columns:
            raise HTTPException(status_code=400, detail="该表没有主键，暂不支持在线保存修改。")
        all_columns = set(meta["column_names"])

        updated = 0
        matched = 0
        skipped = 0
        failed: List[Dict[str, Any]] = []

        for idx, item in enumerate(updates):
            key = item.get("key") if isinstance(item, dict) else None
            changes = item.get("changes") if isinstance(item, dict) else None
            if not isinstance(key, dict) or not isinstance(changes, dict):
                failed.append({"index": idx, "reason": "key/changes 结构错误"})
                continue
            missing_pk = [col for col in pk_columns if col not in key]
            if missing_pk:
                failed.append({"index": idx, "reason": f"主键缺失: {', '.join(missing_pk)}"})
                continue

            effective_changes: Dict[str, Any] = {}
            for col_name, value in changes.items():
                if col_name in pk_columns:
                    continue
                if col_name not in all_columns:
                    continue
                effective_changes[col_name] = value
            if not effective_changes:
                skipped += 1
                continue

            set_parts = []
            where_parts = []
            params: Dict[str, Any] = {}
            for col_name, value in effective_changes.items():
                param_name = f"set_{col_name}"
                set_parts.append(f"{_quote_identifier(col_name)} = :{param_name}")
                params[param_name] = value
            for pk_name in pk_columns:
                param_name = f"pk_{pk_name}"
                where_parts.append(f"{_quote_identifier(pk_name)} = :{param_name}")
                params[param_name] = key.get(pk_name)

            stmt = text(
                f"""
                UPDATE {table_ident}
                SET {', '.join(set_parts)}
                WHERE {' AND '.join(where_parts)}
                """
            )
            result = db.execute(stmt, params)
            affected = int(result.rowcount or 0)
            matched += affected
            if affected > 0:
                updated += 1

        db.commit()

    return {
        "ok": True,
        "table": meta["table"],
        "updated": updated,
        "matched": matched,
        "skipped": skipped,
        "failed": failed,
    }


@router.get("/admin/validation/master-switch", summary="获取全局校验总开关")
def get_validation_master_switch(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    _ensure_manage_validation_permission(session)
    flag, _ = _load_master_validation_config()
    return {"ok": True, "validation_enabled": flag}


@router.post("/admin/validation/master-switch", summary="更新全局校验总开关")
def update_validation_master_switch(
    payload: ValidationSwitchPayload,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    _ensure_manage_validation_permission(session)
    updated = _persist_master_validation_switch(payload.validation_enabled)
    return {"ok": True, "validation_enabled": updated}


@router.get("/admin/ai-settings", summary="获取全局 AI 设置")
def get_ai_settings(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    _ensure_manage_ai_settings_permission(session)
    settings = _safe_read_ai_settings()
    return {"ok": True, **settings}


@router.post("/admin/ai-settings", summary="更新全局 AI 设置")
def update_ai_settings(
    payload: AiSettingsPayload,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    _ensure_manage_ai_settings_permission(session)
    saved = _persist_ai_settings(
        payload.api_keys,
        payload.model.strip(),
        payload.provider,
        payload.newapi_base_url,
        payload.newapi_api_keys or [],
        payload.newapi_model,
        payload.newapi_backup_models or [],
        payload.providers,
        payload.active_provider_id,
        payload.instruction_daily.strip()
        if isinstance(payload.instruction_daily, str)
        else (payload.instruction.strip() if isinstance(payload.instruction, str) else None),
        payload.instruction_monthly.strip()
        if isinstance(payload.instruction_monthly, str)
        else None,
        payload.report_mode,
        payload.enable_validation,
        payload.allow_non_admin_report,
        payload.show_chat_bubble,
    )
    return {"ok": True, **saved}


@router.post("/admin/ai-settings/test", summary="测试全局 AI 连接")
def test_admin_ai_settings(
    payload: AiSettingsConnectionTestPayload,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    _ensure_manage_ai_settings_permission(session)
    try:
        result = ai_runtime.run_ai_connection_test(
            {
                "provider": payload.provider,
                "api_keys": payload.api_keys or [],
                "model": str(payload.model or ""),
                "newapi_base_url": str(payload.newapi_base_url or ""),
                "newapi_api_keys": payload.newapi_api_keys or [],
                "newapi_model": str(payload.newapi_model or ""),
                "providers": payload.providers or [],
                "active_provider_id": str(payload.active_provider_id or ""),
            }
        )
    except Exception as exc:  # pylint: disable=broad-except
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, **result}


@router.post("/admin/cache/publish", summary="发布看板缓存")
def publish_dashboard_cache(
    session: AuthSession = Depends(get_current_session),
    days: int = Query(default=7, ge=1, le=30),
    preset: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
):
    _ensure_admin_console_access(session)
    _ensure_cache_operator(session)
    try:
        target_dates, selection_label = dashboard_cache.resolve_publish_schedule(
            window=days,
            project_key=PROJECT_KEY,
            preset=preset,
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    schedule = list(reversed(target_dates))
    snapshot, started = cache_publish_job_manager.start(PROJECT_KEY, schedule)
    return {
        "ok": True,
        "started": started,
        "days": len(target_dates),
        "preset": preset,
        "selection_label": selection_label,
        "job": snapshot,
    }


@router.get("/admin/cache/publish/status", summary="获取缓存发布任务状态")
def get_cache_publish_status(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    return {"ok": True, "job": cache_publish_job_manager.snapshot(PROJECT_KEY)}


@router.post("/admin/cache/publish/cancel", summary="停止缓存发布任务")
def cancel_cache_publish(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    _ensure_cache_operator(session)
    return {"ok": True, "job": cache_publish_job_manager.request_cancel(PROJECT_KEY)}


@router.delete("/admin/cache", summary="禁用缓存并保留文件")
def disable_cache(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    _ensure_cache_operator(session)
    status = dashboard_cache.disable_cache(PROJECT_KEY)
    return {
        "ok": True,
        "cache_disabled": status.get("disabled", True),
        "cache_updated_at": status.get("updated_at"),
    }


@router.post("/admin/cache/refresh", summary="刷新指定日期缓存")
def refresh_cache(
    session: AuthSession = Depends(get_current_session),
    show_date: str = Query(default=""),
):
    _ensure_admin_console_access(session)
    _ensure_cache_operator(session)
    cache_key = dashboard_cache.resolve_cache_key(show_date)
    result = evaluate_dashboard(PROJECT_KEY, show_date=show_date)
    payload = {"ok": True, **result.to_dict()}
    status = dashboard_cache.update_cache_entry(PROJECT_KEY, cache_key, payload)
    return {
        "ok": True,
        "cached_key": cache_key,
        "cache_disabled": status.get("disabled", False),
        "cache_updated_at": status.get("updated_at"),
    }


@router.get("/admin/system/metrics", summary="获取服务器性能指标")
def get_system_metrics(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    return {"ok": True, "metrics": _collect_system_metrics()}


@router.post("/audit/events", summary="上报用户审计事件")
def collect_audit_events(
    payload: AuditBatchPayload,
    request: Request,
    session: AuthSession = Depends(get_current_session),
):
    events = payload.events or []
    if not events:
        return {"ok": True, "accepted": 0}
    user_agent = request.headers.get("user-agent", "")
    client_ip = _resolve_client_ip(request)
    normalized: List[Dict[str, Any]] = []
    for event in events[:200]:
        normalized.append(
            {
                "ts": event.ts,
                "category": str(event.category or "ui").strip() or "ui",
                "action": str(event.action or "").strip() or "unknown",
                "page": str(event.page or "").strip(),
                "target": str(event.target or "").strip(),
                "detail": event.detail if isinstance(event.detail, dict) else {},
                "username": session.username,
                "group": session.group,
                "unit": session.unit or "",
                "client_ip": client_ip,
                "user_agent": user_agent,
                "os_name": str(event.os_name or "").strip(),
                "browser_info": str(event.browser_info or "").strip(),
                "gpu_renderer": str(event.gpu_renderer or "").strip(),
                "screen_resolution": str(event.screen_resolution or "").strip(),
                "cpu_cores": event.cpu_cores,
                "device_memory": event.device_memory,
            }
        )
    written = audit_log.append_events(normalized)
    return {"ok": True, "accepted": len(normalized), "written": written}


@router.get("/admin/audit/events", summary="查询审计日志")
def list_audit_events(
    session: AuthSession = Depends(get_current_session),
    days: int = Query(default=7, ge=1, le=30),
    username: str = Query(default=""),
    category: str = Query(default=""),
    action: str = Query(default=""),
    keyword: str = Query(default=""),
    project_key: str = Query(default=""),
    limit: int = Query(default=200, ge=1, le=1000),
):
    _ensure_admin_console_access(session)
    rows = audit_log.query_events(
        days=days,
        username=username,
        category=category,
        action=action,
        keyword=keyword,
        project_key=project_key,
        limit=limit,
    )
    return {"ok": True, "events": rows}


@router.get("/admin/audit/stats", summary="获取审计日志分类统计")
def get_audit_stats(
    session: AuthSession = Depends(get_current_session),
    days: int = Query(default=7, ge=1, le=30),
):
    _ensure_admin_console_access(session)
    stats = audit_log.build_stats(days=days)
    return {"ok": True, "stats": stats}


@router.get("/admin/audit/devices/overview", summary="获取账号终端设备统计及疑似同设备多账号报告")
def get_audit_devices_overview(
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    overview = audit_log.query_device_overview()
    return {"ok": True, **overview}


@router.get("/admin/audit/devices/account", summary="获取指定账号名下的终端设备明细列表")
def get_audit_account_devices(
    username: str = Query(..., min_length=1, description="目标账号"),
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    devices = audit_log.query_account_devices(username=username)
    return {"ok": True, "username": username.strip(), "devices": devices}


@router.get("/admin/audit/migration/inspect", summary="预检服务器待迁移的历史 ndjson 文件清单与条数")
def inspect_audit_ndjson_files(
    session: AuthSession = Depends(get_current_session),
):
    """
    预检服务器待迁移的历史 ndjson 文件清单与条数，返回文件明细与当前数据库总量。
    """
    _ensure_admin_console_access(session)
    return audit_log.inspect_ndjson_files()


@router.post("/admin/audit/migrate-from-ndjson", summary="一键将服务器历史 ndjson 日志文件迁移导入数据库")
def migrate_audit_ndjson_to_db(
    session: AuthSession = Depends(get_current_session),
):
    """
    生产环境一键迁移：自动扫描数据目录下的所有历史 ndjson 日志文件并批量写入 PostgreSQL logs.system_audit_logs 表。
    """
    _ensure_admin_console_access(session)
    result = audit_log.migrate_ndjson_files_to_db()

    # 记录管理员触发迁移的审计日志
    try:
        audit_log.append_events([{
            "category": "admin",
            "action": "migrate_audit_ndjson",
            "status": "success" if result.get("ok") else "error",
            "page": "/admin-console?tab=audit",
            "target": "logs.system_audit_logs",
            "username": getattr(session, "username", "admin"),
            "detail": {
                "files_count": result.get("files_count"),
                "total_lines": result.get("total_lines"),
                "inserted_count": result.get("inserted_count"),
            },
        }])
    except Exception as e:
        logger.warning("Failed to log migration audit event: %s", e)

    return result


@router.post("/admin/super/login", summary="服务器管理员登录（兼容占位）")
def super_admin_login(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    return {
        "ok": True,
        "token": "",
        "expires_in": 0,
        "message": "当前版本无需页面内服务器管理员登录，直接使用当前服务进程权限执行。",
    }


@router.post("/admin/super/terminal/exec", summary="执行终端命令")
def super_exec_command(
    payload: SuperExecPayload,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    command = str(payload.command or "").strip()
    if not command:
        raise HTTPException(status_code=400, detail="命令不能为空。")
    timeout_seconds = int(payload.timeout_seconds or 20)
    timeout_seconds = max(1, min(timeout_seconds, 180))
    return _exec_local_command(command, str(payload.cwd or ""), timeout_seconds)


@router.get("/admin/super/files/list", summary="列出文件/目录")
def super_list_files(
    session: AuthSession = Depends(get_current_session),
    path: str = Query(default="/"),
):
    _ensure_admin_console_access(session)
    target = _normalize_local_path(path)
    try:
        if not target.exists():
            raise HTTPException(status_code=404, detail="路径不存在。")
        if not target.is_dir():
            raise HTTPException(status_code=400, detail="目标路径不是目录。")
        items: List[Dict[str, Any]] = []
        children = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        for child in children:
            items.append(
                {
                    "name": child.name,
                    "path": _render_local_path(child),
                    "is_dir": child.is_dir(),
                    "size": None if child.is_dir() else int(child.stat().st_size),
                }
            )
        return {"ok": True, "path": _render_local_path(target), "items": items}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="路径不存在。") from exc


@router.get("/admin/super/files/read", summary="读取文本文件")
def super_read_file(
    session: AuthSession = Depends(get_current_session),
    path: str = Query(...),
):
    _ensure_admin_console_access(session)
    target = _normalize_local_path(path)
    try:
        if not target.exists():
            raise HTTPException(status_code=404, detail="文件不存在。")
        if target.is_dir():
            raise HTTPException(status_code=400, detail="目标路径是目录，不能读取文本。")
        content = target.read_text(encoding="utf-8")
        return {"ok": True, "path": _render_local_path(target), "content": content}
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="该文件不是 UTF-8 文本。") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="文件不存在。") from exc


@router.post("/admin/super/files/write", summary="写入文本文件")
def super_write_file(
    payload: SuperFileWritePayload,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    target = _normalize_local_path(payload.path)
    target.parent.mkdir(parents=True, exist_ok=True)
    encoded = payload.content.encode("utf-8")
    target.write_bytes(encoded)
    return {"ok": True, "path": _render_local_path(target), "size": len(encoded)}


@router.post("/admin/super/files/mkdir", summary="创建目录")
def super_make_dir(
    payload: SuperMkdirPayload,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    target = _normalize_local_path(payload.path)
    target.mkdir(parents=True, exist_ok=True)
    return {"ok": True, "path": _render_local_path(target)}


@router.post("/admin/super/files/move", summary="移动或重命名")
def super_move_path(
    payload: SuperMovePayload,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    source = _normalize_local_path(payload.source)
    destination = _normalize_local_path(payload.destination)
    try:
        if not source.exists():
            raise FileNotFoundError(str(source))
        destination.parent.mkdir(parents=True, exist_ok=True)
        source.rename(destination)
        return {
            "ok": True,
            "source": _render_local_path(source),
            "destination": _render_local_path(destination),
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="源路径不存在。") from exc


@router.delete("/admin/super/files", summary="删除文件或目录")
def super_delete_path(
    session: AuthSession = Depends(get_current_session),
    path: str = Query(...),
):
    _ensure_admin_console_access(session)
    target = _normalize_local_path(path)
    try:
        if not target.exists():
            raise FileNotFoundError(str(target))
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        return {"ok": True, "path": _render_local_path(target)}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="目标路径不存在。") from exc


@router.post("/admin/super/files/upload", summary="上传文件到指定目录")
async def super_upload_files(
    session: AuthSession = Depends(get_current_session),
    target_dir: str = Query(...),
    files: List[UploadFile] = File(...),
):
    _ensure_admin_console_access(session)
    target = _normalize_local_path(target_dir)
    target.mkdir(parents=True, exist_ok=True)
    if not target.is_dir():
        raise HTTPException(status_code=400, detail="target_dir 不是目录。")
    written: List[Dict[str, Any]] = []
    for upload in files[:50]:
        filename = Path(str(upload.filename or "")).name
        if not filename:
            continue
        destination = target / filename
        content = await upload.read()
        destination.write_bytes(content)
        written.append(
            {
                "name": filename,
                "path": _render_local_path(destination),
                "size": len(content),
            }
        )
    return {
        "ok": True,
        "target_dir": _render_local_path(target),
        "files": written,
        "count": len(written),
    }


# ================================================================== #
# 账户与权限管理大盘扩展 API (2026-07-02 多角色重塑版)
# ================================================================== #
from pydantic import BaseModel, Field as PydanticField
from typing import Dict, Any, List, Optional

class AccountSavePayload(BaseModel):
    username: str
    password: str
    group: Optional[str] = None
    groups: Optional[List[str]] = PydanticField(default_factory=list)
    unit: Optional[str] = None
    project_roles: Optional[Dict[str, str]] = PydanticField(default_factory=dict)

class PermissionMatrixUpdatePayload(BaseModel):
    group_name: str
    project_key: str
    type: str  # "page" or "action"
    key: str   # page_key or action_key
    enabled: bool

@router.get("/admin/accounts", summary="获取账户列表及关联元数据")
def list_accounts_metadata(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    auth_manager._ensure_loaded()
    
    # 提取所有用户信息，返回 groups 数组
    accounts_list = []
    for username, record in auth_manager._users_by_name.items():
        accounts_list.append({
            "username": record.username,
            "password": record.password,
            "group": record.group,
            "groups": record.groups,
            "unit": record.unit,
            "project_roles": record.project_roles
        })
        
    # 可选组（全局定义的组）
    available_groups = list(auth_manager._groups.keys())
    
    # 已知单位
    available_units = sorted(list(auth_manager._known_units))
    
    # 子项目列表
    permissions_dir = auth_manager._permissions_path.parent / "permissions"
    available_projects = []
    if permissions_dir.exists() and permissions_dir.is_dir():
        for f in permissions_dir.glob("*.json"):
            if f.name != "global.json":
                available_projects.append(f.stem)
    if not available_projects:
        for group_perm in auth_manager._groups.values():
            for p_key in group_perm.projects.keys():
                if p_key not in available_projects:
                    available_projects.append(p_key)
                    
    return {
        "ok": True,
        "accounts": accounts_list,
        "available_groups": available_groups,
        "available_units": available_units,
        "available_projects": sorted(available_projects)
    }

@router.post("/admin/accounts", summary="新建或保存账户信息")
def save_account_info(
    payload: AccountSavePayload,
    session: AuthSession = Depends(get_current_session)
):
    _ensure_admin_console_access(session)
    
    username = str(payload.username).strip()
    password = str(payload.password).strip()
    group_name = str(payload.group).strip() if payload.group else ""
    unit = str(payload.unit).strip() if payload.unit else None
    
    if not username or not password:
        raise HTTPException(status_code=400, detail="用户名和密码为必填项")
        
    accounts_path = auth_manager._accounts_path
    if not accounts_path.exists():
        raise HTTPException(status_code=500, detail="用户账户配置文件缺失")
        
    try:
        data = json.loads(accounts_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail=f"解析账户文件失败: {exc}") from exc
        
    users_raw = data.get("users")
    if not isinstance(users_raw, dict):
        users_raw = {}
        data["users"] = users_raw
        
    # 自适应迁移升级：检查并转换旧的嵌套组列表格式
    is_old_format = False
    for k, v in users_raw.items():
        if isinstance(v, list):
            is_old_format = True
            break
            
    if is_old_format:
        new_users_dict = {}
        for g_name, entries in users_raw.items():
            if isinstance(entries, list):
                for entry in entries:
                    uname = str(entry.get("username", "")).strip()
                    if uname:
                        new_users_dict[uname] = {
                            "password": str(entry.get("password", "")).strip(),
                            "groups": [g_name],
                            "unit": entry.get("unit"),
                            "project_roles": entry.get("project_roles") or {}
                        }
        users_raw = new_users_dict
        data["users"] = users_raw
        
    # 优先读取多选的 groups，如果为空则取兜底
    submitted_groups = payload.groups if (payload.groups is not None and len(payload.groups) > 0) else []
    if not submitted_groups and group_name:
        submitted_groups = [group_name]
    if not submitted_groups:
        submitted_groups = ["unit_filler"]
        
    submitted_groups = [str(g).strip() for g in submitted_groups if g]
    
    users_raw[username] = {
        "password": password,
        "groups": submitted_groups,
        "unit": unit,
        "project_roles": {}
    }
    
    serialized = json.dumps(data, ensure_ascii=False, indent=2)
    temp_path = accounts_path.with_name(accounts_path.name + ".tmp")
    try:
        temp_path.write_text(serialized + "\n", encoding="utf-8")
        temp_path.replace(accounts_path)
    except Exception as exc:
        if temp_path.exists():
            temp_path.unlink()
        raise HTTPException(status_code=500, detail="保存账户配置失败") from exc
        
    auth_manager._accounts_mtime = None
    auth_manager._ensure_loaded()
    
    return {"ok": True, "message": f"账户 {username} 保存成功"}

@router.delete("/admin/accounts/{username}", summary="物理删除某一用户")
def delete_account_info(
    username: str,
    session: AuthSession = Depends(get_current_session)
):
    _ensure_admin_console_access(session)
    username = str(username).strip()
    if not username:
        raise HTTPException(status_code=400, detail="用户名不能为空")
        
    if username == session.username:
        raise HTTPException(status_code=400, detail="无法删除自己当前正在登录 of 账号")
        
    accounts_path = auth_manager._accounts_path
    if not accounts_path.exists():
        raise HTTPException(status_code=500, detail="用户账户配置文件缺失")
        
    try:
        data = json.loads(accounts_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail=f"解析账户文件失败: {exc}") from exc
        
    users_raw = data.get("users")
    if not isinstance(users_raw, dict):
        raise HTTPException(status_code=500, detail="账户配置格式异常")
        
    is_old_format = False
    for k, v in users_raw.items():
        if isinstance(v, list):
            is_old_format = True
            break
            
    found = False
    if is_old_format:
        for g_name, user_list in users_raw.items():
            if isinstance(user_list, list):
                new_list = [u for u in user_list if str(u.get("username", "")).strip() != username]
                if len(new_list) < len(user_list):
                    found = True
                users_raw[g_name] = new_list
    else:
        if username in users_raw:
            users_raw.pop(username)
            found = True
            
    if not found:
        raise HTTPException(status_code=404, detail=f"未找到用户 {username}")
        
    serialized = json.dumps(data, ensure_ascii=False, indent=2)
    temp_path = accounts_path.with_name(accounts_path.name + ".tmp")
    try:
        temp_path.write_text(serialized + "\n", encoding="utf-8")
        temp_path.replace(accounts_path)
    except Exception as exc:
        if temp_path.exists():
            temp_path.unlink()
        raise HTTPException(status_code=500, detail="保存账户配置失败") from exc
        
    auth_manager._accounts_mtime = None
    auth_manager._ensure_loaded()
    
    return {"ok": True, "message": f"账户 {username} 已物理删除"}

@router.get("/admin/permissions/matrix", summary="获取项目与角色的权限矩阵大盘")
def get_permissions_matrix(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    auth_manager._ensure_loaded()
    
    roles_data = {}
    for group_name, g_perm in auth_manager._groups.items():
        proj_perms_dict = {}
        for proj_key, p_perm in g_perm.projects.items():
            proj_perms_dict[proj_key] = {
                "page_access": sorted(list(p_perm.page_access)),
                "actions": {
                    "can_submit": bool(p_perm.actions.can_submit),
                    "can_approve": bool(p_perm.actions.can_approve),
                    "can_revoke": bool(p_perm.actions.can_revoke),
                    "can_publish": bool(p_perm.actions.can_publish),
                    "can_manage_modularization": bool(p_perm.actions.can_manage_modularization),
                    "can_manage_validation": bool(p_perm.actions.can_manage_validation),
                    "can_manage_ai_settings": bool(p_perm.actions.can_manage_ai_settings),
                    "can_manage_ai_sheet_switch": bool(p_perm.actions.can_manage_ai_sheet_switch),
                    "can_extract_xlsx": bool(p_perm.actions.can_extract_xlsx),
                    "can_unlimited_ai_usage": bool(p_perm.actions.can_unlimited_ai_usage),
                    "can_access_admin_console": bool(p_perm.actions.can_access_admin_console)
                }
            }
        roles_data[group_name] = {
            "hierarchy": g_perm.hierarchy,
            "global_pages": sorted(list(g_perm.page_access)),
            "global_actions": {
                "can_submit": bool(g_perm.actions.can_submit),
                "can_approve": bool(g_perm.actions.can_approve),
                "can_revoke": bool(g_perm.actions.can_revoke),
                "can_publish": bool(g_perm.actions.can_publish),
                "can_manage_modularization": bool(g_perm.actions.can_manage_modularization),
                "can_manage_validation": bool(g_perm.actions.can_manage_validation),
                "can_manage_ai_settings": bool(g_perm.actions.can_manage_ai_settings),
                "can_manage_ai_sheet_switch": bool(g_perm.actions.can_manage_ai_sheet_switch),
                "can_extract_xlsx": bool(g_perm.actions.can_extract_xlsx),
                "can_unlimited_ai_usage": bool(g_perm.actions.can_unlimited_ai_usage),
                "can_access_admin_console": bool(g_perm.actions.can_access_admin_console)
            },
            "projects": proj_perms_dict
        }
    
    project_metadata = {}
    all_projects = set()
    for g_perm in auth_manager._groups.values():
        all_projects.update(g_perm.projects.keys())
    
    all_projects_list = ["global"] + sorted(list(all_projects))
    core_actions = ["can_submit", "can_approve", "can_revoke"]
    
    for proj in all_projects_list:
        p_pages = set()
        p_actions = set(core_actions)
        for g_perm in auth_manager._groups.values():
            if proj == "global":
                p_pages.update(g_perm.page_access)
                for k, v in g_perm.actions.__dict__.items():
                    if v:
                        p_actions.add(k)
            else:
                p_perm = g_perm.projects.get(proj)
                if p_perm:
                    p_pages.update(p_perm.page_access)
                    for k, v in p_perm.actions.__dict__.items():
                        if v is not None:
                            p_actions.add(k)
                            
        project_metadata[proj] = {
            "pages": sorted(list(p_pages)),
            "actions": sorted(list(p_actions))
        }
        
    return {
        "ok": True,
        "roles": roles_data,
        "project_metadata": project_metadata,
        "available_projects": all_projects_list
    }

@router.post("/admin/permissions/matrix", summary="更新角色项目级特定权限开关")
def update_permission_matrix_item(
    payload: PermissionMatrixUpdatePayload,
    session: AuthSession = Depends(get_current_session)
):
    _ensure_admin_console_access(session)
    
    group_name = str(payload.group_name).strip()
    project_key = str(payload.project_key).strip()
    p_type = str(payload.type).strip().lower()
    key = str(payload.key).strip()
    enabled = bool(payload.enabled)
    
    if not group_name or not project_key or p_type not in ("page", "action") or not key:
        raise HTTPException(status_code=400, detail="非法的矩阵权限更新参数")
        
    if p_type == "page":
        updated = auth_manager.update_group_page_access(
            group_name=group_name,
            project_key=project_key,
            page_key=key,
            enabled=enabled
        )
    else:
        updated = auth_manager.update_group_project_action(
            group_name=group_name,
            project_key=project_key,
            action_key=key,
            enabled=enabled
        )
        
    return {
        "ok": True,
        "project_key": project_key,
        "group_name": group_name,
        **updated
    }


# --------------------------------------------------------------------------
# 数据库全量备份与按选恢复支持 (PostgreSQL Custom .dump)
# --------------------------------------------------------------------------
DB_BACKUP_DIR = DATA_ROOT / "shared" / "db_backup"
DB_BACKUP_DIR.mkdir(parents=True, exist_ok=True)

class DatabaseRestorePayload(BaseModel):
    filename: str = Field(..., description="备份文件名")
    restore_mode: str = Field("full", description="full | schema_only | data_only")
    clean_first: bool = Field(True, description="还原前清除原对象 (--clean --if-exists)")
    selected_schemas: Optional[List[str]] = Field(default=None, description="要恢复的Schema集合")
    selected_tables: Optional[List[str]] = Field(default=None, description="要恢复的表集合")

class DatabaseInspectPayload(BaseModel):
    filename: str = Field(..., description="备份文件名")

class RestoreJob:
    def __init__(self, job_id: str, filename: str, cmd: List[str], env: dict):
        self.job_id = job_id
        self.filename = filename
        self.cmd = cmd
        self.env = env
        self.status = "running"
        self.logs: List[str] = []
        self.returncode: Optional[int] = None
        self.created_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
        self.finished_at: Optional[str] = None
        self.lock = threading.Lock()

RESTORE_JOBS: Dict[str, RestoreJob] = {}

def _find_pg_tool(tool_name: str) -> str:
    """寻找 pg_dump / pg_restore 可执行文件路径"""
    # 1. 优先检查自定义环境变量 (如 PG_DUMP_PATH / PG_RESTORE_PATH)
    env_key = f"{tool_name.upper()}_PATH"
    if os.environ.get(env_key) and os.path.exists(os.environ[env_key]):
        return os.environ[env_key]

    # 2. 从 PATH 中检索
    found = shutil.which(tool_name)
    if found:
        return found

    # 3. 常见系统默认安装位置 (Linux & Windows)
    possible_paths = [
        # Linux
        f"/usr/bin/{tool_name}",
        f"/usr/local/bin/{tool_name}",
        f"/usr/lib/postgresql/17/bin/{tool_name}",
        f"/usr/lib/postgresql/16/bin/{tool_name}",
        f"/usr/lib/postgresql/15/bin/{tool_name}",
        f"/usr/lib/postgresql/14/bin/{tool_name}",
        f"/usr/pgsql-16/bin/{tool_name}",
        f"/usr/pgsql-15/bin/{tool_name}",
        # Windows
        rf"D:\Program Files\PostgreSQL\18\bin\{tool_name}.exe",
        rf"D:\Program Files\PostgreSQL\17\bin\{tool_name}.exe",
        rf"D:\Program Files\PostgreSQL\16\bin\{tool_name}.exe",
        rf"D:\Program Files\PostgreSQL\15\bin\{tool_name}.exe",
        rf"C:\Program Files\PostgreSQL\18\bin\{tool_name}.exe",
        rf"C:\Program Files\PostgreSQL\17\bin\{tool_name}.exe",
        rf"C:\Program Files\PostgreSQL\16\bin\{tool_name}.exe",
        rf"C:\Program Files\PostgreSQL\15\bin\{tool_name}.exe",
    ]
    for p in possible_paths:
        if os.path.exists(p):
            return p

    raise HTTPException(
        status_code=500,
        detail=f"服务器未找到 PostgreSQL 客户端工具 `{tool_name}`。\n"
               f"💡 快速解决指引：\n"
               f"1. 如果使用 Docker 部署，请重新构建后端镜像 `docker compose build backend` (已包含 postgresql-client)；\n"
               f"2. 如果是 Linux 服务器原生部署，请运行：sudo apt-get install -y postgresql-client (Ubuntu/Debian) 或 sudo yum install -y postgresql (CentOS)；\n"
               f"3. 或在环境变量中添加 `{env_key}` 指向该可执行文件的绝对路径。"
    )

def _get_pg_env_and_args():
    from backend.db.database_daily_report_25_26 import DATABASE_URL
    from urllib.parse import urlparse
    parsed = urlparse(DATABASE_URL)
    host = parsed.hostname or "localhost"
    port = parsed.port or 5432
    user = parsed.username or "postgres"
    password = parsed.password or "postgres"
    dbname = parsed.path.lstrip("/") or "phoenix"
    env = os.environ.copy()
    if password:
        env["PGPASSWORD"] = password
    return host, port, user, password, dbname, env

EAST_8 = timezone(timedelta(hours=8))

@router.get("/admin/database/backups", summary="获取全局数据库备份目录文件列表")
def list_database_backups(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    items = []
    if DB_BACKUP_DIR.exists():
        for p in DB_BACKUP_DIR.iterdir():
            if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in (".dump", ".sql", ".gz", ".tar", ".custom", ".bak", ""):
                st = p.stat()
                size_mb = st.st_size / (1024 * 1024)
                size_str = f"{size_mb:.2f} MB" if size_mb >= 1 else f"{st.st_size / 1024:.1f} KB"
                mtime = datetime.fromtimestamp(st.st_mtime, tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
                items.append({
                    "filename": p.name,
                    "filepath": str(p),
                    "file_size": st.st_size,
                    "file_size_h": size_str,
                    "format": "sql" if p.suffix.lower() == ".sql" else "custom",
                    "created_at": mtime,
                })
    items.sort(key=lambda x: x["created_at"], reverse=True)
    return {
        "ok": True,
        "backup_dir": str(DB_BACKUP_DIR),
        "backups": items
    }

def _create_pg_dump_archive() -> Tuple[Path, str, int, str]:
    """执行 pg_dump -Fc 导出全量数据库归档到 DB_BACKUP_DIR。"""
    DB_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    dump_exe = _find_pg_tool("pg_dump")
    host, port, user, password, dbname, env = _get_pg_env_and_args()

    timestamp = datetime.now(tz=EAST_8).strftime("%Y%m%d_%H%M%S")
    filename = f"phoenix_backup_{timestamp}.dump"
    target_path = DB_BACKUP_DIR / filename

    cmd = [
        dump_exe,
        "-h", str(host),
        "-p", str(port),
        "-U", str(user),
        "-Fc",
        "-f", str(target_path),
        str(dbname)
    ]

    res = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=600)
    if res.returncode != 0:
        if target_path.exists():
            try:
                target_path.unlink()
            except Exception:
                pass
        raise HTTPException(status_code=500, detail=f"数据库备份失败: {res.stderr}")

    st = target_path.stat()
    size_str = r2_backup.format_size_human(st.st_size)
    return target_path, filename, st.st_size, size_str


@router.post("/admin/database/backup", summary="立即创建全量 Custom 格式数据库备份 (.dump)")
def create_database_backup(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    try:
        target_path, filename, file_size, size_str = _create_pg_dump_archive()
        audit_log.append_events([{
            "actor_user_id": session.username,
            "actor_display_name": getattr(session, 'unit', session.username),
            "action": "database_backup",
            "target_type": "database",
            "target_id": filename,
            "detail": {"filename": filename, "size": size_str}
        }])
        return {
            "ok": True,
            "filename": filename,
            "filepath": str(target_path),
            "file_size": file_size,
            "file_size_h": size_str,
            "created_at": datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"执行数据库备份发生异常: {str(e)}")

def _parse_http_range(range_header: str, file_size: int) -> Optional[Tuple[int, int]]:
    """解析单段 HTTP Range 请求头（如 `bytes=0-1023`），不合法或越界时返回 None。"""
    if not range_header or file_size <= 0:
        return None
    m = re.match(r"^\s*bytes=(\d*)-(\d*)\s*$", range_header)
    if not m:
        return None
    start_str, end_str = m.group(1), m.group(2)
    if not start_str and not end_str:
        return None
    if not start_str:
        # 后缀字节请求: bytes=-500
        suffix_len = int(end_str)
        if suffix_len <= 0:
            return None
        start = max(0, file_size - suffix_len)
        end = file_size - 1
    else:
        start = int(start_str)
        end = int(end_str) if end_str else (file_size - 1)
        if start >= file_size or start > end:
            return None
        end = min(end, file_size - 1)
    return start, end


@router.get("/admin/database/backup/download/{filename}", summary="下载指定数据库备份文件")
def download_database_backup(
    filename: str, 
    authorization: Optional[str] = Header(None, alias="Authorization"),
    range_header: Optional[str] = Header(None, alias="Range"),
    token: Optional[str] = Query(None)
):
    auth_token = None
    if authorization and authorization.lower().startswith("bearer "):
        auth_token = authorization.split()[1]
    elif token:
        auth_token = token
        
    if not auth_token:
        raise HTTPException(status_code=401, detail="缺少认证信息")
        
    session = auth_manager.require_session(auth_token)
    _ensure_admin_console_access(session)
    
    safe_filename = Path(filename).name
    target_path = DB_BACKUP_DIR / safe_filename
    if not target_path.exists() or not target_path.is_file():
        raise HTTPException(status_code=404, detail="指定备份文件不存在")

    file_size = target_path.stat().st_size
    common_headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "no-transform",
        "X-Accel-Buffering": "no",
        "Content-Disposition": f'attachment; filename="{safe_filename}"',
    }

    if range_header:
        parsed_range = _parse_http_range(range_header, file_size)
        if parsed_range is None:
            raise HTTPException(
                status_code=416,
                detail="请求的字节范围无效",
                headers={"Content-Range": f"bytes */{file_size}"},
            )
        start, end = parsed_range
        part_len = end - start + 1

        def _iter_range():
            with open(target_path, "rb") as f:
                f.seek(start)
                remaining = part_len
                while remaining > 0:
                    chunk = f.read(min(256 * 1024, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk

        return StreamingResponse(
            _iter_range(),
            status_code=206,
            media_type="application/octet-stream",
            headers={
                **common_headers,
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Content-Length": str(part_len),
            },
        )

    return FileResponse(
        path=target_path,
        filename=safe_filename,
        media_type="application/octet-stream",
        headers=common_headers,
    )

@router.delete("/admin/database/backup/{filename}", summary="删除指定数据库备份文件")
def delete_database_backup(filename: str, session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    safe_filename = Path(filename).name
    target_path = DB_BACKUP_DIR / safe_filename
    if target_path.exists() and target_path.is_file():
        target_path.unlink()
        audit_log.append_events([{
            "actor_user_id": session.username,
            "actor_display_name": getattr(session, 'unit', session.username),
            "action": "database_backup_delete",
            "target_type": "database",
            "target_id": safe_filename,
            "detail": {"filename": safe_filename}
        }])
        return {"ok": True, "message": f"成功删除备份文件 {safe_filename}"}
    raise HTTPException(status_code=404, detail="备份文件不存在")

@router.post("/admin/database/upload", summary="上传本地备份文件到备份目录")
def upload_database_backup(file: UploadFile = File(...), session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    safe_name = Path(file.filename).name
    # 若用户上传的文件没有扩展名（如 DBeaver 导出的备份），自动追加 .dump 后缀名
    if not Path(safe_name).suffix:
        safe_name = f"{safe_name}.dump"
    
    dest_path = DB_BACKUP_DIR / safe_name
    try:
        with open(dest_path, "wb") as f:
            shutil.copyfileobj(file.file, f)
        st = dest_path.stat()
        size_mb = st.st_size / (1024 * 1024)
        size_str = f"{size_mb:.2f} MB" if size_mb >= 1 else f"{st.st_size / 1024:.1f} KB"
        
        audit_log.append_events([{
            "actor_user_id": session.username,
            "actor_display_name": getattr(session, 'unit', session.username),
            "action": "database_backup_upload",
            "target_type": "database",
            "target_id": safe_name,
            "detail": {"filename": safe_name, "size": size_str}
        }])
        return {
            "ok": True,
            "filename": safe_name,
            "file_size": st.st_size,
            "file_size_h": size_str,
            "created_at": datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"保存上传备份文件失败: {str(e)}")

@router.post("/admin/database/inspect", summary="解析备份文件包含的 Schema 与数据表结构")
def inspect_database_backup(payload: DatabaseInspectPayload, session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    safe_name = Path(payload.filename).name
    target_path = DB_BACKUP_DIR / safe_name
    if not target_path.exists():
        raise HTTPException(status_code=404, detail="备份文件不存在")
    
    # 只要不是纯文本 .sql 文件，默认作为 PostgreSQL Custom Format 二进制包进行 pg_restore -l 解析
    if not safe_name.lower().endswith(".sql"):
        restore_exe = _find_pg_tool("pg_restore")
        cmd = [restore_exe, "-l", str(target_path)]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            schemas = set()
            tables = []
            for line in res.stdout.splitlines():
                line_str = line.strip()
                if not line_str or line_str.startswith(";"):
                    continue
                parts = line_str.split()
                if len(parts) >= 7 and parts[-4] in ("TABLE", "VIEW", "SEQUENCE", "MATERIALIZED VIEW"):
                    schema = parts[-3]
                    tbl_name = parts[-2]
                    if schema and schema not in ("pg_catalog", "information_schema", "-"):
                        schemas.add(schema)
                        if parts[-4] == "TABLE" and tbl_name and not tbl_name.isdigit():
                            tables.append({
                                "schema": schema,
                                "name": tbl_name,
                                "full_name": f"{schema}.{tbl_name}"
                            })
            unique_tables = []
            seen = set()
            for t in tables:
                if t["full_name"] not in seen:
                    seen.add(t["full_name"])
                    unique_tables.append(t)

            archive_valid, archive_err = _verify_pg_dump_archive(target_path)
            result_payload = {
                "ok": True,
                "filename": safe_name,
                "is_custom_dump": True,
                "archive_valid": archive_valid,
                "schemas": sorted(list(schemas)),
                "tables": unique_tables
            }
            if not archive_valid:
                result_payload["warning"] = f"备份归档完整性校验失败（文件可能截断或损坏，请勿用于还原）: {archive_err}"
            return result_payload
        except Exception as e:
            return {"ok": True, "filename": safe_name, "is_custom_dump": False, "schemas": [], "tables": [], "warning": str(e)}
    else:
        return {
            "ok": True,
            "filename": safe_name,
            "is_custom_dump": False,
            "schemas": ["public", "tube"],
            "tables": []
        }

def _run_restore_thread(job: RestoreJob):
    try:
        proc = subprocess.Popen(
            job.cmd,
            env=job.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )
        with proc.stdout:
            for line in iter(proc.stdout.readline, ''):
                if line:
                    with job.lock:
                        job.logs.append(line.rstrip())
        proc.wait()
        with job.lock:
            job.returncode = proc.returncode
            job.status = "completed" if proc.returncode == 0 else "failed"
            job.finished_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
            job.logs.append(f"▶ 恢复流程结束，进程退出代码: {proc.returncode}")
    except Exception as ex:
        with job.lock:
            job.status = "failed"
            job.finished_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
            job.logs.append(f"❌ 恢复过程捕获系统异常: {str(ex)}")

@router.post("/admin/database/restore", summary="启动高级数据库恢复任务")
def start_database_restore(payload: DatabaseRestorePayload, session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    safe_name = Path(payload.filename).name
    target_path = DB_BACKUP_DIR / safe_name
    if not target_path.exists():
        raise HTTPException(status_code=404, detail="指定的恢复备份文件不存在")
    
    host, port, user, password, dbname, env = _get_pg_env_and_args()
    
    if not safe_name.lower().endswith(".sql"):
        restore_exe = _find_pg_tool("pg_restore")
        cmd = [
            restore_exe,
            "-h", str(host),
            "-p", str(port),
            "-U", str(user),
            "-d", str(dbname),
            "--no-owner",
            "-v"
        ]
        if payload.clean_first:
            cmd.extend(["--clean", "--if-exists"])
        if payload.restore_mode == "schema_only":
            cmd.append("-s")
        elif payload.restore_mode == "data_only":
            cmd.append("-a")
            
        if payload.selected_tables:
            for t in payload.selected_tables:
                if t.strip():
                    tbl_name = t.split(".")[-1]
                    cmd.extend(["-t", tbl_name])
        elif payload.selected_schemas:
            for s in payload.selected_schemas:
                if s.strip():
                    cmd.extend(["-n", s.strip()])
                    
        cmd.append(str(target_path))
    else:
        psql_exe = _find_pg_tool("psql")
        cmd = [
            psql_exe,
            "-h", str(host),
            "-p", str(port),
            "-U", str(user),
            "-d", str(dbname),
            "-f", str(target_path)
        ]
        
    job_id = f"restore_{uuid.uuid4().hex[:8]}"
    job = RestoreJob(job_id, safe_name, cmd, env)
    RESTORE_JOBS[job_id] = job
    
    thread = threading.Thread(target=_run_restore_thread, args=(job,), daemon=True)
    thread.start()
    
    audit_log.append_events([{
        "actor_user_id": session.username,
        "actor_display_name": getattr(session, 'unit', session.username),
        "action": "database_restore_start",
        "target_type": "database",
        "target_id": safe_name,
        "detail": {"job_id": job_id, "filename": safe_name, "restore_mode": payload.restore_mode}
    }])
    
    return {
        "ok": True,
        "job_id": job_id,
        "filename": safe_name,
        "status": "running",
        "created_at": job.created_at
    }

@router.get("/admin/database/restore/job/{job_id}", summary="获取数据库恢复任务进度与增量控制台日志")
def get_database_restore_job_status(job_id: str, session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    job = RESTORE_JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="恢复任务不存在")
    
    with job.lock:
        logs_copy = list(job.logs)
        status = job.status
        returncode = job.returncode
        created_at = job.created_at
        finished_at = job.finished_at
        filename = job.filename
        
    return {
        "ok": True,
        "job_id": job_id,
        "filename": filename,
        "status": status,
        "returncode": returncode,
        "logs": logs_copy,
        "created_at": created_at,
        "finished_at": finished_at
    }


# --------------------------------------------------------------------------
# 🌐 远程生产环境数据直连与一键同步中心 (Remote Production Database Sync)
# --------------------------------------------------------------------------
REMOTE_SYNC_CONFIG_PATH = DATA_ROOT / "shared" / "remote_sync_config.json"

class RemoteSyncConfigPayload(BaseModel):
    remote_url: str = Field("https://platform.smartview.top", description="远程生产服务器地址")
    username: Optional[str] = Field("ww870411", description="远程管理员用户名")
    password: Optional[str] = Field(None, description="远程管理员密码")
    token: Optional[str] = Field(None, description="远程管理员访问令牌 (Bearer Token)")
    auto_create_before_pull: Optional[bool] = Field(False, description="拉取前是否先在生产环境生成即时备份")
    prefer_direct_origin: Optional[bool] = Field(True, description="检测到 CDN 回源源站时自动直连加速")

class RemoteSyncPullPayload(BaseModel):
    filename: Optional[str] = Field(None, description="指定拉取的备份文件名（为空则拉取最新）")
    create_fresh_first: Optional[bool] = Field(None, description="拉取前是否先即时生成最新备份")
    prefer_direct_origin: Optional[bool] = Field(None, description="是否自动尝试直连源站加速")
    remote_url: Optional[str] = Field(None, description="临时指定远程URL")
    username: Optional[str] = Field(None, description="临时指定用户名")
    password: Optional[str] = Field(None, description="临时指定密码")
    token: Optional[str] = Field(None, description="临时指定Token")


def _load_remote_sync_config() -> dict:
    default_cfg = {
        "remote_url": "https://platform.smartview.top",
        "username": "ww870411",
        "password": "",
        "token": "",
        "auto_create_before_pull": False,
        "prefer_direct_origin": True,
    }
    if REMOTE_SYNC_CONFIG_PATH.exists():
        try:
            with open(REMOTE_SYNC_CONFIG_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
                if isinstance(saved, dict):
                    default_cfg.update(saved)
        except Exception:
            pass
    return default_cfg


def _save_remote_sync_config(cfg: dict) -> None:
    REMOTE_SYNC_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(REMOTE_SYNC_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def _get_remote_auth_token(cfg: dict, force_relogin: bool = False, verify_token: bool = True) -> str:
    import ssl
    import urllib.request
    import urllib.error

    remote_url = str(cfg.get("remote_url") or "https://platform.smartview.top").rstrip("/")
    username = str(cfg.get("username") or "").strip()
    password = str(cfg.get("password") or "").strip()
    token = str(cfg.get("token") or "").strip()

    ctx = ssl._create_unverified_context()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*"
    }

    # 1. 若已有 token 且无需强制重登：
    #    - verify_token=False 时直接复用缓存 token，省去一次前置 RTT；若后续接口返回 401 再懒重登
    #    - verify_token=True 时先轻量探测 token 是否有效
    if token and not force_relogin:
        if not verify_token:
            return token
        try:
            test_req = urllib.request.Request(
                f"{remote_url}/api/v1/admin/database/backups",
                headers={**headers, "Authorization": f"Bearer {token}"}
            )
            with urllib.request.urlopen(test_req, context=ctx, timeout=8) as resp:
                if resp.status == 200:
                    return token
        except Exception:
            pass  # token 无效或过期，继续尝试登录

    # 2. 使用账号密码登录获取新 Token
    if not username or not password:
        if token:
            return token
        logger.warning("远程凭证(Token)已失效且未配置管理员密码，无法自动重新登录")
        raise HTTPException(status_code=401, detail="远程凭证(Token)已失效且未配置管理员密码，请重新在远程同步配置中输入密码或更新令牌")

    login_body = json.dumps({"username": username, "password": password, "remember_me": True}).encode("utf-8")
    login_req = urllib.request.Request(
        f"{remote_url}/api/v1/auth/login",
        data=login_body,
        headers={**headers, "Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(login_req, context=ctx, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            access_token = data.get("access_token")
            if not access_token:
                raise HTTPException(status_code=500, detail="远程服务器认证成功但未返回有效访问令牌")
            cfg["token"] = access_token
            _save_remote_sync_config(cfg)
            return access_token
    except urllib.error.HTTPError as he:
        err_msg = he.read().decode("utf-8", errors="ignore")
        logger.error("远程服务器认证失败 (HTTP %s): %s", he.code, err_msg)
        raise HTTPException(status_code=he.code if he.code in (401, 403) else 400, detail=f"远程服务器认证失败 (HTTP {he.code}): {err_msg}")
    except Exception as e:
        logger.error("连接远程生产服务器失败: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"连接远程生产服务器失败: {str(e)}")


@router.get("/admin/database/remote-sync/config", summary="读取远程生产环境数据同步配置")
def get_remote_sync_config(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    cfg = _load_remote_sync_config()
    token = str(cfg.get("token") or "")
    token_masked = f"{token[:8]}...{token[-6:]}" if len(token) > 16 else ("已配置" if token else "")
    return {
        "ok": True,
        "config": {
            "remote_url": cfg.get("remote_url", "https://platform.smartview.top"),
            "username": cfg.get("username", "ww870411"),
            "has_password": bool(cfg.get("password")),
            "has_token": bool(cfg.get("token")),
            "token_masked": token_masked,
            "auto_create_before_pull": bool(cfg.get("auto_create_before_pull", False)),
            "prefer_direct_origin": bool(cfg.get("prefer_direct_origin", True)),
        }
    }


@router.post("/admin/database/remote-sync/config", summary="更新并保存远程生产环境数据同步配置")
def update_remote_sync_config(payload: RemoteSyncConfigPayload, session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    cfg = _load_remote_sync_config()
    if payload.remote_url:
        cfg["remote_url"] = payload.remote_url.strip()
    if payload.username is not None:
        cfg["username"] = payload.username.strip()
    if payload.password is not None and payload.password != "":
        cfg["password"] = payload.password
    if payload.token is not None and payload.token != "":
        cfg["token"] = payload.token.strip()
    if payload.auto_create_before_pull is not None:
        cfg["auto_create_before_pull"] = bool(payload.auto_create_before_pull)
    if payload.prefer_direct_origin is not None:
        cfg["prefer_direct_origin"] = bool(payload.prefer_direct_origin)
    _save_remote_sync_config(cfg)
    return {"ok": True, "message": "已成功保存远程同步配置"}


@router.post("/admin/database/remote-sync/test", summary="测试与远程生产服务器的连通性及凭证")
def test_remote_sync_connection(session: AuthSession = Depends(get_current_session)):
    import ssl
    import urllib.request
    import urllib.error

    _ensure_admin_console_access(session)
    cfg = _load_remote_sync_config()
    token = _get_remote_auth_token(cfg, force_relogin=True)
    remote_url = str(cfg.get("remote_url") or "https://platform.smartview.top").rstrip("/")

    ctx = ssl._create_unverified_context()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Authorization": f"Bearer {token}"
    }

    req = urllib.request.Request(f"{remote_url}/api/v1/admin/database/backups", headers=headers)
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            backups = data.get("backups", [])
            latest = backups[0] if backups else None
            return {
                "ok": True,
                "message": f"连接成功！远程生产服务器在线，当前共有 {len(backups)} 个备份存档",
                "backup_count": len(backups),
                "latest_backup": latest
            }
    except urllib.error.HTTPError as he:
        err_msg = he.read().decode("utf-8", errors="ignore")
        logger.error("测试访问远程备份接口失败 (HTTP %s): %s", he.code, err_msg)
        raise HTTPException(status_code=400, detail=f"访问远程备份接口失败 (HTTP {he.code}): {err_msg}")
    except urllib.error.URLError as ue:
        logger.error("测试远程连接网络异常: %s", ue.reason)
        raise HTTPException(status_code=504, detail=f"无法连接远程生产服务器 (网络超时或不可达): {ue.reason}")
    except Exception as e:
        logger.error("测试远程连接发生未预料异常: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"测试远程连接异常: {str(e)}")


@router.get("/admin/database/remote-sync/list", summary="获取远程生产服务器上的备份文件列表")
def list_remote_backups(session: AuthSession = Depends(get_current_session)):
    import ssl
    import urllib.request
    import urllib.error

    _ensure_admin_console_access(session)
    cfg = _load_remote_sync_config()
    token = _get_remote_auth_token(cfg)
    remote_url = str(cfg.get("remote_url") or "https://platform.smartview.top").rstrip("/")

    ctx = ssl._create_unverified_context()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Authorization": f"Bearer {token}"
    }

    req = urllib.request.Request(f"{remote_url}/api/v1/admin/database/backups", headers=headers)
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return {
                "ok": True,
                "remote_url": remote_url,
                "backups": data.get("backups", [])
            }
    except Exception as e:
        logger.error("获取远程备份列表失败: %s", e, exc_info=True)
        err_msg = str(e)
        status_code = 500
        if isinstance(e, urllib.error.HTTPError):
            status_code = e.code if e.code in (400, 401, 403, 404, 502, 503, 504) else 500
            try:
                err_msg = e.read().decode("utf-8", errors="ignore")
            except Exception:
                pass
        raise HTTPException(status_code=status_code, detail=f"获取远程备份列表失败: {err_msg}")


def _verify_pg_dump_archive(archive_path: Path) -> Tuple[bool, Optional[str]]:
    """
    校验 PostgreSQL Custom Format (`.dump`) 归档文件全量数据块完整性。

    说明：`pg_restore -l` 仅读取文件头部目录（TOC），无法发现尾部截断；
    使用 `pg_restore -f -` 将归档流式解包至空设备可覆盖检查全部压缩数据段与表尾约束。
    """
    try:
        restore_exe = _find_pg_tool("pg_restore")
    except HTTPException as exc:
        return False, str(exc.detail)

    try:
        res = subprocess.run(
            [restore_exe, "-f", "-", str(archive_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            timeout=180,
        )
        if res.returncode == 0:
            return True, None
        err_msg = (res.stderr or "").strip() or f"pg_restore 退出码 {res.returncode}"
        return False, err_msg
    except subprocess.TimeoutExpired:
        return False, "pg_restore 完整性校验超时"
    except Exception as exc:
        return False, str(exc)


def _parse_content_range_header(value: Optional[str]) -> Optional[Tuple[int, int, Optional[int]]]:
    """解析 HTTP `Content-Range: bytes start-end/total` 响应头。"""
    if not value:
        return None
    m = re.match(r"^\s*bytes\s+(\d+)-(\d+)/(\d+|\*)\s*$", value, re.IGNORECASE)
    if not m:
        return None
    start = int(m.group(1))
    end = int(m.group(2))
    total = int(m.group(3)) if m.group(3) != "*" else None
    if start > end:
        return None
    return start, end, total


def _fetch_remote_backup_metadata(
    remote_url: str,
    headers: Dict[str, str],
    remote_filename: Optional[str] = None,
) -> Tuple[Optional[str], Optional[int]]:
    """查询远程备份列表，返回目标文件名及其精确字节大小。"""
    with httpx.Client(verify=False, follow_redirects=True, timeout=httpx.Timeout(20.0)) as client:
        resp = client.get(f"{remote_url}/api/v1/admin/database/backups", headers=headers)
        if resp.status_code != 200:
            raise HTTPException(
                status_code=resp.status_code if resp.status_code in (400, 401, 403, 404, 502, 503, 504) else 500,
                detail=f"查询远程备份列表失败 (HTTP {resp.status_code}): {resp.text[:300]}",
            )
        data = resp.json() or {}
        remote_backups = data.get("backups", []) or []
        if not remote_backups:
            raise HTTPException(status_code=404, detail="远程生产环境暂无任何备份文件可拉取")
        if not remote_filename:
            first = remote_backups[0]
            size_val = first.get("file_size")
            return first.get("filename"), int(size_val) if size_val is not None else None
        for item in remote_backups:
            if item.get("filename") == remote_filename:
                size_val = item.get("file_size")
                return remote_filename, int(size_val) if size_val is not None else None
        return remote_filename, None


class PullJob:
    """异步远程备份拉取任务状态与实时进度容器。"""

    def __init__(self, job_id: str, remote_url: str):
        self.job_id = job_id
        self.status = "running"
        self.phase = "init"
        self.message = "正在初始化远程拉取任务..."
        self.remote_url = remote_url
        self.remote_filename = ""
        self.local_filename = ""
        self.download_mode = ""
        self.downloaded_bytes = 0
        self.total_bytes: Optional[int] = None
        self.speed_bps = 0.0
        self.attempt = 1
        self.max_attempts = 4
        self.logs: List[str] = []
        self.result: Optional[Dict[str, Any]] = None
        self.error: Optional[str] = None
        self.cancel_requested = False
        self.created_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
        self.finished_at: Optional[str] = None
        self._started_mono = time.monotonic()
        self._dl_started_mono: Optional[float] = None
        self.lock = threading.Lock()

    def append_log(self, line: str) -> None:
        ts = datetime.now(tz=EAST_8).strftime("%H:%M:%S")
        with self.lock:
            self.logs.append(f"[{ts}] {line}")
            if len(self.logs) > 200:
                del self.logs[:-200]

    def update_progress(
        self,
        downloaded: int,
        total: Optional[int],
        mode: str,
        attempt: int,
        max_attempts: int,
    ) -> None:
        now = time.monotonic()
        with self.lock:
            if self._dl_started_mono is None or (attempt != self.attempt and mode == "stream_200"):
                self._dl_started_mono = now
            elapsed = max(0.2, now - (self._dl_started_mono or now))
            self.downloaded_bytes = downloaded
            if total is not None:
                self.total_bytes = total
            self.download_mode = mode
            self.attempt = attempt
            self.max_attempts = max_attempts
            self.speed_bps = downloaded / elapsed

    def snapshot(self) -> Dict[str, Any]:
        with self.lock:
            percent: Optional[float] = None
            eta_seconds: Optional[int] = None
            if self.total_bytes and self.total_bytes > 0:
                percent = round(min(100.0, (self.downloaded_bytes / self.total_bytes) * 100.0), 2)
                if self.speed_bps > 1.0 and self.downloaded_bytes < self.total_bytes:
                    eta_seconds = int((self.total_bytes - self.downloaded_bytes) / self.speed_bps)
            return {
                "ok": True,
                "job_id": self.job_id,
                "status": self.status,
                "phase": self.phase,
                "message": self.message,
                "remote_url": self.remote_url,
                "remote_filename": self.remote_filename,
                "local_filename": self.local_filename,
                "download_mode": self.download_mode,
                "downloaded_bytes": self.downloaded_bytes,
                "total_bytes": self.total_bytes,
                "percent": percent,
                "speed_bps": round(self.speed_bps, 1),
                "eta_seconds": eta_seconds,
                "attempt": self.attempt,
                "max_attempts": self.max_attempts,
                "logs": list(self.logs),
                "result": self.result,
                "error": self.error,
                "created_at": self.created_at,
                "finished_at": self.finished_at,
            }


PULL_JOBS: Dict[str, PullJob] = {}


class PullCancelledError(Exception):
    """用户主动取消远程拉取任务时抛出。"""


def _probe_direct_origin_base_url(
    remote_url: str,
    probe_url: str,
    headers: Dict[str, str],
    resp_headers: httpx.Headers,
    log_cb: Optional[Callable[[str], None]] = None,
) -> Optional[str]:
    """
    当远端经过 CDN（如 CloudFront）且返回 `X-Served-By` 源站域名时，
    探测该源站是否可直连并具备同等鉴权，若可用则切换直连源站加速。
    """
    via_val = (resp_headers.get("Via") or "").lower()
    origin_host = (resp_headers.get("X-Served-By") or "").strip()
    if not origin_host or not via_val:
        return None
    parsed_cur = urlparse(remote_url)
    if not parsed_cur.hostname or origin_host.lower() == parsed_cur.hostname.lower():
        return None
    if not re.match(r"^[A-Za-z0-9.-]+$", origin_host):
        return None

    candidate_base = f"{parsed_cur.scheme or 'https'}://{origin_host}"
    try:
        with httpx.Client(verify=False, follow_redirects=True, timeout=httpx.Timeout(6.0)) as probe_client:
            r = probe_client.get(f"{candidate_base}/api/v1/admin/database/backups", headers=headers)
            if r.status_code == 200:
                if log_cb:
                    log_cb(f"⚡ 检测到 CDN 节点 ({via_val[:40]})，已自动切换直连源站 {candidate_base} 加速下载")
                return candidate_base
    except Exception as exc:
        logger.debug("源站直连探测 %s 未通过，保持原地址: %s", candidate_base, exc)
    return None


def _compute_adaptive_slice_size(remaining_bytes: int, workers: int) -> int:
    """根据剩余字节数与并发度计算分片大小，兼顾少轮次与防长尾拖慢。"""
    if remaining_bytes <= 4 * 1024 * 1024:
        return 512 * 1024
    if remaining_bytes <= 20 * 1024 * 1024:
        return 1 * 1024 * 1024
    target_slices = max(24, workers * 2)
    raw = remaining_bytes // target_slices
    # 向上对齐到 256KB，并限制在 [1MB, 2MB] 区间
    aligned = ((raw + 256 * 1024 - 1) // (256 * 1024)) * (256 * 1024)
    return max(1 * 1024 * 1024, min(2 * 1024 * 1024, aligned))


def _download_remote_file_with_verification(
    download_url: str,
    temp_dest_path: Path,
    headers: Dict[str, str],
    expected_size: Optional[int],
    chunk_size: Optional[int] = None,
    max_retries: int = 4,
    range_workers: int = 12,
    prefer_direct_origin: bool = False,
    remote_url: str = "",
    remote_filename: str = "",
    progress_cb: Optional[Callable[[int, Optional[int], str, int, int], None]] = None,
    log_cb: Optional[Callable[[str], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> int:
    """
    安全拉取远程备份文件并校验字节完整性。

    - 支持自动探测 `X-Served-By` 直连源站绕开海外 CDN 限速；
    - 探测请求仅拉取 256 KB（或显式传入的 `chunk_size`），随后按自适应分片 + 每线程独立 Keep-Alive
      连接启动 12 路并发 Range 拉取，单分片支持断点续传与实时字节进度上报；
    - 若远端暂仅返回 200 全量流，强制使用 `Accept-Encoding: identity` + 单块读超时（45s），
      严格校验接收字节数 == `expected_size` / `Content-Length`，并实时回调下载字节进度。
    """
    base_headers = {**headers, "Accept-Encoding": "identity"}
    timeout_cfg = httpx.Timeout(connect=20.0, read=45.0, write=30.0, pool=20.0)
    last_error: Optional[Exception] = None
    active_download_url = download_url
    origin_probed = False
    adaptive_mode = chunk_size is None
    probe_slice_size = (256 * 1024) if adaptive_mode else int(chunk_size)

    def _check_cancel() -> None:
        if cancel_check and cancel_check():
            raise PullCancelledError("用户主动取消远程拉取任务")

    with httpx.Client(
        verify=False,
        follow_redirects=True,
        timeout=timeout_cfg,
        limits=httpx.Limits(max_connections=max(16, range_workers + 4), max_keepalive_connections=max(12, range_workers)),
    ) as client:
        for attempt in range(1, max_retries + 1):
            _check_cancel()
            if temp_dest_path.exists():
                temp_dest_path.unlink()

            probe_end = probe_slice_size - 1
            if expected_size is not None and expected_size > 0:
                probe_end = min(probe_end, expected_size - 1)
            probe_headers = {**base_headers, "Range": f"bytes=0-{probe_end}"}

            try:
                if log_cb:
                    log_cb(f"发起第 {attempt}/{max_retries} 次下载连接...")
                with client.stream("GET", active_download_url, headers=probe_headers) as resp:
                    if resp.status_code in (401, 403, 404):
                        err_body = resp.read().decode("utf-8", errors="ignore")
                        raise HTTPException(
                            status_code=resp.status_code,
                            detail=f"远程备份下载鉴权或文件异常 (HTTP {resp.status_code}): {err_body[:300]}",
                        )
                    if resp.status_code not in (200, 206):
                        err_body = resp.read().decode("utf-8", errors="ignore")
                        raise RuntimeError(f"HTTP {resp.status_code}: {err_body[:200]}")

                    if prefer_direct_origin and not origin_probed and remote_url and remote_filename:
                        origin_probed = True
                        fast_base = _probe_direct_origin_base_url(
                            remote_url=remote_url,
                            probe_url=active_download_url,
                            headers=headers,
                            resp_headers=resp.headers,
                            log_cb=log_cb,
                        )
                        if fast_base:
                            active_download_url = f"{fast_base}/api/v1/admin/database/backup/download/{quote(remote_filename)}"
                            # 切换源站后立即重连以获得全速直连流
                            raise RuntimeError("__SWITCHED_TO_ORIGIN__")

                    if resp.status_code == 206:
                        parsed_cr = _parse_content_range_header(resp.headers.get("Content-Range"))
                        if not parsed_cr or parsed_cr[0] != 0:
                            raise RuntimeError(f"远端返回异常 Content-Range: {resp.headers.get('Content-Range')}")
                        start, end, total_from_cr = parsed_cr
                        target_total = total_from_cr if total_from_cr is not None else expected_size
                        if expected_size is not None and total_from_cr is not None and expected_size != total_from_cr:
                            raise RuntimeError(f"远程文件总大小不一致: 列表={expected_size}, Content-Range={total_from_cr}")
                        if target_total is None or target_total <= 0:
                            raise RuntimeError("无法确定远程文件总大小，终止分片下载")

                        first_expected_len = end - start + 1
                        remaining_after_probe = max(0, target_total - first_expected_len)
                        slice_size = (
                            _compute_adaptive_slice_size(remaining_after_probe, range_workers)
                            if adaptive_mode
                            else int(chunk_size)
                        )
                        if log_cb:
                            log_cb(
                                f"远端已启用 HTTP Range 并发分片续传模式（{range_workers} 并发，单片 {max(1, slice_size // 1024)} KB）"
                            )

                        with open(temp_dest_path, "wb") as f:
                            f.truncate(target_total)

                        first_buf = bytearray()
                        for data in resp.iter_bytes(chunk_size=128 * 1024):
                            _check_cancel()
                            first_buf.extend(data)
                            if progress_cb:
                                progress_cb(len(first_buf), target_total, "range_parallel", attempt, max_retries)
                        if len(first_buf) != first_expected_len:
                            raise RuntimeError(f"首个分片字节不足: 期望 {first_expected_len}, 实际 {len(first_buf)}")

                        file_lock = threading.Lock()
                        progress_lock = threading.Lock()
                        total_downloaded = len(first_buf)
                        last_progress_ts = 0.0
                        with open(temp_dest_path, "r+b") as f:
                            f.seek(0)
                            f.write(first_buf)

                        slices: List[Tuple[int, int]] = []
                        cursor = len(first_buf)
                        while cursor < target_total:
                            s_end = min(cursor + slice_size - 1, target_total - 1)
                            slices.append((cursor, s_end))
                            cursor = s_end + 1

                        if slices:
                            thread_local = threading.local()
                            worker_clients: List[httpx.Client] = []
                            clients_lock = threading.Lock()

                            def _get_worker_client() -> httpx.Client:
                                wc = getattr(thread_local, "client", None)
                                if wc is None:
                                    wc = httpx.Client(
                                        verify=False,
                                        follow_redirects=True,
                                        timeout=timeout_cfg,
                                        limits=httpx.Limits(max_connections=4, max_keepalive_connections=2),
                                    )
                                    thread_local.client = wc
                                    with clients_lock:
                                        worker_clients.append(wc)
                                return wc

                            def _add_live_bytes(delta: int, force_emit: bool = False) -> None:
                                nonlocal total_downloaded, last_progress_ts
                                if delta == 0 and not force_emit:
                                    return
                                with progress_lock:
                                    total_downloaded = max(0, total_downloaded + delta)
                                    cur_total = total_downloaded
                                    now_t = time.monotonic()
                                    should_emit = (
                                        progress_cb is not None
                                        and (force_emit or now_t - last_progress_ts >= 0.2 or cur_total >= target_total)
                                    )
                                    if should_emit:
                                        last_progress_ts = now_t
                                if should_emit and progress_cb:
                                    progress_cb(cur_total, target_total, "range_parallel", attempt, max_retries)

                            def _fetch_slice(s_start: int, s_end: int) -> int:
                                part_expected = s_end - s_start + 1
                                last_p_err: Optional[Exception] = None
                                buf = bytearray()
                                live_reported = 0
                                for part_try in range(1, max_retries + 1):
                                    _check_cancel()
                                    # 若此前已收超过 64KB，从断点偏移继续拉取避免浪费带宽；极小切片重头拉取兼容单测
                                    if len(buf) < 64 * 1024:
                                        if live_reported > 0:
                                            _add_live_bytes(-live_reported)
                                            live_reported = 0
                                        buf.clear()
                                    req_start = s_start + len(buf)
                                    part_headers = {**base_headers, "Range": f"bytes={req_start}-{s_end}"}
                                    wc = _get_worker_client()
                                    try:
                                        with wc.stream("GET", active_download_url, headers=part_headers) as part_resp:
                                            if part_resp.status_code in (429, 503):
                                                raise RuntimeError(f"远端临时限流/繁忙 (HTTP {part_resp.status_code})")
                                            if part_resp.status_code != 206:
                                                raise RuntimeError(f"分片请求期望 206，实际返回 {part_resp.status_code}")
                                            part_cr = _parse_content_range_header(part_resp.headers.get("Content-Range"))
                                            if not part_cr or part_cr[0] != req_start or part_cr[1] != s_end:
                                                raise RuntimeError(
                                                    f"分片 Content-Range 错位: 期望 {req_start}-{s_end}, 实际 {part_resp.headers.get('Content-Range')}"
                                                )
                                            for data in part_resp.iter_bytes(chunk_size=128 * 1024):
                                                _check_cancel()
                                                buf.extend(data)
                                                live_reported += len(data)
                                                _add_live_bytes(len(data))
                                        if len(buf) != part_expected:
                                            raise RuntimeError(f"分片下载截断: 期望 {part_expected} 字节, 实际 {len(buf)} 字节")
                                        with file_lock:
                                            with open(temp_dest_path, "r+b") as f:
                                                f.seek(s_start)
                                                f.write(buf)
                                        _add_live_bytes(0, force_emit=True)
                                        return len(buf)
                                    except (HTTPException, PullCancelledError):
                                        raise
                                    except Exception as p_exc:
                                        last_p_err = p_exc
                                        if log_cb:
                                            log_cb(f"分片 [{s_start}-{s_end}] 第 {part_try}/{max_retries} 次重试: {p_exc}")
                                        if part_try < max_retries:
                                            time.sleep(min(2 ** (part_try - 1), 8))
                                raise RuntimeError(f"分片 [{s_start}-{s_end}] 连续重试失败: {last_p_err}")

                            workers = max(1, min(int(range_workers), len(slices)))
                            try:
                                with ThreadPoolExecutor(max_workers=workers) as pool:
                                    futures = [pool.submit(_fetch_slice, s0, s1) for s0, s1 in slices]
                                    for fut in as_completed(futures):
                                        fut.result()
                            finally:
                                for wc in worker_clients:
                                    try:
                                        wc.close()
                                    except Exception:
                                        pass

                        return total_downloaded

                    # 200 OK 全量流式模式（兼容未开启 Range 的远端服务端）
                    cl_header = resp.headers.get("Content-Length")
                    ce_header = (resp.headers.get("Content-Encoding") or "").strip().lower()
                    header_size = int(cl_header) if (cl_header and cl_header.isdigit() and ce_header in ("", "identity")) else None
                    if expected_size is not None and header_size is not None and expected_size != header_size:
                        raise RuntimeError(f"远程文件大小不匹配: 列表={expected_size}, Content-Length={header_size}")
                    target_total = expected_size if expected_size is not None else header_size
                    if log_cb:
                        log_cb(f"使用 200 单流校验下载模式（目标 {target_total or '未知'} 字节）")

                    written = 0
                    last_notify = 0.0
                    with open(temp_dest_path, "wb") as f:
                        for data in resp.iter_bytes(chunk_size=128 * 1024):
                            _check_cancel()
                            f.write(data)
                            written += len(data)
                            now_t = time.monotonic()
                            if progress_cb and (now_t - last_notify >= 0.25 or (target_total and written >= target_total)):
                                last_notify = now_t
                                progress_cb(written, target_total, "stream_200", attempt, max_retries)

                    if written <= 0:
                        raise RuntimeError("远程响应体为空 (0 字节)")
                    if target_total is not None and written != target_total:
                        raise RuntimeError(
                            f"远程流提前断开导致文件截断: 期望 {target_total} 字节, 实际仅接收 {written} 字节"
                        )
                    return written

            except (HTTPException, PullCancelledError):
                raise
            except Exception as exc:
                if str(exc) == "__SWITCHED_TO_ORIGIN__":
                    # 直连源站切换不消耗原有重试次数，立即重新以直连地址发起拉取
                    if temp_dest_path.exists():
                        temp_dest_path.unlink()
                    # 递归/重进一次等价于不计失败，但仍保留 max_retries 上限保护
                    return _download_remote_file_with_verification(
                        download_url=active_download_url,
                        temp_dest_path=temp_dest_path,
                        headers=headers,
                        expected_size=expected_size,
                        chunk_size=chunk_size,
                        max_retries=max_retries,
                        range_workers=range_workers,
                        prefer_direct_origin=False,
                        remote_url=remote_url,
                        remote_filename=remote_filename,
                        progress_cb=progress_cb,
                        log_cb=log_cb,
                        cancel_check=cancel_check,
                    )
                last_error = exc
                logger.warning(
                    "远程备份下载第 %s/%s 次尝试失败 (%s): %s",
                    attempt, max_retries, active_download_url, exc,
                )
                if log_cb:
                    log_cb(f"第 {attempt}/{max_retries} 次尝试中断: {exc}")
                if attempt < max_retries:
                    time.sleep(min(2 ** (attempt - 1), 8))

    raise HTTPException(
        status_code=502,
        detail=f"远程备份下载在重试 {max_retries} 次后仍未完整接收，已自动清理残缺文件: {last_error}",
    )


def _execute_remote_pull(
    payload: RemoteSyncPullPayload,
    session: AuthSession,
    job: Optional[PullJob] = None,
) -> Dict[str, Any]:
    """执行远程备份快照创建（可选）、拉取下载、字节校验与归档检验核心流程。"""
    def _log(msg: str) -> None:
        logger.info("[remote-pull] %s", msg)
        if job:
            job.append_log(msg)

    def _set_phase(phase: str, message: str) -> None:
        if job:
            with job.lock:
                job.phase = phase
                job.message = message

    def _is_cancelled() -> bool:
        return bool(job and job.cancel_requested)

    cfg = _load_remote_sync_config()
    if payload.remote_url:
        cfg["remote_url"] = payload.remote_url.strip()
    if payload.username:
        cfg["username"] = payload.username.strip()
    if payload.password:
        cfg["password"] = payload.password
    if payload.token:
        cfg["token"] = payload.token.strip()

    remote_url = str(cfg.get("remote_url") or "https://platform.smartview.top").rstrip("/")
    if job:
        with job.lock:
            job.remote_url = remote_url

    _set_phase("auth", "正在加载远程认证凭证...")
    token = _get_remote_auth_token(cfg, verify_token=False)

    def _build_headers(tok: str) -> Dict[str, str]:
        return {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Authorization": f"Bearer {tok}",
        }

    headers = _build_headers(token)

    do_create = payload.create_fresh_first if payload.create_fresh_first is not None else cfg.get("auto_create_before_pull", False)
    prefer_origin = payload.prefer_direct_origin if payload.prefer_direct_origin is not None else bool(cfg.get("prefer_direct_origin", True))
    target_filename = payload.filename
    expected_size: Optional[int] = None

    if do_create:
        _set_phase("creating_snapshot", "正在命令远程生产环境执行 pg_dump 生成即时快照...")
        _log(f"请求远程生产环境生成即时快照: {remote_url}")
        try:
            with httpx.Client(verify=False, follow_redirects=True, timeout=httpx.Timeout(300.0)) as client:
                c_resp = client.post(
                    f"{remote_url}/api/v1/admin/database/backup",
                    content=b"{}",
                    headers={**headers, "Content-Type": "application/json"},
                )
                if c_resp.status_code == 401:
                    _log("缓存凭证已失效，正在自动重新登录远程生产服务器...")
                    token = _get_remote_auth_token(cfg, force_relogin=True)
                    headers = _build_headers(token)
                    c_resp = client.post(
                        f"{remote_url}/api/v1/admin/database/backup",
                        content=b"{}",
                        headers={**headers, "Content-Type": "application/json"},
                    )
                if c_resp.status_code != 200:
                    raise HTTPException(
                        status_code=c_resp.status_code if c_resp.status_code in (400, 401, 403, 404, 502, 503, 504) else 500,
                        detail=f"在远程生产环境创建即时备份失败 (HTTP {c_resp.status_code}): {c_resp.text[:300]}",
                    )
                c_data = c_resp.json()
                if c_data and c_data.get("ok") and c_data.get("filename"):
                    target_filename = c_data.get("filename")
                    if c_data.get("file_size") is not None:
                        expected_size = int(c_data["file_size"])
                    _log(f"远程即时快照生成完毕: {target_filename} ({c_data.get('file_size_h') or expected_size})")
        except HTTPException:
            raise
        except httpx.TimeoutException as te:
            raise HTTPException(status_code=504, detail=f"在远程生产环境创建即时备份超时: {te}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"在远程生产环境创建即时备份失败: {e}")

    if _is_cancelled():
        raise PullCancelledError("用户主动取消远程拉取任务")

    _set_phase("resolving", "正在解析远程备份元数据与预期字节大小...")
    explicit_remote_name: Optional[str] = None
    if target_filename:
        raw_target_name = Path(target_filename).name
        if raw_target_name.startswith("远程_"):
            explicit_remote_name = raw_target_name[len("远程_"):]
        elif raw_target_name.startswith("远程"):
            explicit_remote_name = raw_target_name[len("远程"):]
        else:
            explicit_remote_name = raw_target_name

    if not explicit_remote_name or expected_size is None:
        try:
            try:
                resolved_name, listed_size = _fetch_remote_backup_metadata(remote_url, headers, explicit_remote_name)
            except HTTPException as meta_he:
                if meta_he.status_code == 401:
                    _log("缓存凭证已失效，正在自动重新登录远程生产服务器...")
                    token = _get_remote_auth_token(cfg, force_relogin=True)
                    headers = _build_headers(token)
                    resolved_name, listed_size = _fetch_remote_backup_metadata(remote_url, headers, explicit_remote_name)
                else:
                    raise
            remote_filename = resolved_name or explicit_remote_name
            if expected_size is None:
                expected_size = listed_size
        except HTTPException:
            if not explicit_remote_name:
                raise
            remote_filename = explicit_remote_name
        except Exception as e:
            if not explicit_remote_name:
                raise HTTPException(status_code=502, detail=f"查询远程最新备份文件失败: {e}")
            remote_filename = explicit_remote_name
            _log(f"查询远程大小元数据异常，将依赖响应头校验: {e}")
    else:
        remote_filename = explicit_remote_name

    if not remote_filename:
        raise HTTPException(status_code=404, detail="未能解析出有效的远程备份文件名")

    local_filename = f"远程_{remote_filename}"
    if job:
        with job.lock:
            job.remote_filename = remote_filename
            job.local_filename = local_filename
            job.total_bytes = expected_size

    DB_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    dest_path = DB_BACKUP_DIR / local_filename
    temp_dest_path = DB_BACKUP_DIR / f"{local_filename}.downloading_{uuid.uuid4().hex[:6]}"

    download_url = f"{remote_url}/api/v1/admin/database/backup/download/{quote(remote_filename)}"
    _set_phase("downloading", f"正在下载 {remote_filename}...")
    _log(f"开始拉取 {remote_filename}（预期大小: {expected_size or '未知'} 字节）-> {local_filename}")

    try:
        try:
            written_bytes = _download_remote_file_with_verification(
                download_url=download_url,
                temp_dest_path=temp_dest_path,
                headers=headers,
                expected_size=expected_size,
                prefer_direct_origin=prefer_origin,
                remote_url=remote_url,
                remote_filename=remote_filename,
                progress_cb=job.update_progress if job else None,
                log_cb=_log,
                cancel_check=_is_cancelled,
            )
        except HTTPException as dl_he:
            if dl_he.status_code == 401:
                _log("下载阶段缓存凭证失效，正在自动重新登录并重试...")
                token = _get_remote_auth_token(cfg, force_relogin=True)
                headers = _build_headers(token)
                written_bytes = _download_remote_file_with_verification(
                    download_url=download_url,
                    temp_dest_path=temp_dest_path,
                    headers=headers,
                    expected_size=expected_size,
                    prefer_direct_origin=prefer_origin,
                    remote_url=remote_url,
                    remote_filename=remote_filename,
                    progress_cb=job.update_progress if job else None,
                    log_cb=_log,
                    cancel_check=_is_cancelled,
                )
            else:
                raise

        if not temp_dest_path.exists():
            raise HTTPException(status_code=502, detail="远程备份下载后临时文件不存在")
        actual_size = temp_dest_path.stat().st_size
        if actual_size <= 0 or actual_size != written_bytes:
            raise HTTPException(
                status_code=502,
                detail=f"本地落盘字节数异常: actual={actual_size}, written={written_bytes}",
            )
        if expected_size is not None and actual_size != expected_size:
            raise HTTPException(
                status_code=502,
                detail=f"远程备份文件大小校验未通过（期望 {expected_size} 字节，实际 {actual_size} 字节），已丢弃损坏文件",
            )

        if not local_filename.lower().endswith(".sql"):
            _set_phase("verifying", "正在执行 pg_restore 全量归档完整性校验...")
            _log("下载字节核对一致，正在执行 pg_restore 全量数据段完整性校验...")
            archive_ok, archive_err = _verify_pg_dump_archive(temp_dest_path)
            if not archive_ok:
                raise HTTPException(
                    status_code=502,
                    detail=f"远程备份归档完整性校验失败（文件可能截断或损坏），已丢弃: {archive_err}",
                )
            _log("pg_restore 归档完整性校验通过！")

        if dest_path.exists():
            dest_path.unlink()
        temp_dest_path.replace(dest_path)

        st = dest_path.stat()
        size_mb = st.st_size / (1024 * 1024)
        size_str = f"{size_mb:.2f} MB" if size_mb >= 1 else f"{st.st_size / 1024:.1f} KB"
        _log(f"成功落盘正式备份: {local_filename} ({size_str})")

        audit_log.append_events([{
            "actor_user_id": session.username,
            "actor_display_name": getattr(session, 'unit', session.username),
            "action": "database_remote_sync_pull",
            "target_type": "database",
            "target_id": local_filename,
            "detail": {
                "remote_url": remote_url,
                "remote_filename": remote_filename,
                "local_filename": local_filename,
                "size": size_str,
                "file_size": st.st_size,
            }
        }])

        return {
            "ok": True,
            "filename": local_filename,
            "remote_filename": remote_filename,
            "file_size": st.st_size,
            "file_size_h": size_str,
            "created_at": datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S"),
            "message": f"成功从生产环境拉取并校验通过 {local_filename} ({size_str})"
        }
    except Exception:
        if temp_dest_path.exists():
            try:
                temp_dest_path.unlink()
            except Exception:
                pass
        raise


def _run_pull_job_thread(job: PullJob, payload: RemoteSyncPullPayload, session: AuthSession) -> None:
    try:
        res = _execute_remote_pull(payload, session, job=job)
        with job.lock:
            job.status = "completed"
            job.phase = "done"
            job.message = res.get("message") or "拉取完成"
            job.result = res
            if job.total_bytes is None:
                job.total_bytes = res.get("file_size")
            if res.get("file_size"):
                job.downloaded_bytes = int(res["file_size"])
            job.finished_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
    except PullCancelledError as ce:
        job.append_log(f"🛑 {ce}")
        with job.lock:
            job.status = "cancelled"
            job.phase = "cancelled"
            job.message = str(ce)
            job.error = str(ce)
            job.finished_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
    except HTTPException as he:
        job.append_log(f"❌ 拉取失败 (HTTP {he.status_code}): {he.detail}")
        with job.lock:
            job.status = "failed"
            job.phase = "error"
            job.message = str(he.detail)
            job.error = str(he.detail)
            job.finished_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
    except Exception as exc:
        logger.exception("异步远程拉取任务异常: %s", exc)
        job.append_log(f"❌ 拉取发生未预期异常: {exc}")
        with job.lock:
            job.status = "failed"
            job.phase = "error"
            job.message = str(exc)
            job.error = str(exc)
            job.finished_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")


@router.post("/admin/database/remote-sync/pull/start", summary="启动异步远程备份拉取任务（支持实时进度查询）")
def start_pull_remote_backup(payload: RemoteSyncPullPayload, session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    cfg = _load_remote_sync_config()
    remote_url = str(payload.remote_url or cfg.get("remote_url") or "https://platform.smartview.top").rstrip("/")
    job_id = f"pull_{uuid.uuid4().hex[:8]}"
    job = PullJob(job_id, remote_url)
    PULL_JOBS[job_id] = job
    thread = threading.Thread(target=_run_pull_job_thread, args=(job, payload, session), daemon=True)
    thread.start()
    return {
        "ok": True,
        "job_id": job_id,
        "status": "running",
        "created_at": job.created_at,
    }


@router.get("/admin/database/remote-sync/pull/job/{job_id}", summary="获取异步远程备份拉取实时进度与日志")
def get_pull_remote_backup_status(job_id: str, session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    job = PULL_JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="拉取任务不存在或已过期")
    return job.snapshot()


@router.post("/admin/database/remote-sync/pull/job/{job_id}/cancel", summary="取消正在执行的远程备份拉取任务")
def cancel_pull_remote_backup(job_id: str, session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    job = PULL_JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="拉取任务不存在")
    with job.lock:
        if job.status == "running":
            job.cancel_requested = True
            job.message = "正在取消任务并清理临时文件..."
    return {"ok": True, "job_id": job_id, "status": job.status}


@router.post("/admin/database/remote-sync/pull", summary="从远程生产环境拉取指定或最新备份文件至本地（同步兼容接口）")
def pull_remote_backup(payload: RemoteSyncPullPayload, session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    try:
        return _execute_remote_pull(payload, session, job=None)
    except PullCancelledError as ce:
        raise HTTPException(status_code=499, detail=str(ce))
    except HTTPException:
        raise
    except Exception as e:
        logger.error("下载远程备份包失败: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"下载远程备份包失败: {e}")


# --------------------------------------------------------------------------
# Cloudflare R2 云端备份配置与手动上传接口
# --------------------------------------------------------------------------

R2_UPLOAD_JOBS: Dict[str, r2_backup.R2UploadJob] = {}
R2_PULL_JOBS: Dict[str, r2_backup.R2PullJob] = {}


class R2ConfigPayload(BaseModel):
    account_id: Optional[str] = Field(None, description="Cloudflare Account ID")
    endpoint_url: Optional[str] = Field(None, description="R2 S3 API Endpoint URL")
    bucket_name: Optional[str] = Field(None, description="R2 Bucket 名称")
    access_key_id: Optional[str] = Field(None, description="R2 Access Key ID")
    secret_access_key: Optional[str] = Field(None, description="R2 Secret Access Key（留空表示保持已保存值）")
    region: Optional[str] = Field(None, description="S3 Region，R2 默认 auto")
    prefix: Optional[str] = Field(None, description="云端目录前缀，如 phoenix-backups")


class R2UploadStartPayload(BaseModel):
    db_mode: str = Field("fresh", description="数据库备份方式：fresh | existing | none")
    existing_db_filename: Optional[str] = Field(None, description="当 db_mode=existing 时指定的备份文件名")
    include_backend_data: bool = Field(True, description="是否打包上传 backend_data 目录")
    verify_db_before_upload: bool = Field(True, description="上传前校验 .dump 归档完整性")
    note: Optional[str] = Field(None, description="本次备份备注信息")


def _merge_r2_config(base_cfg: Dict[str, Any], payload: Optional[R2ConfigPayload]) -> Dict[str, Any]:
    merged = dict(base_cfg)
    if not payload:
        return merged
    if payload.account_id is not None:
        merged["account_id"] = payload.account_id.strip()
    if payload.endpoint_url is not None:
        merged["endpoint_url"] = payload.endpoint_url.strip().rstrip("/")
    if payload.bucket_name is not None:
        merged["bucket_name"] = payload.bucket_name.strip()
    if payload.access_key_id is not None:
        merged["access_key_id"] = payload.access_key_id.strip()
    if payload.secret_access_key is not None and payload.secret_access_key.strip() != "":
        merged["secret_access_key"] = payload.secret_access_key.strip()
    if payload.region is not None:
        merged["region"] = payload.region.strip() or "auto"
    if payload.prefix is not None:
        merged["prefix"] = r2_backup.normalize_prefix(payload.prefix) or "phoenix-backups"
    return merged


@router.get("/admin/r2-backup/config", summary="获取 Cloudflare R2 备份配置")
def get_r2_backup_config(session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    cfg = r2_backup.load_r2_config(DATA_ROOT)
    return {
        "ok": True,
        "config": r2_backup.mask_r2_config(cfg),
    }


@router.post("/admin/r2-backup/config", summary="保存 Cloudflare R2 备份配置")
def update_r2_backup_config(payload: R2ConfigPayload, session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    cfg = _merge_r2_config(r2_backup.load_r2_config(DATA_ROOT), payload)
    if cfg.get("endpoint_url") or cfg.get("account_id"):
        try:
            r2_backup.resolve_endpoint_url(cfg)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    r2_backup.save_r2_config(DATA_ROOT, cfg)
    audit_log.append_events([{
        "actor_user_id": session.username,
        "actor_display_name": getattr(session, "unit", session.username),
        "action": "r2_backup_config_save",
        "target_type": "r2_backup",
        "target_id": str(cfg.get("bucket_name") or ""),
        "detail": {
            "bucket_name": cfg.get("bucket_name", ""),
            "prefix": cfg.get("prefix", ""),
            "region": cfg.get("region", "auto"),
        },
    }])
    return {
        "ok": True,
        "message": "已保存 Cloudflare R2 备份配置",
        "config": r2_backup.mask_r2_config(cfg),
    }


@router.post("/admin/r2-backup/test", summary="测试 Cloudflare R2 连接与凭证")
def test_r2_backup_connection(
    payload: Optional[R2ConfigPayload] = None,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    cfg = _merge_r2_config(r2_backup.load_r2_config(DATA_ROOT), payload)
    try:
        client = r2_backup.R2S3Client.from_config(cfg, timeout_seconds=25.0)
        prefix = r2_backup.normalize_prefix(str(cfg.get("prefix") or ""))
        res = client.test_connection(prefix=prefix)
        return {
            "ok": True,
            "message": f"连接 R2 成功！存储桶 {res['bucket_name']} 可正常访问（当前前缀下采样命中 {res['sample_count']} 个对象）",
            **res,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except r2_backup.R2StorageError as exc:
        status_code = exc.status_code if exc.status_code in (400, 401, 403, 404, 502, 503, 504) else 502
        raise HTTPException(status_code=status_code, detail=str(exc))
    except Exception as exc:
        logger.exception("测试 R2 连接异常: %s", exc)
        raise HTTPException(status_code=500, detail=f"测试 R2 连接失败: {exc}")


@router.get("/admin/r2-backup/objects", summary="获取 Cloudflare R2 已上传备份对象列表")
def list_r2_backup_objects(
    prefix: Optional[str] = Query(None, description="可选指定前缀，默认使用配置前缀"),
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    cfg = r2_backup.load_r2_config(DATA_ROOT)
    target_prefix = (
        r2_backup.normalize_prefix(prefix)
        if prefix is not None
        else r2_backup.normalize_prefix(str(cfg.get("prefix") or "phoenix-backups"))
    )
    try:
        client = r2_backup.R2S3Client.from_config(cfg, timeout_seconds=30.0)
        objects = client.list_objects(prefix=target_prefix, max_objects=500)
        batches = r2_backup.group_objects_into_batches(objects, base_prefix=target_prefix)
        total_size = sum(int(item.get("size") or 0) for item in objects)
        return {
            "ok": True,
            "bucket_name": client.bucket_name,
            "prefix": target_prefix,
            "objects": objects,
            "batches": batches,
            "total_size": total_size,
            "total_size_h": r2_backup.format_size_human(total_size),
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except r2_backup.R2StorageError as exc:
        status_code = exc.status_code if exc.status_code in (400, 401, 403, 404, 502, 503, 504) else 502
        raise HTTPException(status_code=status_code, detail=str(exc))
    except Exception as exc:
        logger.exception("列举 R2 备份对象失败: %s", exc)
        raise HTTPException(status_code=500, detail=f"获取 R2 云端文件列表失败: {exc}")


@router.get("/admin/r2-backup/download", summary="从 Cloudflare R2 流式代理下载备份文件到本地")
def download_r2_backup_object(
    key: str = Query(..., description="R2 对象 Key"),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    token: Optional[str] = Query(None),
):
    auth_token = None
    if authorization and authorization.lower().startswith("bearer "):
        auth_token = authorization.split()[1]
    elif token:
        auth_token = token

    if not auth_token:
        raise HTTPException(status_code=401, detail="缺少认证信息")

    session = auth_manager.require_session(auth_token)
    _ensure_admin_console_access(session)

    clean_key = key.strip().lstrip("/")
    if not clean_key:
        raise HTTPException(status_code=400, detail="对象 Key 不能为空")

    cfg = r2_backup.load_r2_config(DATA_ROOT)
    try:
        client = r2_backup.R2S3Client.from_config(cfg, timeout_seconds=60.0)
        meta = client.head_object(clean_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except r2_backup.R2StorageError as exc:
        status_code = exc.status_code if exc.status_code in (400, 401, 403, 404, 502, 503, 504) else 502
        raise HTTPException(status_code=status_code, detail=str(exc))

    filename = Path(clean_key).name or "r2_backup_file"
    ascii_fallback = re.sub(r"[^\x20-\x7E]", "_", filename).replace('"', "_") or "r2_backup_file"
    encoded_name = quote(filename, safe="")
    headers = {
        "Content-Disposition": f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{encoded_name}",
        "Cache-Control": "no-transform",
        "X-Accel-Buffering": "no",
    }
    if meta.get("size") is not None:
        headers["Content-Length"] = str(meta["size"])

    audit_log.append_events([{
        "actor_user_id": session.username,
        "actor_display_name": getattr(session, "unit", session.username),
        "action": "r2_backup_download_object",
        "target_type": "r2_backup",
        "target_id": clean_key,
        "detail": {"bucket_name": client.bucket_name, "key": clean_key, "size": meta.get("size")},
    }])

    return StreamingResponse(
        client.iter_object_chunks(clean_key),
        media_type=meta.get("content_type") or "application/octet-stream",
        headers=headers,
    )


@router.get("/admin/r2-backup/manifest", summary="读取 Cloudflare R2 备份批次清单 manifest.json")
def get_r2_backup_manifest(
    key: str = Query(..., description="manifest.json 的 R2 对象 Key"),
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    clean_key = key.strip().lstrip("/")
    if not clean_key:
        raise HTTPException(status_code=400, detail="清单 Key 不能为空")
    cfg = r2_backup.load_r2_config(DATA_ROOT)
    try:
        client = r2_backup.R2S3Client.from_config(cfg, timeout_seconds=30.0)
        raw = client.get_object_bytes(clean_key)
        parsed = json.loads(raw.decode("utf-8"))
        return {"ok": True, "key": clean_key, "manifest": parsed}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"解析清单文件失败: {exc}")
    except r2_backup.R2StorageError as exc:
        status_code = exc.status_code if exc.status_code in (400, 401, 403, 404, 502, 503, 504) else 502
        raise HTTPException(status_code=status_code, detail=str(exc))
    except Exception as exc:
        logger.exception("读取 R2 manifest 失败: %s", exc)
        raise HTTPException(status_code=500, detail=f"读取清单文件失败: {exc}")


class R2BatchDeletePayload(BaseModel):
    keys: List[str] = Field(..., description="要删除的 R2 对象 Key 列表")


@router.post("/admin/r2-backup/batch/delete", summary="批量删除 Cloudflare R2 中整批备份对象")
def delete_r2_backup_batch(
    payload: R2BatchDeletePayload,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    clean_keys = [k.strip().lstrip("/") for k in (payload.keys or []) if k and k.strip().lstrip("/")]
    if not clean_keys:
        raise HTTPException(status_code=400, detail="请提供至少一个待删除对象 Key")
    cfg = r2_backup.load_r2_config(DATA_ROOT)
    try:
        client = r2_backup.R2S3Client.from_config(cfg, timeout_seconds=30.0)
        res = client.delete_objects(clean_keys)
        audit_log.append_events([{
            "actor_user_id": session.username,
            "actor_display_name": getattr(session, "unit", session.username),
            "action": "r2_backup_delete_batch",
            "target_type": "r2_backup",
            "target_id": f"{len(clean_keys)} files",
            "detail": {"bucket_name": client.bucket_name, "keys": res["deleted"]},
        }])
        return {
            "ok": True,
            "message": f"已删除该批次共 {res['deleted_count']} 个云端文件",
            **res,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except r2_backup.R2StorageError as exc:
        status_code = exc.status_code if exc.status_code in (400, 401, 403, 404, 502, 503, 504) else 502
        raise HTTPException(status_code=status_code, detail=str(exc))
    except Exception as exc:
        logger.exception("批量删除 R2 备份对象失败: %s", exc)
        raise HTTPException(status_code=500, detail=f"批量删除云端对象失败: {exc}")


@router.delete("/admin/r2-backup/object", summary="删除 Cloudflare R2 中指定备份对象")
def delete_r2_backup_object(
    key: str = Query(..., description="R2 对象 Key"),
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    clean_key = key.strip().lstrip("/")
    if not clean_key:
        raise HTTPException(status_code=400, detail="对象 Key 不能为空")
    cfg = r2_backup.load_r2_config(DATA_ROOT)
    try:
        client = r2_backup.R2S3Client.from_config(cfg, timeout_seconds=30.0)
        client.delete_object(clean_key)
        audit_log.append_events([{
            "actor_user_id": session.username,
            "actor_display_name": getattr(session, "unit", session.username),
            "action": "r2_backup_delete_object",
            "target_type": "r2_backup",
            "target_id": clean_key,
            "detail": {"bucket_name": client.bucket_name, "key": clean_key},
        }])
        return {"ok": True, "message": f"已删除云端对象 {clean_key}", "key": clean_key}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except r2_backup.R2StorageError as exc:
        status_code = exc.status_code if exc.status_code in (400, 401, 403, 404, 502, 503, 504) else 502
        raise HTTPException(status_code=status_code, detail=str(exc))
    except Exception as exc:
        logger.exception("删除 R2 备份对象失败: %s", exc)
        raise HTTPException(status_code=500, detail=f"删除云端对象失败: {exc}")


def _update_r2_last_backup_status(status_val: str, message: str, batch_prefix: str = "") -> None:
    cfg = r2_backup.load_r2_config(DATA_ROOT)
    cfg["last_backup_at"] = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
    cfg["last_backup_status"] = status_val
    cfg["last_backup_message"] = message
    if batch_prefix:
        cfg["last_backup_prefix"] = batch_prefix
    r2_backup.save_r2_config(DATA_ROOT, cfg)


def _execute_r2_upload_job(
    job: r2_backup.R2UploadJob,
    payload: R2UploadStartPayload,
    cfg: Dict[str, Any],
    client: r2_backup.R2S3Client,
    existing_db_path: Optional[Path],
    batch_stamp: str,
    session: AuthSession,
) -> None:
    staging_tar_path: Optional[Path] = None
    try:
        def _is_cancelled() -> bool:
            return job.cancel_requested

        upload_items: List[Tuple[str, Path, str, str]] = []  # (kind, local_path, object_key, content_type)
        db_meta: Optional[Dict[str, Any]] = None
        data_meta: Optional[Dict[str, Any]] = None

        # 1. 准备数据库快照 (.dump)
        if payload.db_mode == "fresh":
            job.set_phase("pg_dump", "正在服务器执行 pg_dump 生成最新数据库快照...")
            job.append_log("开始执行 pg_dump -Fc 导出最新数据库全量快照...")
            dump_path, dump_name, dump_size, dump_size_h = _create_pg_dump_archive()
            job.append_log(f"数据库快照生成完成: {dump_name} ({dump_size_h})")
            if _is_cancelled():
                raise r2_backup.R2CancelledError("任务已取消")

            if payload.verify_db_before_upload:
                job.set_phase("verify_dump", f"正在校验 {dump_name} 归档完整性...", dump_name)
                valid, err = _verify_pg_dump_archive(dump_path)
                if not valid:
                    raise HTTPException(status_code=500, detail=f"新建数据库快照校验未通过: {err}")
                job.append_log(f"数据库快照完整性校验通过: {dump_name}")

            db_key = f"{job.batch_prefix}/{dump_name}"
            upload_items.append(("database", dump_path, db_key, "application/octet-stream"))
            db_meta = {
                "mode": "fresh",
                "filename": dump_name,
                "object_key": db_key,
                "size": dump_size,
                "size_h": dump_size_h,
                "sha256": r2_backup.compute_file_sha256(dump_path),
            }
        elif payload.db_mode == "existing" and existing_db_path is not None:
            dump_name = existing_db_path.name
            dump_size = existing_db_path.stat().st_size
            dump_size_h = r2_backup.format_size_human(dump_size)
            if payload.verify_db_before_upload:
                job.set_phase("verify_dump", f"正在校验已有备份 {dump_name} 完整性...", dump_name)
                valid, err = _verify_pg_dump_archive(existing_db_path)
                if not valid:
                    raise HTTPException(status_code=400, detail=f"所选数据库备份文件校验未通过: {err}")
                job.append_log(f"已有数据库备份校验通过: {dump_name}")

            db_key = f"{job.batch_prefix}/{dump_name}"
            upload_items.append(("database", existing_db_path, db_key, "application/octet-stream"))
            db_meta = {
                "mode": "existing",
                "filename": dump_name,
                "object_key": db_key,
                "size": dump_size,
                "size_h": dump_size_h,
                "sha256": r2_backup.compute_file_sha256(existing_db_path),
            }

        if _is_cancelled():
            raise r2_backup.R2CancelledError("任务已取消")

        # 2. 打包 backend_data (.tar.gz，自动排除 shared/db_backup)
        if payload.include_backend_data:
            tar_filename = f"backend_data_{batch_stamp}.tar.gz"
            staging_dir = r2_backup.get_r2_staging_dir(DATA_ROOT)
            staging_tar_path = staging_dir / f"{job.job_id}_{tar_filename}"
            job.set_phase("pack_data", "正在打包服务器 backend_data 目录（自动排除 shared/db_backup）...", tar_filename)
            job.append_log("开始打包 backend_data 目录（已自动排除 shared/db_backup 与暂存文件）...")
            pack_info = r2_backup.package_backend_data(DATA_ROOT, staging_tar_path, cancel_cb=_is_cancelled)
            job.append_log(
                f"backend_data 打包完成: {tar_filename}（共 {pack_info['file_count']} 个文件，压缩后 {pack_info['archive_size_h']}）"
            )
            tar_key = f"{job.batch_prefix}/{tar_filename}"
            upload_items.append(("backend_data", staging_tar_path, tar_key, "application/gzip"))
            data_meta = {
                "filename": tar_filename,
                "object_key": tar_key,
                "file_count": pack_info["file_count"],
                "source_bytes": pack_info["source_bytes"],
                "size": pack_info["archive_bytes"],
                "size_h": pack_info["archive_size_h"],
                "sha256": r2_backup.compute_file_sha256(staging_tar_path),
            }

        if _is_cancelled():
            raise r2_backup.R2CancelledError("任务已取消")

        # 3. 逐个上传文件到 Cloudflare R2
        total_upload_bytes = sum(item[1].stat().st_size for item in upload_items)
        with job.lock:
            job.total_bytes = total_upload_bytes

        completed_before = 0
        uploaded_results: List[Dict[str, Any]] = []
        for kind, local_path, obj_key, content_type in upload_items:
            file_size = local_path.stat().st_size
            file_size_h = r2_backup.format_size_human(file_size)
            job.set_phase("uploading", f"正在上传 {local_path.name} 到 R2 ({file_size_h})...", local_path.name)
            job.append_log(f"开始上传 [{kind}] -> s3://{client.bucket_name}/{obj_key} ({file_size_h})")

            def _on_progress(cur_uploaded: int, _file_total: int, base: int = completed_before) -> None:
                job.update_upload_progress(base, cur_uploaded, total_upload_bytes)

            up_res = client.upload_file(
                local_path=local_path,
                object_key=obj_key,
                content_type=content_type,
                progress_cb=_on_progress,
                cancel_cb=_is_cancelled,
            )
            completed_before += file_size
            job.update_upload_progress(completed_before, 0, total_upload_bytes)
            job.append_log(f"上传完成: {obj_key} (ETag: {up_res.get('etag') or '-'})")
            uploaded_results.append({
                "kind": kind,
                "key": obj_key,
                "size": file_size,
                "size_h": file_size_h,
                "etag": up_res.get("etag") or "",
            })

        # 4. 写入批次清单 manifest.json
        job.set_phase("manifest", "正在写入云端批次清单 manifest.json...", "manifest.json")
        manifest = {
            "batch_stamp": batch_stamp,
            "created_at": datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S"),
            "operator": session.username,
            "hostname": socket.gethostname(),
            "note": (payload.note or "").strip(),
            "bucket_name": client.bucket_name,
            "batch_prefix": job.batch_prefix,
            "database": db_meta,
            "backend_data": data_meta,
            "total_bytes": total_upload_bytes,
            "total_size_h": r2_backup.format_size_human(total_upload_bytes),
        }
        manifest_key = f"{job.batch_prefix}/manifest.json"
        client.put_bytes(
            manifest_key,
            json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
            content_type="application/json; charset=utf-8",
        )
        job.append_log(f"批次清单已上传: {manifest_key}")

        summary_msg = (
            f"已成功上传 {len(uploaded_results)} 个备份文件到 R2 "
            f"({client.bucket_name}/{job.batch_prefix}/，合计 {r2_backup.format_size_human(total_upload_bytes)})"
        )
        _update_r2_last_backup_status("completed", summary_msg, job.batch_prefix)
        audit_log.append_events([{
            "actor_user_id": session.username,
            "actor_display_name": getattr(session, "unit", session.username),
            "action": "r2_backup_upload",
            "target_type": "r2_backup",
            "target_id": job.batch_prefix,
            "detail": {
                "bucket_name": client.bucket_name,
                "batch_prefix": job.batch_prefix,
                "total_bytes": total_upload_bytes,
                "files": [item["key"] for item in uploaded_results],
            },
        }])

        with job.lock:
            job.status = "completed"
            job.phase = "done"
            job.message = summary_msg
            job.result = {
                "bucket_name": client.bucket_name,
                "batch_prefix": job.batch_prefix,
                "manifest_key": manifest_key,
                "uploaded_files": uploaded_results,
                "total_bytes": total_upload_bytes,
                "total_size_h": r2_backup.format_size_human(total_upload_bytes),
            }
            job.finished_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
    except r2_backup.R2CancelledError as ce:
        job.append_log(f"🛑 {ce}")
        _update_r2_last_backup_status("cancelled", str(ce), job.batch_prefix)
        with job.lock:
            job.status = "cancelled"
            job.phase = "cancelled"
            job.message = str(ce)
            job.error = str(ce)
            job.finished_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
    except HTTPException as he:
        err_msg = str(he.detail)
        job.append_log(f"❌ 备份上传失败: {err_msg}")
        _update_r2_last_backup_status("failed", err_msg)
        with job.lock:
            job.status = "failed"
            job.phase = "error"
            job.message = err_msg
            job.error = err_msg
            job.finished_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
    except Exception as exc:
        logger.exception("执行 R2 备份上传任务异常: %s", exc)
        err_msg = str(exc)
        job.append_log(f"❌ 备份上传异常: {err_msg}")
        _update_r2_last_backup_status("failed", err_msg)
        with job.lock:
            job.status = "failed"
            job.phase = "error"
            job.message = err_msg
            job.error = err_msg
            job.finished_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
    finally:
        if staging_tar_path and staging_tar_path.exists():
            try:
                staging_tar_path.unlink()
            except Exception as clean_exc:
                logger.warning("清理 R2 临时打包文件失败 (%s): %s", staging_tar_path, clean_exc)


@router.post("/admin/r2-backup/upload/start", summary="启动异步 R2 备份上传任务")
def start_r2_backup_upload(
    payload: R2UploadStartPayload,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    if payload.db_mode not in ("fresh", "existing", "none"):
        raise HTTPException(status_code=400, detail="db_mode 必须是 fresh、existing 或 none")
    if payload.db_mode == "none" and not payload.include_backend_data:
        raise HTTPException(status_code=400, detail="请至少选择上传数据库备份或 backend_data 目录之一")

    existing_db_path: Optional[Path] = None
    if payload.db_mode == "existing":
        raw_name = (payload.existing_db_filename or "").strip()
        if not raw_name:
            raise HTTPException(status_code=400, detail="请选择要上传的服务器数据库备份文件")
        safe_name = Path(raw_name).name
        candidate = (DB_BACKUP_DIR / safe_name).resolve()
        if candidate.parent != DB_BACKUP_DIR.resolve() or not candidate.exists() or not candidate.is_file():
            raise HTTPException(status_code=404, detail=f"指定的数据库备份文件不存在: {safe_name}")
        existing_db_path = candidate

    cfg = r2_backup.load_r2_config(DATA_ROOT)
    try:
        client = r2_backup.R2S3Client.from_config(cfg, timeout_seconds=120.0)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    base_prefix = r2_backup.normalize_prefix(str(cfg.get("prefix") or "phoenix-backups")) or "phoenix-backups"
    batch_stamp = datetime.now(tz=EAST_8).strftime("%Y%m%d_%H%M%S")
    batch_prefix = f"{base_prefix}/{batch_stamp}"

    job_id = f"r2_{uuid.uuid4().hex[:8]}"
    job = r2_backup.R2UploadJob(job_id=job_id, bucket_name=client.bucket_name, batch_prefix=batch_prefix)
    R2_UPLOAD_JOBS[job_id] = job

    thread = threading.Thread(
        target=_execute_r2_upload_job,
        args=(job, payload, cfg, client, existing_db_path, batch_stamp, session),
        daemon=True,
    )
    thread.start()
    return {
        "ok": True,
        "job_id": job_id,
        "status": "running",
        "bucket_name": client.bucket_name,
        "batch_prefix": batch_prefix,
        "created_at": job.created_at,
    }


@router.get("/admin/r2-backup/upload/job/{job_id}", summary="获取 R2 备份上传任务实时进度")
def get_r2_backup_upload_job(job_id: str, session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    job = R2_UPLOAD_JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="R2 上传任务不存在或已过期")
    return job.snapshot()


@router.post("/admin/r2-backup/upload/job/{job_id}/cancel", summary="取消正在执行的 R2 备份上传任务")
def cancel_r2_backup_upload_job(job_id: str, session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    job = R2_UPLOAD_JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="R2 上传任务不存在")
    with job.lock:
        if job.status == "running":
            job.cancel_requested = True
            job.message = "正在取消上传任务并清理暂存文件..."
    return {"ok": True, "job_id": job_id, "status": job.status}


class R2PullRestoreStartPayload(BaseModel):
    key: str = Field(..., description="R2 中待恢复的数据库备份对象 Key（.dump/.sql/.bak/.custom）")
    manifest_key: Optional[str] = Field(None, description="可选同批次 manifest.json Key，用于自动读取 SHA-256 校验")
    expected_sha256: Optional[str] = Field(None, description="可选预期 SHA-256 摘要")
    verify_archive: bool = Field(True, description="下载后执行 pg_restore 全量归档完整性校验（非 .sql）")


def _try_resolve_manifest_sha256(
    client: r2_backup.R2S3Client,
    object_key: str,
    manifest_key: Optional[str],
    target_filename: str,
    job: r2_backup.R2PullJob,
) -> Optional[str]:
    """尝试从同批次 manifest.json 解析目标数据库文件的 SHA-256；不存在时返回 None 不阻断流程。"""
    candidate_manifest_key = (manifest_key or "").strip().lstrip("/")
    if not candidate_manifest_key and "/" in object_key:
        parent_prefix = object_key.rsplit("/", 1)[0]
        candidate_manifest_key = f"{parent_prefix}/manifest.json"
    if not candidate_manifest_key:
        return None
    try:
        raw = client.get_object_bytes(candidate_manifest_key)
        manifest = json.loads(raw.decode("utf-8"))
        db_info = manifest.get("database") if isinstance(manifest, dict) else None
        if not isinstance(db_info, dict):
            return None
        db_sha = str(db_info.get("sha256") or "").strip().lower()
        db_key = str(db_info.get("key") or "").strip().lstrip("/")
        db_fn = str(db_info.get("filename") or "").strip()
        if db_sha and (db_key == object_key or db_fn == target_filename):
            job.append_log(f"已从批次清单读取 SHA-256 校验基准: {db_sha[:16]}...")
            return db_sha
    except Exception as exc:
        logger.debug("尝试读取 R2 manifest 校验信息跳过 (%s): %s", candidate_manifest_key, exc)
    return None


def _execute_r2_pull_restore_job(
    job: r2_backup.R2PullJob,
    payload: R2PullRestoreStartPayload,
    client: r2_backup.R2S3Client,
    session: AuthSession,
) -> None:
    clean_key = job.object_key
    safe_name = job.filename
    DB_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    final_path = (DB_BACKUP_DIR / safe_name).resolve()
    if final_path.parent != DB_BACKUP_DIR.resolve():
        with job.lock:
            job.status = "failed"
            job.error = "非法备份文件名，拒绝写入"
            job.message = job.error
            job.finished_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
        return

    tmp_path = DB_BACKUP_DIR / f".{safe_name}.downloading_{job.job_id}"

    def _is_cancelled() -> bool:
        with job.lock:
            return bool(job.cancel_requested)

    try:
        if _is_cancelled():
            raise r2_backup.R2CancelledError("任务已取消")

        job.set_phase("meta", "正在读取云端文件元数据与校验基准...")
        meta = client.head_object(clean_key)
        expected_size = int(meta.get("size") or 0)
        with job.lock:
            job.total_bytes = expected_size
        job.append_log(
            f"目标云端对象: {clean_key}（{r2_backup.format_size_human(expected_size) if expected_size > 0 else '未知大小'}）"
        )

        expected_sha256 = (payload.expected_sha256 or "").strip().lower() or None
        if not expected_sha256:
            expected_sha256 = _try_resolve_manifest_sha256(
                client=client,
                object_key=clean_key,
                manifest_key=payload.manifest_key,
                target_filename=safe_name,
                job=job,
            )

        if _is_cancelled():
            raise r2_backup.R2CancelledError("任务已取消")

        job.set_phase("downloading", f"正在从 R2 流式拉取 {safe_name}...")
        job.append_log(f"开始从 R2 下载到本地临时文件: {tmp_path.name}")
        dl_res = client.download_file(
            object_key=clean_key,
            dest_path=tmp_path,
            total_size=expected_size,
            progress_cb=lambda done, total: job.update_download_progress(done, total),
            cancel_cb=_is_cancelled,
            log_cb=job.append_log,
        )
        actual_size = int(dl_res["size"])
        actual_sha256 = str(dl_res["sha256"]).lower()
        size_h = r2_backup.format_size_human(actual_size)
        job.append_log(f"✅ 下载完成：{size_h}，SHA-256: {actual_sha256[:16]}...")

        if expected_sha256:
            job.set_phase("verify_sha256", "正在比对 SHA-256 摘要完整性...")
            if actual_sha256 != expected_sha256:
                raise RuntimeError(
                    f"SHA-256 完整性校验失败（预期 {expected_sha256[:16]}...，实际 {actual_sha256[:16]}...），已丢弃临时文件，禁止用于还原"
                )
            job.append_log("✅ SHA-256 校验通过")

        if payload.verify_archive and not safe_name.lower().endswith(".sql"):
            job.set_phase("verify_archive", "正在执行 pg_restore 全量归档数据块校验...")
            job.append_log("开始执行 pg_restore -f - 全量归档校验...")
            valid, err_msg = _verify_pg_dump_archive(tmp_path)
            if not valid:
                raise RuntimeError(f"备份归档完整性校验失败（文件可能损坏或截断，已丢弃临时文件）: {err_msg}")
            job.append_log("✅ pg_restore 全量归档校验通过")

        if _is_cancelled():
            raise r2_backup.R2CancelledError("任务已取消")

        # 原子替换写入本地备份目录，避免损坏或半成品覆盖现有文件
        os.replace(str(tmp_path), str(final_path))
        job.append_log(f"✅ 已安全落盘至服务器备份目录: {safe_name}")

        summary_msg = f"已从 R2 拉取并校验完成 {safe_name}（{size_h}），可立即配置并还原数据库"
        audit_log.append_events([{
            "actor_user_id": session.username,
            "actor_display_name": getattr(session, "unit", session.username),
            "action": "r2_backup_pull_restore",
            "target_type": "r2_backup",
            "target_id": clean_key,
            "detail": {
                "bucket_name": client.bucket_name,
                "key": clean_key,
                "filename": safe_name,
                "size": actual_size,
                "sha256": actual_sha256,
                "sha256_verified": bool(expected_sha256),
                "archive_verified": bool(payload.verify_archive and not safe_name.lower().endswith(".sql")),
            },
        }])

        with job.lock:
            job.status = "completed"
            job.phase = "done"
            job.message = summary_msg
            job.result = {
                "filename": safe_name,
                "key": clean_key,
                "file_size": actual_size,
                "file_size_h": size_h,
                "sha256": actual_sha256,
                "sha256_verified": bool(expected_sha256),
                "archive_verified": bool(payload.verify_archive and not safe_name.lower().endswith(".sql")),
            }
            job.finished_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
    except r2_backup.R2CancelledError as ce:
        with job.lock:
            job.status = "cancelled"
            job.phase = "cancelled"
            job.message = str(ce)
            job.error = str(ce)
            job.finished_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
        job.append_log(f"🛑 {ce}")
    except r2_backup.R2StorageError as exc:
        err_msg = str(exc)
        with job.lock:
            job.status = "failed"
            job.phase = "failed"
            job.message = err_msg
            job.error = err_msg
            job.finished_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
        job.append_log(f"❌ {err_msg}")
    except Exception as exc:
        logger.exception("执行 R2 数据库备份拉取校验异常: %s", exc)
        err_msg = str(exc)
        with job.lock:
            job.status = "failed"
            job.phase = "failed"
            job.message = err_msg
            job.error = err_msg
            job.finished_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
        job.append_log(f"❌ {err_msg}")
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception as clean_exc:
                logger.warning("清理 R2 下载临时文件失败 (%s): %s", tmp_path, clean_exc)


@router.post("/admin/r2-backup/restore/pull-start", summary="从 Cloudflare R2 异步拉取并校验数据库备份以准备恢复")
def start_r2_backup_pull_restore(
    payload: R2PullRestoreStartPayload,
    session: AuthSession = Depends(get_current_session),
):
    _ensure_admin_console_access(session)
    clean_key = (payload.key or "").strip().lstrip("/")
    if not clean_key:
        raise HTTPException(status_code=400, detail="请指定待恢复的 R2 数据库备份对象 Key")
    if not r2_backup.is_database_backup_key(clean_key):
        allowed = "、".join(r2_backup.ALLOWED_RESTORE_DB_SUFFIXES)
        raise HTTPException(status_code=400, detail=f"仅支持从数据库备份文件（{allowed}）恢复数据库")

    safe_name = Path(clean_key).name
    cfg = r2_backup.load_r2_config(DATA_ROOT)
    try:
        client = r2_backup.R2S3Client.from_config(cfg, timeout_seconds=120.0)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    job_id = f"r2pull_{uuid.uuid4().hex[:8]}"
    job = r2_backup.R2PullJob(
        job_id=job_id,
        bucket_name=client.bucket_name,
        object_key=clean_key,
        filename=safe_name,
    )
    R2_PULL_JOBS[job_id] = job
    threading.Thread(
        target=_execute_r2_pull_restore_job,
        args=(job, payload, client, session),
        daemon=True,
    ).start()

    return {
        "ok": True,
        "job_id": job_id,
        "status": "running",
        "bucket_name": client.bucket_name,
        "object_key": clean_key,
        "filename": safe_name,
        "created_at": job.created_at,
    }


@router.get("/admin/r2-backup/restore/pull-job/{job_id}", summary="获取 R2 数据库备份拉取与校验任务实时进度")
def get_r2_backup_pull_restore_job(job_id: str, session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    job = R2_PULL_JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="R2 拉取任务不存在或已过期")
    return job.snapshot()


@router.post("/admin/r2-backup/restore/pull-job/{job_id}/cancel", summary="取消正在执行的 R2 数据库备份拉取任务")
def cancel_r2_backup_pull_restore_job(job_id: str, session: AuthSession = Depends(get_current_session)):
    _ensure_admin_console_access(session)
    job = R2_PULL_JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="R2 拉取任务不存在")
    with job.lock:
        if job.status == "running":
            job.cancel_requested = True
            job.message = "正在取消下载任务并清理临时文件..."
    return {"ok": True, "job_id": job_id, "status": job.status}



