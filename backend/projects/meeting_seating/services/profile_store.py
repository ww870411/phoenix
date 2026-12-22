# -*- coding: utf-8 -*-
"""会议排座助手数据库存储服务（表：meeting.seating_profiles）。

按边/排管理座位数量，支持多存档、隐藏桌椅与花盆位置调整，并记录最后保存账号名 saved_by。
首次访问时若数据库表为空且本地旧版 seating_profiles.json 存在，会自动幂等迁移历史存档。
"""

from __future__ import annotations

import copy
import json
import os
import threading
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import psycopg2
from psycopg2.extras import Json, RealDictCursor

from backend.services.project_data_paths import get_project_config_dir

PROJECT_KEY = "meeting_seating"
DATA_SUBPATH = "meeting/meeting_seating"
CONFIG_FILENAME = "seating_profiles.json"
PUBLIC_PROFILE_ID = "default_square_3x4"
PUBLIC_PROFILE_NAME = "默认实景回字布局"
PUBLIC_PROFILE_OWNER = "common"
_STORE_LOCK = threading.RLock()
_SCHEMA_SQL_PATH = Path(__file__).resolve().parents[3] / "sql" / "meeting_schema.sql"
_SCHEMA_READY = False

VALID_ZONES = ("front", "innerLeft", "innerRight", "innerRear", "left", "right", "rear")
FIXED_ZONES = ("front", "innerLeft", "innerRight", "innerRear")
VALID_EMPTY_SEAT_DISPLAY = ("label", "dash", "blank")


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def resolve_profiles_config_path() -> Path:
    """返回会议排座配置文件绝对路径（统一归口至 backend_data/projects/meeting/meeting_seating/config/）。"""
    config_dir = get_project_config_dir(DATA_SUBPATH)
    config_dir.mkdir(parents=True, exist_ok=True)
    return (config_dir / CONFIG_FILENAME).resolve()


def _make_row(
    row_id: str,
    label: str,
    zone: str,
    seat_count: Optional[int] = None,
    hidden: bool = False,
    table_count: Optional[int] = None,
) -> Dict[str, Any]:
    resolved_table_count = table_count if table_count is not None else (4 if zone == "rear" else 3)
    resolved_seat_count = seat_count if seat_count is not None else (8 if zone == "rear" else 6)
    seats = [
        {"id": f"{row_id}-{i + 1}", "name": "", "hidden": False}
        for i in range(max(0, min(24, resolved_seat_count)))
    ]
    return {
        "id": row_id,
        "label": label,
        "zone": zone,
        "tableCount": resolved_table_count,
        "hidden": hidden,
        "seats": seats,
    }


def build_default_layout() -> Dict[str, Any]:
    """构建贴合实景会议室的默认平面布局（共 61 席：屏幕席 6、主席席 7、其余各排 8 席）。"""
    rows = [
        _make_row("A", "屏幕席", "front", 6, table_count=3),
        _make_row("B", "主席席", "innerLeft", 7, table_count=3),
        _make_row("C", "右侧内排", "innerRight", 8, table_count=3),
        _make_row("D", "回字桌后排", "innerRear", 8, table_count=3),
        _make_row("E", "右侧外围排", "right", 8, table_count=3),
        _make_row("F", "后方第1排", "rear", 8, table_count=4),
        _make_row("G", "后方第2排", "rear", 8, table_count=4),
        _make_row("H", "后方第3排", "rear", 8, table_count=4),
    ]
    plants = [
        {"id": "P-1", "x": 335, "y": 420, "label": "花盆 1", "hidden": False},
        {"id": "P-2", "x": 560, "y": 420, "label": "花盆 2", "hidden": False},
        {"id": "P-3", "x": 335, "y": 660, "label": "花盆 3", "hidden": False},
        {"id": "P-4", "x": 565, "y": 665, "label": "花盆 4", "hidden": False},
    ]
    return {
        "version": 3,
        "meeting": "会议座位安排图",
        "subtitle": "",
        "paper": "portrait",
        "mono": False,
        "numbers": False,
        "emptySeatDisplay": "label",
        "flip": False,
        "showHiddenPreview": False,
        "room": {
            "door": {"enabled": True, "label": "双开出入口（外开）"},
            "equipmentRoom": {"enabled": True, "label": "设备室"},
            "leftWindows": 4,
            "rightWindows": 4,
            "screenLabel": "显示屏 / 会场正前方",
        },
        "rows": rows,
        "plants": plants,
        "seq": 10,
    }


