# -*- coding: utf-8 -*-
"""会议助手 - 讲话记录数据库服务（schema: meeting）。

支持 PostgreSQL `DATABASE_URL` 环境变量与本机 5434 / 容器 5432 端口自适应回退。
"""

from __future__ import annotations

import logging
import os
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import psycopg2
from psycopg2.extras import RealDictCursor

logger = logging.getLogger(__name__)

# 预设 7 个精炼主题短标签（后续新增会议仍可自由扩展任意标签）
DEFAULT_TOPICS: List[str] = [
    "供热运行",
    "作风管理",
    "考核制度",
    "稽查廉洁",
    "降本算账",
    "战略市场",
    "企业文化",
]

_SCHEMA_SQL_PATH = Path(__file__).resolve().parents[3] / "sql" / "meeting_schema.sql"
_SCHEMA_READY = False
_SCHEMA_LOCK = threading.Lock()


def get_db_connection():
    """获取 PostgreSQL 连接，优先 DATABASE_URL，回退本机 5434 与容器 5432。"""
    urls: List[str] = []
    env_url = os.getenv("DATABASE_URL")
    if env_url:
        urls.append(env_url)
    urls.extend(
        [
            "postgresql://postgres:postgres@localhost:5434/phoenix",
            "postgresql://postgres:postgres@127.0.0.1:5434/phoenix",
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


def ensure_meeting_schema(force: bool = False) -> None:
    """幂等且线程安全地确保 meeting schema 及两张表、索引已创建。"""
    global _SCHEMA_READY
    if _SCHEMA_READY and not force:
        return
    with _SCHEMA_LOCK:
        if _SCHEMA_READY and not force:
            return
        if not _SCHEMA_SQL_PATH.exists():
            raise FileNotFoundError(f"缺少建表 SQL 文件: {_SCHEMA_SQL_PATH}")
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                if not force:
                    cur.execute("SELECT to_regclass('meeting.speech_sessions'), to_regclass('meeting.speech_entries');")
                    s_reg, e_reg = cur.fetchone()
                    if s_reg and e_reg:
                        _SCHEMA_READY = True
                        return
                ddl = _SCHEMA_SQL_PATH.read_text(encoding="utf-8")
                cur.execute(ddl)
            conn.commit()
            _SCHEMA_READY = True
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def normalize_tag_list(raw: Any) -> List[str]:
    """清洗并去重标签数组（支持列表或逗号/顿号分隔字符串），保留原始顺序。"""
    if raw is None:
        return []
    items: List[str]
    if isinstance(raw, str):
        parts = raw.replace("，", ",").replace("、", ",").replace(";", ",").replace("；", ",").split(",")
        items = [p.strip() for p in parts]
    elif isinstance(raw, (list, tuple, set)):
        items = [str(p or "").strip() for p in raw]
    else:
        items = [str(raw).strip()]
    seen = set()
    result: List[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            result.append(item)
    return result


def normalize_date_str(raw: Any) -> str:
    """校验并标准化 YYYY-MM-DD 日期字符串。"""
    s = str(raw or "").strip()
    if not s:
        raise ValueError("会议日期不能为空")
    try:
        return date.fromisoformat(s[:10]).isoformat()
    except ValueError as exc:
        raise ValueError(f"无效的会议日期格式（需 YYYY-MM-DD）: {s}") from exc


def _serialize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """将数据库日期/时间与数组字段序列化为标准 JSON 友好结构。"""
    out: Dict[str, Any] = {}
    for k, v in row.items():
        if isinstance(v, (datetime, date)):
            out[k] = v.isoformat()
        elif isinstance(v, list):
            out[k] = [str(x) for x in v]
        else:
            out[k] = v
    return out


def get_meta() -> Dict[str, Any]:
    """获取讲话记录筛选项元数据（会议列表、发言人、主题标签、单位标签与统计）。"""
    ensure_meeting_schema()
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT
                    s.id,
                    s.meeting_date,
                    s.meeting_title,
                    s.meeting_type,
                    s.target_unit,
                    s.notes,
                    (btrim(s.raw_markdown) <> '') AS has_doc,
                    char_length(s.raw_markdown) AS doc_length,
                    s.created_at,
                    s.updated_at,
                    COUNT(e.id) AS entry_count,
                    COUNT(e.id) FILTER (WHERE e.is_golden) AS golden_count
                FROM meeting.speech_sessions s
                LEFT JOIN meeting.speech_entries e ON e.session_id = s.id
                GROUP BY s.id
                ORDER BY s.meeting_date DESC, s.id DESC;
                """
            )
            sessions = [_serialize_row(dict(r)) for r in cur.fetchall()]

            cur.execute(
                """
                SELECT
                    COUNT(*) AS total_entries,
                    COUNT(*) FILTER (WHERE is_golden) AS total_golden
                FROM meeting.speech_entries;
                """
            )
            totals = cur.fetchone() or {"total_entries": 0, "total_golden": 0}

            cur.execute(
                """
                SELECT speaker, COUNT(*) AS cnt
                FROM meeting.speech_entries
                WHERE speaker <> ''
                GROUP BY speaker
                ORDER BY cnt DESC, speaker ASC;
                """
            )
            speakers = [{"name": r["speaker"], "count": int(r["cnt"])} for r in cur.fetchall()]

            cur.execute(
                """
                SELECT t AS name, COUNT(*) AS cnt
                FROM meeting.speech_entries, unnest(topics) AS t
                WHERE t <> ''
                GROUP BY t
                ORDER BY cnt DESC, t ASC;
                """
            )
            db_topics = [{"name": r["name"], "count": int(r["cnt"])} for r in cur.fetchall()]
            topic_count_map = {item["name"]: item["count"] for item in db_topics}
            topics: List[Dict[str, Any]] = []
            seen_topics = set()
            for name in DEFAULT_TOPICS:
                seen_topics.add(name)
                topics.append({"name": name, "count": topic_count_map.get(name, 0), "preset": True})
            for item in db_topics:
                if item["name"] not in seen_topics:
                    seen_topics.add(item["name"])
                    topics.append({"name": item["name"], "count": item["count"], "preset": False})

            cur.execute(
                """
                SELECT u AS name, COUNT(*) AS cnt
                FROM meeting.speech_entries, unnest(units) AS u
                WHERE u <> ''
                GROUP BY u
                ORDER BY cnt DESC, u ASC;
                """
            )
            units = [{"name": r["name"], "count": int(r["cnt"])} for r in cur.fetchall()]

        return {
            "total_sessions": len(sessions),
            "total_entries": int(totals["total_entries"] or 0),
            "total_golden": int(totals["total_golden"] or 0),
            "sessions": sessions,
            "speakers": speakers,
            "topics": topics,
            "units": units,
            "default_topics": list(DEFAULT_TOPICS),
        }
    finally:
        conn.close()


def query_entries(
    *,
    only_golden: bool = False,
    session_id: Optional[int] = None,
    session_ids: Optional[List[int]] = None,
    speaker: Optional[str] = None,
    topic: Optional[str] = None,
    unit: Optional[str] = None,
    keyword: Optional[str] = None,
    limit: int = 200,
    offset: int = 0,
) -> Dict[str, Any]:
    """多维组合查询讲话条目（支持金句速览 only_golden=True、多选会议 session_ids 与全文搜索）。"""
    ensure_meeting_schema()
    safe_limit = max(1, min(int(limit or 200), 500))
    safe_offset = max(0, int(offset or 0))

    conditions: List[str] = []
    params: List[Any] = []

    if only_golden:
        conditions.append("e.is_golden = TRUE")
    normalized_ids = [int(i) for i in (session_ids or []) if int(i) > 0]
    if normalized_ids:
        conditions.append("e.session_id = ANY(%s)")
        params.append(normalized_ids)
    elif session_id is not None:
        conditions.append("e.session_id = %s")
        params.append(int(session_id))
    if speaker and speaker.strip():
        conditions.append("e.speaker = %s")
        params.append(speaker.strip())
    if topic and topic.strip():
        conditions.append("%s = ANY(e.topics)")
        params.append(topic.strip())
    if unit and unit.strip():
        conditions.append("%s = ANY(e.units)")
        params.append(unit.strip())
    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        conditions.append(
            "(e.quote ILIKE %s OR e.golden_line ILIKE %s OR e.section_title ILIKE %s "
            "OR e.note ILIKE %s OR e.speaker ILIKE %s OR s.meeting_title ILIKE %s "
            "OR array_to_string(e.topics, ',') ILIKE %s OR array_to_string(e.units, ',') ILIKE %s)"
        )
        params.extend([kw] * 8)

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                f"""
                SELECT COUNT(*) AS total
                FROM meeting.speech_entries e
                JOIN meeting.speech_sessions s ON s.id = e.session_id
                {where_sql};
                """,
                params,
            )
            total = int((cur.fetchone() or {"total": 0})["total"])

            cur.execute(
                f"""
                SELECT
                    e.id,
                    e.session_id,
                    e.seq,
                    e.speaker,
                    e.section_title,
                    e.quote,
                    e.is_golden,
                    e.golden_line,
                    e.topics,
                    e.units,
                    e.note,
                    e.created_at,
                    e.updated_at,
                    s.meeting_date,
                    s.meeting_title,
                    s.meeting_type,
                    s.target_unit
                FROM meeting.speech_entries e
                JOIN meeting.speech_sessions s ON s.id = e.session_id
                {where_sql}
                ORDER BY s.meeting_date DESC, e.session_id DESC, e.seq ASC, e.id ASC
                LIMIT %s OFFSET %s;
                """,
                params + [safe_limit, safe_offset],
            )
            items = [_serialize_row(dict(r)) for r in cur.fetchall()]

        return {"total": total, "limit": safe_limit, "offset": safe_offset, "items": items}
    finally:
        conn.close()


def get_session_doc(session_id: int) -> Dict[str, Any]:
    """读取指定会议的完整会议纪要/整理稿文本（方案二：纯文本/Markdown 入库）。"""
    ensure_meeting_schema()
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT
                    id,
                    meeting_date,
                    meeting_title,
                    meeting_type,
                    target_unit,
                    notes,
                    raw_markdown,
                    char_length(raw_markdown) AS doc_length,
                    updated_at
                FROM meeting.speech_sessions
                WHERE id = %s;
                """,
                (int(session_id),),
            )
            row = cur.fetchone()
            if not row:
                raise KeyError(f"未找到会议记录: id={session_id}")
            return _serialize_row(dict(row))
    finally:
        conn.close()


def create_session(payload: Dict[str, Any]) -> Dict[str, Any]:
    """新建会议主记录（同日期+同名称若已存在则抛出 ValueError）。"""
    ensure_meeting_schema()
    m_date = normalize_date_str(payload.get("meeting_date"))
    m_title = str(payload.get("meeting_title") or "").strip()
    if not m_title:
        raise ValueError("会议名称不能为空")
    m_type = str(payload.get("meeting_type") or "").strip()
    target_unit = str(payload.get("target_unit") or "").strip()
    raw_md = str(payload.get("raw_markdown") or "")
    notes = str(payload.get("notes") or "").strip()

    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO meeting.speech_sessions
                    (meeting_date, meeting_title, meeting_type, target_unit, raw_markdown, notes)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING *;
                """,
                (m_date, m_title, m_type, target_unit, raw_md, notes),
            )
            row = _serialize_row(dict(cur.fetchone()))
        conn.commit()
        return row
    except psycopg2.IntegrityError as exc:
        conn.rollback()
        raise ValueError(f"已存在相同日期与名称的会议：{m_date} {m_title}") from exc
    finally:
        conn.close()


def update_session(session_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    """更新会议主记录元数据。"""
    ensure_meeting_schema()
    fields: List[str] = []
    values: List[Any] = []
    if "meeting_date" in payload and payload["meeting_date"] is not None:
        fields.append("meeting_date = %s")
        values.append(normalize_date_str(payload["meeting_date"]))
    if "meeting_title" in payload and payload["meeting_title"] is not None:
        title = str(payload["meeting_title"]).strip()
        if not title:
            raise ValueError("会议名称不能为空")
        fields.append("meeting_title = %s")
        values.append(title)
    for key in ("meeting_type", "target_unit", "raw_markdown", "notes"):
        if key in payload and payload[key] is not None:
            val = str(payload[key]) if key == "raw_markdown" else str(payload[key]).strip()
            fields.append(f"{key} = %s")
            values.append(val)
    if not fields:
        raise ValueError("未提供可更新字段")

    fields.append("updated_at = NOW()")
    values.append(int(session_id))

    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                f"UPDATE meeting.speech_sessions SET {', '.join(fields)} WHERE id = %s RETURNING *;",
                values,
            )
            row = cur.fetchone()
            if not row:
                raise KeyError(f"未找到会议记录: id={session_id}")
            result = _serialize_row(dict(row))
        conn.commit()
        return result
    except psycopg2.IntegrityError as exc:
        conn.rollback()
        raise ValueError("更新后与已有会议日期+名称冲突") from exc
    finally:
        conn.close()


def delete_session(session_id: int) -> None:
    """删除会议及其关联语录条目。"""
    ensure_meeting_schema()
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM meeting.speech_sessions WHERE id = %s;", (int(session_id),))
            if cur.rowcount == 0:
                raise KeyError(f"未找到会议记录: id={session_id}")
        conn.commit()
    finally:
        conn.close()


def _prepare_entry_fields(payload: Dict[str, Any]) -> Dict[str, Any]:
    """统一清洗单条语录输入字段。"""
    quote = str(payload.get("quote") or "").strip()
    if not quote:
        raise ValueError("原话内容不能为空")
    speaker = str(payload.get("speaker") or "王总").strip() or "王总"
    section_title = str(payload.get("section_title") or "").strip()
    is_golden = bool(payload.get("is_golden", False))
    golden_line = str(payload.get("golden_line") or "").strip()
    if not is_golden and golden_line:
        is_golden = True
    topics = normalize_tag_list(payload.get("topics"))
    units = normalize_tag_list(payload.get("units"))
    note = str(payload.get("note") or "").strip()
    return {
        "speaker": speaker,
        "section_title": section_title,
        "quote": quote,
        "is_golden": is_golden,
        "golden_line": golden_line,
        "topics": topics,
        "units": units,
        "note": note,
    }


def create_entry(payload: Dict[str, Any]) -> Dict[str, Any]:
    """新增单条语录；可传 session_id 或直接传 meeting_date + meeting_title 自动复用/创建会议。"""
    ensure_meeting_schema()
    data = _prepare_entry_fields(payload)
    raw_session_id = payload.get("session_id")
    raw_seq = payload.get("seq")

    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            if raw_session_id:
                cur.execute("SELECT id FROM meeting.speech_sessions WHERE id = %s;", (int(raw_session_id),))
                if not cur.fetchone():
                    raise KeyError(f"所选会议不存在: id={raw_session_id}")
                session_id = int(raw_session_id)
            else:
                m_date = normalize_date_str(payload.get("meeting_date"))
                m_title = str(payload.get("meeting_title") or "").strip()
                if not m_title:
                    raise ValueError("请选择已有会议，或同时填写会议日期与会议名称")
                cur.execute(
                    """
                    INSERT INTO meeting.speech_sessions (meeting_date, meeting_title, meeting_type, target_unit)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (meeting_date, meeting_title) DO UPDATE SET updated_at = NOW()
                    RETURNING id;
                    """,
                    (
                        m_date,
                        m_title,
                        str(payload.get("meeting_type") or "").strip(),
                        str(payload.get("target_unit") or "").strip(),
                    ),
                )
                session_id = int(cur.fetchone()["id"])

            if raw_seq is not None and int(raw_seq) > 0:
                seq = int(raw_seq)
            else:
                cur.execute(
                    "SELECT COALESCE(MAX(seq), 0) + 1 AS next_seq FROM meeting.speech_entries WHERE session_id = %s;",
                    (session_id,),
                )
                seq = int(cur.fetchone()["next_seq"])

            cur.execute(
                """
                INSERT INTO meeting.speech_entries
                    (session_id, seq, speaker, section_title, quote, is_golden, golden_line, topics, units, note)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id;
                """,
                (
                    session_id,
                    seq,
                    data["speaker"],
                    data["section_title"],
                    data["quote"],
                    data["is_golden"],
                    data["golden_line"],
                    data["topics"],
                    data["units"],
                    data["note"],
                ),
            )
            entry_id = int(cur.fetchone()["id"])

            cur.execute(
                """
                SELECT e.*, s.meeting_date, s.meeting_title, s.meeting_type, s.target_unit
                FROM meeting.speech_entries e
                JOIN meeting.speech_sessions s ON s.id = e.session_id
                WHERE e.id = %s;
                """,
                (entry_id,),
            )
            row = _serialize_row(dict(cur.fetchone()))
        conn.commit()
        return row
    except psycopg2.IntegrityError as exc:
        conn.rollback()
        raise ValueError("该会议内序号已存在，请留空自动分配或更换序号") from exc
    finally:
        conn.close()


def update_entry(entry_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    """更新单条语录记录（支持局部更新，如单独切换 is_golden）。"""
    ensure_meeting_schema()
    fields: List[str] = []
    values: List[Any] = []

    if "quote" in payload and payload["quote"] is not None:
        quote = str(payload["quote"]).strip()
        if not quote:
            raise ValueError("原话内容不能为空")
        fields.append("quote = %s")
        values.append(quote)
    if "speaker" in payload and payload["speaker"] is not None:
        fields.append("speaker = %s")
        values.append(str(payload["speaker"]).strip() or "王总")
    if "section_title" in payload and payload["section_title"] is not None:
        fields.append("section_title = %s")
        values.append(str(payload["section_title"]).strip())
    if "is_golden" in payload and payload["is_golden"] is not None:
        fields.append("is_golden = %s")
        values.append(bool(payload["is_golden"]))
    if "golden_line" in payload and payload["golden_line"] is not None:
        fields.append("golden_line = %s")
        values.append(str(payload["golden_line"]).strip())
    if "topics" in payload and payload["topics"] is not None:
        fields.append("topics = %s")
        values.append(normalize_tag_list(payload["topics"]))
    if "units" in payload and payload["units"] is not None:
        fields.append("units = %s")
        values.append(normalize_tag_list(payload["units"]))
    if "note" in payload and payload["note"] is not None:
        fields.append("note = %s")
        values.append(str(payload["note"]).strip())
    if "seq" in payload and payload["seq"] is not None:
        seq = int(payload["seq"])
        if seq <= 0:
            raise ValueError("序号必须为正整数")
        fields.append("seq = %s")
        values.append(seq)
    if not fields:
        raise ValueError("未提供可更新字段")

    fields.append("updated_at = NOW()")
    values.append(int(entry_id))

    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                f"UPDATE meeting.speech_entries SET {', '.join(fields)} WHERE id = %s RETURNING id;",
                values,
            )
            if not cur.fetchone():
                raise KeyError(f"未找到语录条目: id={entry_id}")
            cur.execute(
                """
                SELECT e.*, s.meeting_date, s.meeting_title, s.meeting_type, s.target_unit
                FROM meeting.speech_entries e
                JOIN meeting.speech_sessions s ON s.id = e.session_id
                WHERE e.id = %s;
                """,
                (int(entry_id),),
            )
            row = _serialize_row(dict(cur.fetchone()))
        conn.commit()
        return row
    except psycopg2.IntegrityError as exc:
        conn.rollback()
        raise ValueError("该会议内序号冲突，请更换序号") from exc
    finally:
        conn.close()


def delete_entry(entry_id: int) -> None:
    """删除单条语录记录。"""
    ensure_meeting_schema()
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM meeting.speech_entries WHERE id = %s;", (int(entry_id),))
            if cur.rowcount == 0:
                raise KeyError(f"未找到语录条目: id={entry_id}")
        conn.commit()
    finally:
        conn.close()


def parse_import_sessions(raw_payload: Any) -> List[Dict[str, Any]]:
    """规范化待导入的会议语录 JSON（支持单个会议对象或会议数组）。"""
    if isinstance(raw_payload, dict):
        session_list = [raw_payload]
    elif isinstance(raw_payload, list):
        session_list = raw_payload
    else:
        raise ValueError("导入 JSON 必须是单个会议对象或会议对象数组")

    if not session_list:
        raise ValueError("导入数据为空")

    normalized: List[Dict[str, Any]] = []
    for idx, item in enumerate(session_list, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"第 {idx} 个会议节点不是有效对象")
        m_date = normalize_date_str(item.get("meeting_date"))
        m_title = str(item.get("meeting_title") or "").strip()
        if not m_title:
            raise ValueError(f"第 {idx} 个会议缺少 meeting_title")
        raw_entries = item.get("entries")
        if not isinstance(raw_entries, list) or not raw_entries:
            raise ValueError(f"会议「{m_title}」缺少非空 entries 数组")

        entries: List[Dict[str, Any]] = []
        used_seqs = set()
        auto_seq = 1
        for e_idx, raw_entry in enumerate(raw_entries, start=1):
            if not isinstance(raw_entry, dict):
                raise ValueError(f"会议「{m_title}」第 {e_idx} 条语录不是有效对象")
            cleaned = _prepare_entry_fields(raw_entry)
            seq_val = raw_entry.get("seq")
            if seq_val is not None and int(seq_val) > 0 and int(seq_val) not in used_seqs:
                seq = int(seq_val)
            else:
                while auto_seq in used_seqs:
                    auto_seq += 1
                seq = auto_seq
            used_seqs.add(seq)
            auto_seq = max(auto_seq, seq + 1)
            entries.append({"seq": seq, **cleaned})

        normalized.append(
            {
                "meeting_date": m_date,
                "meeting_title": m_title,
                "meeting_type": str(item.get("meeting_type") or "").strip(),
                "target_unit": str(item.get("target_unit") or "").strip(),
                "raw_markdown": str(item.get("raw_markdown") or ""),
                "notes": str(item.get("notes") or "").strip(),
                "entries": entries,
            }
        )
    return normalized


def import_speeches(raw_payload: Any, replace_existing: bool = False) -> Dict[str, Any]:
    """批量导入会议与语录；默认按 (meeting_date, meeting_title, seq) 幂等更新，开启 replace_existing 则整场重建条目。"""
    ensure_meeting_schema()
    sessions = parse_import_sessions(raw_payload)
    conn = get_db_connection()
    sessions_upserted = 0
    entries_upserted = 0

    try:
        with conn.cursor() as cur:
            for s in sessions:
                cur.execute(
                    """
                    INSERT INTO meeting.speech_sessions
                        (meeting_date, meeting_title, meeting_type, target_unit, raw_markdown, notes)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (meeting_date, meeting_title) DO UPDATE SET
                        meeting_type = CASE WHEN EXCLUDED.meeting_type <> '' THEN EXCLUDED.meeting_type ELSE meeting.speech_sessions.meeting_type END,
                        target_unit = CASE WHEN EXCLUDED.target_unit <> '' THEN EXCLUDED.target_unit ELSE meeting.speech_sessions.target_unit END,
                        raw_markdown = CASE WHEN EXCLUDED.raw_markdown <> '' THEN EXCLUDED.raw_markdown ELSE meeting.speech_sessions.raw_markdown END,
                        notes = CASE WHEN EXCLUDED.notes <> '' THEN EXCLUDED.notes ELSE meeting.speech_sessions.notes END,
                        updated_at = NOW()
                    RETURNING id;
                    """,
                    (
                        s["meeting_date"],
                        s["meeting_title"],
                        s["meeting_type"],
                        s["target_unit"],
                        s["raw_markdown"],
                        s["notes"],
                    ),
                )
                session_id = int(cur.fetchone()[0])
                sessions_upserted += 1

                if replace_existing:
                    cur.execute("DELETE FROM meeting.speech_entries WHERE session_id = %s;", (session_id,))

                for e in s["entries"]:
                    cur.execute(
                        """
                        INSERT INTO meeting.speech_entries
                            (session_id, seq, speaker, section_title, quote, is_golden, golden_line, topics, units, note)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (session_id, seq) DO UPDATE SET
                            speaker = EXCLUDED.speaker,
                            section_title = EXCLUDED.section_title,
                            quote = EXCLUDED.quote,
                            is_golden = EXCLUDED.is_golden,
                            golden_line = EXCLUDED.golden_line,
                            topics = EXCLUDED.topics,
                            units = EXCLUDED.units,
                            note = EXCLUDED.note,
                            updated_at = NOW();
                        """,
                        (
                            session_id,
                            e["seq"],
                            e["speaker"],
                            e["section_title"],
                            e["quote"],
                            e["is_golden"],
                            e["golden_line"],
                            e["topics"],
                            e["units"],
                            e["note"],
                        ),
                    )
                    entries_upserted += 1
        conn.commit()
        return {
            "sessions_count": sessions_upserted,
            "entries_count": entries_upserted,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
