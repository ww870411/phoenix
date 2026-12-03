# -*- coding: utf-8 -*-
"""智慧供热旁路精算与质检平台 —— 数据库事实表结构自愈服务单元测试。"""

from __future__ import annotations

from pathlib import Path

from backend.projects.smart_heating_platform.services import db_schema


class _FakeCursor:
    """模拟 psycopg2 游标，用于验证 DDL 自愈 SQL 路径。"""

    def __init__(self, responses):
        self._responses = list(responses)
        self.executed: list[tuple[str, object]] = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, sql, params=None):
        self.executed.append((sql, params))

    def fetchone(self):
        if not self._responses:
            return None
        return self._responses.pop(0)


class _FakeRawConnection:
    """模拟 SQLAlchemy raw_connection。"""

    def __init__(self, cursor: _FakeCursor):
        self._cursor = cursor
        self.committed = False
        self.rolled_back = False
        self.closed = False

    def cursor(self):
        return self._cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


def test_repair_serial_sequence_creates_and_binds_when_default_missing():
    cur = _FakeCursor(responses=[(None, None)])
    repaired = db_schema._repair_serial_sequence(cur, "fact_collector_run", "run_id")
    assert repaired is True
    sqls = [sql for sql, _ in cur.executed]
    assert any("CREATE SEQUENCE IF NOT EXISTS smart_heating_platform.fact_collector_run_run_id_seq" in s for s in sqls)
    assert any("SET DEFAULT nextval('smart_heating_platform.fact_collector_run_run_id_seq'::regclass)" in s for s in sqls)
    assert any("OWNED BY smart_heating_platform.fact_collector_run.run_id" in s for s in sqls)
    assert any("setval('smart_heating_platform.fact_collector_run_run_id_seq'" in s for s in sqls)


def test_repair_serial_sequence_advances_lagging_sequence_only_when_behind():
    # 序列落后：last_value=10, is_called=True -> next=11 <= max=25，需要推进
    cur_behind = _FakeCursor(
        responses=[
            ("nextval('smart_heating_platform.fact_collector_run_run_id_seq'::regclass)", "smart_heating_platform.fact_collector_run_run_id_seq"),
            (25,),
            (10, True),
        ]
    )
    assert db_schema._repair_serial_sequence(cur_behind, "fact_collector_run", "run_id") is True
    assert cur_behind.executed[-1][1] == (26,)

    # 序列正常：last_value=26, is_called=False -> next=26 > max=25，无需修改
    cur_ok = _FakeCursor(
        responses=[
            ("nextval('smart_heating_platform.fact_collector_run_run_id_seq'::regclass)", "smart_heating_platform.fact_collector_run_run_id_seq"),
            (25,),
            (26, False),
        ]
    )
    assert db_schema._repair_serial_sequence(cur_ok, "fact_collector_run", "run_id") is False


def test_repair_primary_key_and_unique_constraints():
    cur_missing = _FakeCursor(responses=[None, None])
    assert db_schema._repair_primary_key(cur_missing, "fact_collector_run", "run_id") is True
    assert "ADD CONSTRAINT fact_collector_run_pkey PRIMARY KEY (run_id)" in cur_missing.executed[-1][0]

    added = db_schema._repair_unique_constraints(
        cur_missing,
        "fact_station_hourly",
        (("uq_fact_station_hourly", ("biz_hour", "station_id")),),
    )
    assert added == 1
    assert "ADD CONSTRAINT uq_fact_station_hourly UNIQUE (biz_hour, station_id)" in cur_missing.executed[-1][0]

    # 已存在约束时不重复执行 ALTER TABLE
    cur_present = _FakeCursor(responses=[(1,), (1,)])
    assert db_schema._repair_primary_key(cur_present, "fact_collector_run", "run_id") is False
    assert (
        db_schema._repair_unique_constraints(
            cur_present,
            "fact_station_hourly",
            (("uq_fact_station_hourly", ("biz_hour", "station_id")),),
        )
        == 0
    )


def test_ensure_smart_heating_fact_tables_runs_ddl_and_repair(tmp_path: Path, monkeypatch):
    sql_file = tmp_path / "fact_init.sql"
    sql_file.write_text("-- dummy ddl\nSELECT 1;\n", encoding="utf-8")
    cur = _FakeCursor(responses=[])
    raw_conn = _FakeRawConnection(cur)

    class _FakeEngine:
        def raw_connection(self):
            return raw_conn

    repair_calls = []

    def _fake_repair(c):
        repair_calls.append(c)
        return (1, 1, 2)

    monkeypatch.setattr(db_schema, "FACT_SQL_FILE", sql_file)
    monkeypatch.setattr(db_schema, "engine", _FakeEngine())
    monkeypatch.setattr(db_schema, "_repair_smart_heating_schema", _fake_repair)
    monkeypatch.setattr(db_schema, "_TABLES_VERIFIED", False)

    db_schema.ensure_smart_heating_fact_tables(force=True)

    assert len(repair_calls) == 1
    assert cur.executed[0][0] == "-- dummy ddl\nSELECT 1;\n"
    assert raw_conn.committed is True
    assert raw_conn.rolled_back is False
    assert raw_conn.closed is True
    assert db_schema._TABLES_VERIFIED is True