def _migrate_v2_tables_to_rows(tables: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """兼容迁移旧版 v2 tables 数据至按边/排管理的 rows 结构。"""
    default_rows = build_default_layout()["rows"]
    zone_by_gid = {r["id"]: r["zone"] for r in default_rows}
    grouped: Dict[str, Dict[str, Any]] = {}
    for tbl in tables:
        if not isinstance(tbl, dict):
            continue
        gid = str(tbl.get("groupId") or "G")[:16]
        if gid not in grouped:
            grouped[gid] = {
                "id": gid,
                "label": str(tbl.get("groupLabel") or gid)[:32],
                "zone": zone_by_gid.get(gid, "rear"),
                "tableCount": 3,
                "hidden": bool(tbl.get("hidden", False)),
                "seats": [],
            }
        else:
            if not tbl.get("hidden", False):
                grouped[gid]["hidden"] = False
        for s in tbl.get("seats") or []:
            if isinstance(s, dict):
                grouped[gid]["seats"].append(
                    {
                        "id": str(s.get("id") or f"{gid}-{len(grouped[gid]['seats']) + 1}")[:40],
                        "name": str(s.get("name") or "")[:40],
                        "hidden": bool(s.get("hidden", False)),
                    }
                )
    rows = list(grouped.values())
    existing_zones = {r["zone"] for r in rows}
    for dr in default_rows:
        if dr["zone"] in FIXED_ZONES and dr["zone"] not in existing_zones:
            rows.append(copy.deepcopy(dr))
    return rows


def _sanitize_layout(raw: Any) -> Dict[str, Any]:
    """规范化按边/排管理的布局结构，兼容旧版数据迁移。"""
    default = build_default_layout()
    if not isinstance(raw, dict):
        return default

    layout = copy.deepcopy(default)
    layout["version"] = 3
    layout["meeting"] = str(raw.get("meeting") or "会议座位安排图")[:100]
    layout["subtitle"] = str(raw.get("subtitle") or "")[:120]
    layout["paper"] = "portrait" if raw.get("paper") == "portrait" else "landscape"
    layout["mono"] = bool(raw.get("mono", False))
    layout["numbers"] = bool(raw.get("numbers", True))
    empty_disp = raw.get("emptySeatDisplay")
    layout["emptySeatDisplay"] = empty_disp if empty_disp in VALID_EMPTY_SEAT_DISPLAY else "label"
    layout["flip"] = bool(raw.get("flip", False))
    layout["showHiddenPreview"] = bool(raw.get("showHiddenPreview", False))
    seq = raw.get("seq", 10)
    layout["seq"] = seq if isinstance(seq, int) and 10 <= seq < 1_000_000 else 10

    room_raw = raw.get("room")
    if isinstance(room_raw, dict):
        room = layout["room"]
        if isinstance(room_raw.get("leftWindows"), int):
            room["leftWindows"] = max(0, min(8, room_raw["leftWindows"]))
        if isinstance(room_raw.get("rightWindows"), int):
            room["rightWindows"] = max(0, min(8, room_raw["rightWindows"]))
        if isinstance(room_raw.get("screenLabel"), str):
            room["screenLabel"] = room_raw["screenLabel"][:60]
        door_raw = room_raw.get("door")
        if isinstance(door_raw, dict):
            room["door"]["enabled"] = bool(door_raw.get("enabled", True))
            if isinstance(door_raw.get("label"), str):
                room["door"]["label"] = door_raw["label"][:32]
        eq_raw = room_raw.get("equipmentRoom")
        if isinstance(eq_raw, dict):
            room["equipmentRoom"]["enabled"] = bool(eq_raw.get("enabled", True))
            if isinstance(eq_raw.get("label"), str):
                room["equipmentRoom"]["label"] = eq_raw["label"][:24]

    rows_raw = raw.get("rows")
    if not isinstance(rows_raw, list) and isinstance(raw.get("tables"), list):
        rows_raw = _migrate_v2_tables_to_rows(raw["tables"])

    if isinstance(rows_raw, list):
        cleaned_rows: List[Dict[str, Any]] = []
        seen_ids = set()
        for idx, item in enumerate(rows_raw[:30]):
            if not isinstance(item, dict):
                continue
            rid = str(item.get("id") or f"R{idx + 1}")[:16]
            if rid in seen_ids:
                rid = f"R{idx + 10}"
            seen_ids.add(rid)
            zone = str(item.get("zone") or "rear")
            if zone not in VALID_ZONES:
                zone = "rear"
            label = str(item.get("label") or rid)[:32]
            hidden = bool(item.get("hidden", False))
            seats_in = item.get("seats") if isinstance(item.get("seats"), list) else item.get("names")
            cleaned_seats: List[Dict[str, Any]] = []
            if isinstance(seats_in, list):
                for s_idx, s in enumerate(seats_in[:24]):
                    if isinstance(s, dict):
                        cleaned_seats.append(
                            {
                                "id": str(s.get("id") or f"{rid}-{s_idx + 1}")[:40],
                                "name": str(s.get("name") or "")[:40],
                                "hidden": bool(s.get("hidden", False)),
                            }
                        )
                    elif isinstance(s, str):
                        cleaned_seats.append(
                            {
                                "id": f"{rid}-{s_idx + 1}",
                                "name": s[:40],
                                "hidden": False,
                            }
                        )
            cleaned_rows.append(
                {
                    "id": rid,
                    "label": label,
                    "zone": zone,
                    "tableCount": 4 if zone == "rear" else 3,
                    "hidden": hidden,
                    "seats": cleaned_seats,
                }
            )
        # 确保中央回字四边至少各有一条记录
        for fz in FIXED_ZONES:
            if not any(r["zone"] == fz for r in cleaned_rows):
                fallback = next(r for r in default["rows"] if r["zone"] == fz)
                cleaned_rows.append(copy.deepcopy(fallback))
        layout["rows"] = cleaned_rows

    plants_raw = raw.get("plants")
    if isinstance(plants_raw, list):
        cleaned_plants: List[Dict[str, Any]] = []
        for idx, p in enumerate(plants_raw[:20]):
            if not isinstance(p, dict):
                continue
            cleaned_plants.append(
                {
                    "id": str(p.get("id") or f"P-{idx + 1}")[:32],
                    "x": int(p.get("x") or 0),
                    "y": int(p.get("y") or 0),
                    "label": str(p.get("label") or f"花盆 {idx + 1}")[:24],
                    "hidden": bool(p.get("hidden", False)),
                }
            )
        layout["plants"] = cleaned_plants

    return layout


def _summarize_layout(layout: Dict[str, Any]) -> Dict[str, int]:
    rows = layout.get("rows") or []
    visible_rows = 0
    total_seats = 0
    assigned_seats = 0
    for row in rows:
        if row.get("hidden"):
            continue
        visible_rows += 1
        for seat in row.get("seats") or []:
            if seat.get("hidden"):
                continue
            total_seats += 1
            if str(seat.get("name") or "").strip():
                assigned_seats += 1
    return {
        "row_count": visible_rows,
        "total_seats": total_seats,
        "assigned_seats": assigned_seats,
    }


def _is_public_profile(profile: Dict[str, Any]) -> bool:
    """判定是否为全员共用的公共模板。"""
    return str(profile.get("id") or "") == PUBLIC_PROFILE_ID


def _is_visible_to(profile: Dict[str, Any], viewer: str) -> bool:
    """公共模板对所有授权账号可见；其他布局仅对保存该布局的账号可见。"""
    if _is_public_profile(profile):
        return True
    clean_viewer = str(viewer or "").strip()
    if not clean_viewer:
        return False
    return str(profile.get("saved_by") or "").strip() == clean_viewer


def _can_edit_profile(profile: Dict[str, Any], viewer: str, viewer_is_global_admin: bool = False) -> bool:
    """公共模板允许 Global_admin 直接修改保存；私有布局仅原保存账号可修改。"""
    if _is_public_profile(profile):
        return bool(viewer_is_global_admin)
    clean_viewer = str(viewer or "").strip()
    owner = str(profile.get("saved_by") or "").strip()
    if not clean_viewer:
        return False
    return bool(owner) and owner == clean_viewer


def _profile_meta(profile: Dict[str, Any], viewer: str = "", viewer_is_global_admin: bool = False) -> Dict[str, Any]:
    layout = profile.get("layout") or {}
    is_public = _is_public_profile(profile)
    return {
        "id": profile["id"],
        "name": profile["name"],
        "saved_by": str(profile.get("saved_by") or ""),
        "is_public": is_public,
        "can_edit": _can_edit_profile(profile, viewer, viewer_is_global_admin) if viewer else True,
        "created_at": profile.get("created_at") or "",
        "updated_at": profile.get("updated_at") or "",
        "summary": _summarize_layout(layout),
    }


def _get_db_connection():
    """获取 PostgreSQL 连接（优先 DATABASE_URL，回退 5432 业务库）。"""
    urls: List[str] = []
    env_url = os.getenv("DATABASE_URL")
    if env_url:
        urls.append(env_url)
    urls.extend(
        [
            "postgresql://postgres:postgres@localhost:5432/phoenix",
            "postgresql://postgres:postgres@127.0.0.1:5432/phoenix",
        ]
    )
    last_err: Optional[Exception] = None
    for url in urls:
        try:
            return psycopg2.connect(url, connect_timeout=3)
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"无法连接 PostgreSQL 数据库，最后错误: {last_err}")


