# -*- coding: utf-8 -*-
"""
智慧供热旁路精算与质检平台 —— 数据库事实表结构自愈初始化服务。
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from typing import Tuple

from backend.db.database_daily_report_25_26 import engine

logger = logging.getLogger(__name__)

_INIT_LOCK = threading.RLock()
_TABLES_VERIFIED = False

FACT_SQL_FILE = Path(__file__).resolve().parents[3] / "sql" / "smart_heating_platform_fact_init.sql"

# (表名, 主键列名, 是否自增序列主键, ((唯一约束名, (唯一列...)), ...))
_TABLE_SPECS: Tuple[Tuple[str, str, bool, Tuple[Tuple[str, Tuple[str, ...]], ...]], ...] = (
    ("dict_service_center", "center_id", False, (("dict_service_center_name_key", ("name",)),)),
    ("dict_main_network", "main_network_id", False, (("dict_main_network_name_key", ("name",)),)),
    ("dict_branch_network", "branch_network_id", False, ()),
    ("dict_heating_station", "station_id", False, (("dict_heating_station_rd_code_key", ("rd_code",)),)),
    (
        "dict_secondary_zone",
        "secondary_zone_id",
        False,
        (("uq_dict_secondary_zone_station_name", ("station_id", "zone_name")),),
    ),
    ("dict_temp_device", "temp_device_id", False, ()),
    ("dict_merchant", "merchant_id", False, (("dict_merchant_table_name_key", ("table_name",)),)),
    (
        "dict_upstream_point",
        "point_id",
        True,
        (
            ("dict_upstream_point_measurement_point_id_key", ("measurement_point_id",)),
            ("dict_upstream_point_name_key", ("name",)),
            ("uq_dict_upstream_point_zone_source", ("data_zone", "source_name")),
        ),
    ),
    ("fact_collector_run", "run_id", True, ()),
    ("fact_upstream_15min", "id", True, (("uq_fact_upstream_15min", ("sample_bucket", "data_zone", "source_name")),)),
    ("fact_upstream_hourly", "id", True, (("uq_fact_upstream_hourly", ("biz_hour", "data_zone", "source_name")),)),
    ("fact_station_15min", "id", True, (("uq_fact_station_15min", ("sample_bucket", "station_id")),)),
    ("fact_station_hourly", "id", True, (("uq_fact_station_hourly", ("biz_hour", "station_id")),)),
    ("fact_zone_15min", "id", True, (("uq_fact_zone_15min", ("sample_bucket", "secondary_zone_id")),)),
    ("fact_zone_hourly", "id", True, (("uq_fact_zone_hourly", ("biz_hour", "secondary_zone_id")),)),
    ("fact_temp_hourly", "id", True, (("uq_fact_temp_hourly", ("biz_hour", "temp_device_id")),)),
    ("fact_merchant_daily", "id", True, (("uq_fact_merchant_daily", ("biz_date", "merchant_id")),)),
    (
        "fact_fault_ticket",
        "ticket_id",
        True,
        (("uq_fact_fault_ticket", ("biz_hour", "entity_type", "entity_id", "fault_code")),),
    ),
    ("fact_merchant_15min", "id", True, (("uq_fact_merchant_15min", ("sample_bucket", "source_name")),)),
    ("fact_merchant_hourly", "id", True, (("uq_fact_merchant_hourly", ("biz_hour", "source_name")),)),
)


def _repair_serial_sequence(cur, table_name: str, pk_col: str) -> bool:
    """确保自增主键列已绑定序列并同步至当前最大值之后。"""
    full_table = f"smart_heating_platform.{table_name}"
    cur.execute(
        """
        SELECT c.column_default,
               pg_get_serial_sequence(%s, %s)
        FROM information_schema.columns c
        WHERE c.table_schema = 'smart_heating_platform'
          AND c.table_name = %s
          AND c.column_name = %s
        """,
        (full_table, pk_col, table_name, pk_col),
    )
    row = cur.fetchone()
    if not row:
        return False

    col_default, bound_seq = row
    repaired = False
    target_seq = bound_seq or f"smart_heating_platform.{table_name}_{pk_col}_seq"

    if col_default is None or bound_seq is None:
        cur.execute(f"CREATE SEQUENCE IF NOT EXISTS {target_seq}")
        cur.execute(
            f"ALTER TABLE {full_table} ALTER COLUMN {pk_col} "
            f"SET DEFAULT nextval('{target_seq}'::regclass)"
        )
        cur.execute(f"ALTER SEQUENCE {target_seq} OWNED BY {full_table}.{pk_col}")
        cur.execute(
            f"SELECT setval('{target_seq}', COALESCE((SELECT MAX({pk_col}) FROM {full_table}), 0) + 1, false)"
        )
        return True

    # 序列已绑定时，校核其当前指针是否落后于表中既有最大主键
    cur.execute(f"SELECT COALESCE(MAX({pk_col}), 0) FROM {full_table}")
    max_val = int(cur.fetchone()[0] or 0)
    cur.execute(f"SELECT last_value, is_called FROM {target_seq}")
    seq_state = cur.fetchone()
    if seq_state:
        last_val, is_called = int(seq_state[0]), bool(seq_state[1])
        next_val = last_val + 1 if is_called else last_val
        if next_val <= max_val:
            cur.execute(f"SELECT setval('{target_seq}', %s, false)", (max_val + 1,))
            repaired = True
    return repaired


def _repair_primary_key(cur, table_name: str, pk_col: str) -> bool:
    """确保数据表存在主键约束。"""
    cur.execute(
        """
        SELECT 1
        FROM pg_constraint pc
        JOIN pg_class cls ON pc.conrelid = cls.oid
        JOIN pg_namespace ns ON cls.relnamespace = ns.oid
        WHERE ns.nspname = 'smart_heating_platform'
          AND cls.relname = %s
          AND pc.contype = 'p'
        """,
        (table_name,),
    )
    if cur.fetchone():
        return False
    cur.execute(
        f"ALTER TABLE smart_heating_platform.{table_name} "
        f"ADD CONSTRAINT {table_name}_pkey PRIMARY KEY ({pk_col})"
    )
    return True


def _repair_unique_constraints(
    cur,
    table_name: str,
    unique_specs: Tuple[Tuple[str, Tuple[str, ...]], ...],
) -> int:
    """确保 ON CONFLICT 与字典表所需的唯一约束存在。"""
    added = 0
    for uq_name, uq_cols in unique_specs:
        cur.execute(
            """
            SELECT 1
            FROM pg_index i
            JOIN pg_class t ON t.oid = i.indrelid
            JOIN pg_namespace n ON n.oid = t.relnamespace
            WHERE n.nspname = 'smart_heating_platform'
              AND t.relname = %s
              AND i.indisunique
              AND i.indpred IS NULL
              AND i.indexprs IS NULL
              AND (
                  SELECT array_agg(a.attname::text ORDER BY k.ord)
                  FROM unnest(i.indkey) WITH ORDINALITY AS k(attnum, ord)
                  JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
              ) = %s::text[]
            """,
            (table_name, list(uq_cols)),
        )
        if cur.fetchone():
            continue
        cols_sql = ", ".join(uq_cols)
        cur.execute(
            f"ALTER TABLE smart_heating_platform.{table_name} "
            f"ADD CONSTRAINT {uq_name} UNIQUE ({cols_sql})"
        )
        added += 1
    return added


def _repair_smart_heating_schema(cur) -> Tuple[int, int, int]:
    """巡检并自愈 smart_heating_platform 已存在表缺失的自增序列、主键与唯一约束。"""
    seq_fixed = 0
    pk_fixed = 0
    uq_fixed = 0

    for table_name, pk_col, is_serial_pk, unique_specs in _TABLE_SPECS:
        cur.execute("SELECT to_regclass(%s) IS NOT NULL", (f"smart_heating_platform.{table_name}",))
        exists_row = cur.fetchone()
        if not exists_row or not exists_row[0]:
            continue

        if is_serial_pk and _repair_serial_sequence(cur, table_name, pk_col):
            seq_fixed += 1
        if _repair_primary_key(cur, table_name, pk_col):
            pk_fixed += 1
        uq_fixed += _repair_unique_constraints(cur, table_name, unique_specs)

    return seq_fixed, pk_fixed, uq_fixed


def ensure_smart_heating_fact_tables(force: bool = False) -> None:
    """幂等确保 `smart_heating_platform` 全部事实与运行审计表已创建，并自愈缺失的序列与约束。"""
    global _TABLES_VERIFIED
    if _TABLES_VERIFIED and not force:
        return
    with _INIT_LOCK:
        if _TABLES_VERIFIED and not force:
            return
        if not FACT_SQL_FILE.exists():
            raise FileNotFoundError(f"未找到事实表 DDL 文件: {FACT_SQL_FILE}")
        ddl_sql = FACT_SQL_FILE.read_text(encoding="utf-8")
        raw_conn = engine.raw_connection()
        try:
            with raw_conn.cursor() as cur:
                cur.execute(ddl_sql)
                seq_fixed, pk_fixed, uq_fixed = _repair_smart_heating_schema(cur)
            raw_conn.commit()
            _TABLES_VERIFIED = True
            if seq_fixed or pk_fixed or uq_fixed:
                logger.warning(
                    "smart_heating_platform 表结构自愈完成：补齐序列 %d 个、主键 %d 个、唯一约束 %d 个。",
                    seq_fixed,
                    pk_fixed,
                    uq_fixed,
                )
            else:
                logger.info("smart_heating_platform 事实表校验/初始化完成。")
        except Exception:
            raw_conn.rollback()
            raise
        finally:
            raw_conn.close()