def _serialize_timestamp(val: Any) -> str:
    if isinstance(val, datetime):
        return val.isoformat(timespec="seconds")
    if isinstance(val, date):
        return val.isoformat()
    return str(val or "")


def _parse_timestamp_or_now(val: Any) -> str:
    raw = str(val or "").strip()
    if raw:
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).isoformat()
        except ValueError:
            pass
    return _now_iso()


def _load_legacy_json_seed() -> Optional[Dict[str, Any]]:
    """按新路径 -> 旧路径顺序读取历史 seating_profiles.json，用于首次空表自动迁移。"""
    candidates = [
        (get_project_config_dir(DATA_SUBPATH) / CONFIG_FILENAME).resolve(),
        (get_project_config_dir(PROJECT_KEY) / CONFIG_FILENAME).resolve(),
    ]
    for path in candidates:
        if not path.exists():
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        profiles = raw.get("profiles") if isinstance(raw, dict) else None
        if not isinstance(profiles, list) or not profiles:
            continue
        normalized_profiles: List[Dict[str, Any]] = []
        seen_ids = set()
        for item in profiles:
            if not isinstance(item, dict):
                continue
            pid = str(item.get("id") or uuid.uuid4().hex[:10]).strip()
            if not pid or pid in seen_ids:
                continue
            seen_ids.add(pid)
            normalized_profiles.append(
                {
                    "id": pid,
                    "name": str(item.get("name") or "未命名方案").strip()[:60] or "未命名方案",
                    "saved_by": str(item.get("saved_by") or "").strip(),
                    "created_at": _parse_timestamp_or_now(item.get("created_at")),
                    "updated_at": _parse_timestamp_or_now(item.get("updated_at")),
                    "layout": _sanitize_layout(item.get("layout")),
                }
            )
        if not normalized_profiles:
            continue
        active_id = str(raw.get("active_id") or "")
        if active_id not in {p["id"] for p in normalized_profiles}:
            active_id = normalized_profiles[0]["id"]
        return {"active_id": active_id, "profiles": normalized_profiles}
    return None


def _row_to_profile(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": str(row["id"]),
        "name": str(row["name"]),
        "saved_by": str(row.get("saved_by") or ""),
        "created_at": _serialize_timestamp(row.get("created_at")),
        "updated_at": _serialize_timestamp(row.get("updated_at")),
        "layout": _sanitize_layout(row.get("layout")),
        "is_active": bool(row.get("is_active", False)),
    }


def _ensure_schema_and_seed(conn) -> None:
    """线程安全地确保 meeting.seating_profiles 表存在；空表时优先从历史 JSON 迁移。"""
    global _SCHEMA_READY
    with conn.cursor() as cur:
        if not _SCHEMA_READY:
            cur.execute("SELECT to_regclass('meeting.seating_profiles');")
            if cur.fetchone()[0] is None:
                ddl = _SCHEMA_SQL_PATH.read_text(encoding="utf-8")
                cur.execute(ddl)
                conn.commit()
            _SCHEMA_READY = True

        cur.execute("SELECT COUNT(*) FROM meeting.seating_profiles;")
        count = int(cur.fetchone()[0] or 0)
        if count > 0:
            return

        seed = _load_legacy_json_seed()
        if seed is None:
            now = _now_iso()
            seed = {
                "active_id": PUBLIC_PROFILE_ID,
                "profiles": [
                    {
                        "id": PUBLIC_PROFILE_ID,
                        "name": PUBLIC_PROFILE_NAME,
                        "saved_by": PUBLIC_PROFILE_OWNER,
                        "created_at": now,
                        "updated_at": now,
                        "layout": build_default_layout(),
                    }
                ],
            }

        active_id = seed["active_id"]
        for p in seed["profiles"]:
            owner_val = PUBLIC_PROFILE_OWNER if _is_public_profile(p) else p.get("saved_by", "")
            cur.execute(
                """
                INSERT INTO meeting.seating_profiles (id, name, layout, is_active, saved_by, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s::timestamptz, %s::timestamptz)
                ON CONFLICT (id) DO NOTHING;
                """,
                (
                    p["id"],
                    p["name"],
                    Json(p["layout"]),
                    p["id"] == active_id,
                    owner_val,
                    p["created_at"],
                    p["updated_at"],
                ),
            )
    conn.commit()


def _fetch_all_profiles(cur) -> tuple[str, List[Dict[str, Any]]]:
    cur.execute(
        """
        SELECT id, name, layout, is_active, saved_by, created_at, updated_at
        FROM meeting.seating_profiles
        ORDER BY created_at ASC, id ASC;
        """
    )
    rows = [_row_to_profile(dict(r)) for r in cur.fetchall()]
    active = next((p for p in rows if p.get("is_active")), rows[0] if rows else None)
    active_id = active["id"] if active else ""
    return active_id, rows


def _public_profile(profile: Dict[str, Any], viewer: str = "", viewer_is_global_admin: bool = False) -> Dict[str, Any]:
    return {
        "id": profile["id"],
        "name": profile["name"],
        "saved_by": profile.get("saved_by", ""),
        "is_public": _is_public_profile(profile),
        "can_edit": _can_edit_profile(profile, viewer, viewer_is_global_admin) if viewer else True,
        "created_at": profile.get("created_at", ""),
        "updated_at": profile.get("updated_at", ""),
        "layout": copy.deepcopy(profile["layout"]),
    }


def _pick_visible_active(visible: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """严格从当前账号可见的布局中挑选默认激活存档，避免跨账号泄露。"""
    if not visible:
        return None
    flagged = next((p for p in visible if p.get("is_active")), None)
    if flagged:
        return flagged
    private_rows = [p for p in visible if not _is_public_profile(p)]
    if private_rows:
        return max(private_rows, key=lambda p: (p.get("updated_at") or "", p.get("id") or ""))
    return visible[0]


def list_profiles(viewer_username: str = "", viewer_is_global_admin: bool = True) -> Dict[str, Any]:
    clean_viewer = str(viewer_username or "").strip()
    with _STORE_LOCK:
        conn = _get_db_connection()
        try:
            _ensure_schema_and_seed(conn)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                _, all_profiles = _fetch_all_profiles(cur)
                visible = [p for p in all_profiles if _is_visible_to(p, clean_viewer)] if clean_viewer else all_profiles
                if not visible:
                    raise KeyError("暂无可用布局存档，请先确认公共模板「默认实景回字布局」存在")
                active_profile = _pick_visible_active(visible)
                assert active_profile is not None
                return {
                    "config_path": "meeting.seating_profiles",
                    "active_id": active_profile["id"],
                    "profiles": [_profile_meta(p, clean_viewer, viewer_is_global_admin) for p in visible],
                    "active_profile": _public_profile(active_profile, clean_viewer, viewer_is_global_admin),
                }
        finally:
            conn.close()


def get_profile(profile_id: str, viewer_username: str = "", viewer_is_global_admin: bool = True) -> Optional[Dict[str, Any]]:
    clean_viewer = str(viewer_username or "").strip()
    with _STORE_LOCK:
        conn = _get_db_connection()
        try:
            _ensure_schema_and_seed(conn)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT id, name, layout, is_active, saved_by, created_at, updated_at
                    FROM meeting.seating_profiles
                    WHERE id = %s;
                    """,
                    (profile_id,),
                )
                row = cur.fetchone()
                if not row:
                    return None
                profile = _row_to_profile(dict(row))
                if clean_viewer and not _is_visible_to(profile, clean_viewer):
                    raise PermissionError("无权查看其他账号的布局存档")
                return _public_profile(profile, clean_viewer, viewer_is_global_admin)
        finally:
            conn.close()


def create_profile(
    name: str,
    layout: Optional[Dict[str, Any]] = None,
    source_profile_id: Optional[str] = None,
    activate: bool = True,
    saved_by: str = "",
) -> Dict[str, Any]:
    clean_name = str(name or "").strip()[:60]
    if not clean_name:
        raise ValueError("存档名称不能为空")
    if clean_name == PUBLIC_PROFILE_NAME:
        raise ValueError(f"「{PUBLIC_PROFILE_NAME}」为公共模板名称，不可重复使用")
    clean_saved_by = str(saved_by or "").strip()[:80]

    with _STORE_LOCK:
        conn = _get_db_connection()
        try:
            _ensure_schema_and_seed(conn)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                if layout is not None:
                    base_layout = _sanitize_layout(layout)
                elif source_profile_id:
                    cur.execute(
                        "SELECT id, name, layout, is_active, saved_by, created_at, updated_at FROM meeting.seating_profiles WHERE id = %s;",
                        (source_profile_id,),
                    )
                    src = cur.fetchone()
                    if src is None:
                        raise KeyError("源存档不存在")
                    src_profile = _row_to_profile(dict(src))
                    if clean_saved_by and not _is_visible_to(src_profile, clean_saved_by):
                        raise PermissionError("无权复制其他账号的布局存档")
                    base_layout = _sanitize_layout(src_profile["layout"])
                else:
                    base_layout = build_default_layout()

                if activate:
                    cur.execute("UPDATE meeting.seating_profiles SET is_active = FALSE WHERE is_active = TRUE;")

                new_id = f"p_{uuid.uuid4().hex[:10]}"
                cur.execute(
                    """
                    INSERT INTO meeting.seating_profiles (id, name, layout, is_active, saved_by, created_at, updated_at)
                    VALUES (%s, %s, %s, %s, %s, NOW(), NOW())
                    RETURNING id, name, layout, is_active, saved_by, created_at, updated_at;
                    """,
                    (new_id, clean_name, Json(base_layout), bool(activate), clean_saved_by),
                )
                created = _public_profile(_row_to_profile(dict(cur.fetchone())), clean_saved_by)
                _, all_profiles = _fetch_all_profiles(cur)
                visible = [p for p in all_profiles if _is_visible_to(p, clean_saved_by)] if clean_saved_by else all_profiles
                active_profile = _pick_visible_active(visible)
                active_id = created["id"] if activate else (active_profile["id"] if active_profile else created["id"])
            conn.commit()
            return {
                "active_id": active_id,
                "profile": created,
                "profiles": [_profile_meta(p, clean_saved_by) for p in visible],
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def update_profile(
    profile_id: str,
    layout: Optional[Dict[str, Any]] = None,
    name: Optional[str] = None,
    saved_by: str = "",
    viewer_is_global_admin: bool = True,
) -> Dict[str, Any]:
    clean_saved_by = str(saved_by or "").strip()[:80]
    with _STORE_LOCK:
        conn = _get_db_connection()
        try:
            _ensure_schema_and_seed(conn)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT id, name, layout, is_active, saved_by, created_at, updated_at
                    FROM meeting.seating_profiles
                    WHERE id = %s;
                    """,
                    (profile_id,),
                )
                existing_row = cur.fetchone()
                if existing_row is None:
                    raise KeyError("目标存档不存在")
                existing = _row_to_profile(dict(existing_row))
                is_public = _is_public_profile(existing)

                if clean_saved_by and not _is_visible_to(existing, clean_saved_by):
                    raise PermissionError("无权修改其他账号的布局存档")
                if is_public:
                    if name is not None and str(name).strip()[:60] != PUBLIC_PROFILE_NAME:
                        raise ValueError(f"公共模板「{PUBLIC_PROFILE_NAME}」不可重命名")
                    if clean_saved_by and not _can_edit_profile(existing, clean_saved_by, viewer_is_global_admin):
                        raise PermissionError(
                            f"「{PUBLIC_PROFILE_NAME}」为公共模板，仅限 Global_admin 直接修改保存"
                        )
                elif name is not None:
                    clean_name_check = str(name).strip()[:60]
                    if not clean_name_check:
                        raise ValueError("存档名称不能为空")
                    if clean_name_check == PUBLIC_PROFILE_NAME:
                        raise ValueError(f"「{PUBLIC_PROFILE_NAME}」为公共模板名称，不可重复使用")

                sets = ["updated_at = NOW()"]
                params: List[Any] = []
                if name is not None:
                    sets.append("name = %s")
                    params.append(str(name).strip()[:60])
                if layout is not None:
                    sets.append("layout = %s")
                    params.append(Json(_sanitize_layout(layout)))
                if is_public:
                    sets.append("saved_by = %s")
                    params.append(PUBLIC_PROFILE_OWNER)
                elif clean_saved_by:
                    sets.append("saved_by = %s")
                    params.append(clean_saved_by)
                params.append(profile_id)

                cur.execute(
                    f"""
                    UPDATE meeting.seating_profiles
                    SET {", ".join(sets)}
                    WHERE id = %s
                    RETURNING id, name, layout, is_active, saved_by, created_at, updated_at;
                    """,
                    params,
                )
                updated = _public_profile(_row_to_profile(dict(cur.fetchone())), clean_saved_by)
                _, all_profiles = _fetch_all_profiles(cur)
                visible = [p for p in all_profiles if _is_visible_to(p, clean_saved_by)] if clean_saved_by else all_profiles
                active_profile = _pick_visible_active(visible)
                active_id = active_profile["id"] if active_profile else updated["id"]
            conn.commit()
            return {
                "active_id": active_id,
                "profile": updated,
                "profiles": [_profile_meta(p, clean_saved_by) for p in visible],
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def rename_profile(profile_id: str, name: str, saved_by: str = "") -> Dict[str, Any]:
    return update_profile(profile_id=profile_id, name=name, saved_by=saved_by)


def activate_profile(profile_id: str, viewer_username: str = "") -> Dict[str, Any]:
    clean_viewer = str(viewer_username or "").strip()
    with _STORE_LOCK:
        conn = _get_db_connection()
        try:
            _ensure_schema_and_seed(conn)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT id, name, layout, is_active, saved_by, created_at, updated_at
                    FROM meeting.seating_profiles
                    WHERE id = %s;
                    """,
                    (profile_id,),
                )
                existing_row = cur.fetchone()
                if existing_row is None:
                    raise KeyError("目标存档不存在")
                existing = _row_to_profile(dict(existing_row))
                if clean_viewer and not _is_visible_to(existing, clean_viewer):
                    raise PermissionError("无权切换到其他账号的布局存档")

                cur.execute("UPDATE meeting.seating_profiles SET is_active = FALSE WHERE is_active = TRUE;")
                cur.execute(
                    """
                    UPDATE meeting.seating_profiles
                    SET is_active = TRUE
                    WHERE id = %s
                    RETURNING id, name, layout, is_active, saved_by, created_at, updated_at;
                    """,
                    (profile_id,),
                )
                target = _public_profile(_row_to_profile(dict(cur.fetchone())), clean_viewer)
                _, all_profiles = _fetch_all_profiles(cur)
                visible = [p for p in all_profiles if _is_visible_to(p, clean_viewer)] if clean_viewer else all_profiles
            conn.commit()
            return {
                "active_id": target["id"],
                "profile": target,
                "profiles": [_profile_meta(p, clean_viewer) for p in visible],
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def delete_profile(profile_id: str, viewer_username: str = "") -> Dict[str, Any]:
    clean_viewer = str(viewer_username or "").strip()
    with _STORE_LOCK:
        conn = _get_db_connection()
        try:
            _ensure_schema_and_seed(conn)
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    "SELECT id, name, is_active, saved_by, created_at, updated_at FROM meeting.seating_profiles ORDER BY created_at ASC, id ASC;"
                )
                all_rows = cur.fetchall()
                if len(all_rows) <= 1:
                    raise ValueError("至少保留一个布局存档")
                target = next((r for r in all_rows if r["id"] == profile_id), None)
                if target is None:
                    raise KeyError("目标存档不存在")
                if _is_public_profile(target):
                    raise ValueError(f"公共模板「{PUBLIC_PROFILE_NAME}」不可删除")
                if clean_viewer and not _is_visible_to(target, clean_viewer):
                    raise PermissionError("无权删除其他账号的布局存档")

                cur.execute("DELETE FROM meeting.seating_profiles WHERE id = %s;", (profile_id,))
                if target["is_active"]:
                    fallback_id = next(
                        (r["id"] for r in all_rows if r["id"] != profile_id and _is_visible_to(r, clean_viewer)),
                        next(r["id"] for r in all_rows if r["id"] != profile_id),
                    )
                    cur.execute("UPDATE meeting.seating_profiles SET is_active = TRUE WHERE id = %s;", (fallback_id,))
                _, all_profiles = _fetch_all_profiles(cur)
                visible = [p for p in all_profiles if _is_visible_to(p, clean_viewer)] if clean_viewer else all_profiles
                active_profile = _pick_visible_active(visible) or all_profiles[0]
            conn.commit()
            return {
                "active_id": active_profile["id"],
                "active_profile": _public_profile(active_profile, clean_viewer),
                "profiles": [_profile_meta(p, clean_viewer) for p in visible],
            }
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
