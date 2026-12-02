"""辽宁电力现货 ElecIQ 盘中准实时 (real) 与发改委权威复盘 (history) 协同入库回归测试。"""
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
import unittest
from unittest.mock import patch

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.db.database_daily_report_25_26 import engine
from backend.projects.daily_report_25_26.api import spot_electricity as api
from backend.services import spot_electricity_sync_service as sync_mod


class _TxnEngineProxy:
    """将 service 内的 engine.begin()/connect() 重定向到外层测试事务中的 savepoint。"""

    def __init__(self, connection):
        self._conn = connection

    @contextmanager
    def begin(self):
        with self._conn.begin_nested():
            yield self._conn

    @contextmanager
    def connect(self):
        yield self._conn


def _build_eleciq_payload(target_date: str, da_base: float, rt_limit: int, rt_override: dict[int, float] | None = None):
    points = []
    for idx in range(1, 97):
        total_min = idx * 15
        time_label = f"{total_min // 60:02d}:{total_min % 60:02d}"
        rt_val = None
        if idx <= rt_limit:
            rt_val = (rt_override or {}).get(idx, round(100.0 + idx, 4))
        points.append({
            "date": target_date,
            "time": time_label,
            "dayAhead": round(da_base + idx * 0.1, 4),
            "realTime": rt_val,
        })
    return {"data": {"spot": {"points": points}}}


def _build_fgw_payload(da_val: str, rt_val: str):
    x_data = []
    for idx in range(1, 97):
        total_min = idx * 15
        x_data.append(f"{total_min // 60:02d}:{total_min % 60:02d}")
    return {
        "CODE": "200",
        "data": {
            "xData": x_data,
            "before": [da_val] * 96,
            "realTime": [rt_val] * 96,
        },
    }


class SpotLiveSyncTests(unittest.TestCase):
    def setUp(self):
        self.connection = engine.connect()
        self.transaction = self.connection.begin()
        self.addCleanup(self.connection.close)
        self.addCleanup(self.transaction.rollback)
        self.test_date_str = "2098-06-01"
        self.test_date = date(2098, 6, 1)
        self.assertEqual(
            self.connection.execute(
                text("SELECT COUNT(*) FROM public.spot_electricity_15min_data WHERE trade_date = :d"),
                {"d": self.test_date},
            ).scalar(),
            0,
            "测试日期已有业务数据，停止测试",
        )
        self.engine_proxy = _TxnEngineProxy(self.connection)
        self.session_factory = lambda: Session(bind=self.connection, join_transaction_mode="create_savepoint")
        self.svc = sync_mod.SpotElectricitySyncService()

    def test_live_full_overwrite_then_fgw_upgrade_and_history_protection(self):
        with (
            patch.object(sync_mod, "engine", self.engine_proxy),
            patch.object(self.svc, "_persist_config", lambda *args, **kwargs: None),
            patch.object(api, "SessionLocal", self.session_factory),
        ):
            # 1) 00:15 首次 ElecIQ 拉取：全天日前 + 第1点实时
            payload_1 = _build_eleciq_payload(self.test_date_str, da_base=200.0, rt_limit=1, rt_override={1: 111.1111})
            with patch.object(self.svc, "fetch_from_eleciq_api", return_value=payload_1):
                res1 = self.svc.sync_live_data(target_date=self.test_date_str)
            self.assertTrue(res1["ok"])
            self.assertEqual(res1["points_count"], 96)
            self.assertEqual(res1["real_time_points"], 1)

            # 2) 00:30 二次 ElecIQ 拉取：修正日前基线和第1点实时，并新增第2点实时 -> 必须全量覆盖
            payload_2 = _build_eleciq_payload(self.test_date_str, da_base=250.0, rt_limit=2, rt_override={1: 122.2222})
            with patch.object(self.svc, "fetch_from_eleciq_api", return_value=payload_2):
                res2 = self.svc.sync_live_data(target_date=self.test_date_str)
            self.assertTrue(res2["ok"])
            self.assertEqual(res2["real_time_points"], 2)

            p1 = self.connection.execute(
                text(
                    "SELECT day_ahead_price, real_time_price, source_type "
                    "FROM public.spot_electricity_15min_data WHERE trade_date=:d AND point_index=1"
                ),
                {"d": self.test_date},
            ).fetchone()
            self.assertEqual(p1.day_ahead_price, Decimal("250.1000"))
            self.assertEqual(p1.real_time_price, Decimal("122.2222"))
            self.assertEqual(p1.source_type, "real")

            # 模拟已有电厂售电量填报，检验后续升级不破坏售电量
            self.connection.execute(
                text(
                    "UPDATE public.spot_electricity_15min_data SET beihai_unit1_sales=88.5000 "
                    "WHERE trade_date=:d AND point_index=1"
                ),
                {"d": self.test_date},
            )

            # 3) 校验 API 返回 source_type='real'
            summary_real = api.get_spot_electricity_summary(self.test_date_str, self.test_date_str, session=None)["data"]
            self.assertEqual(summary_real["source_type"], "real")
            points_real = api.get_spot_electricity_points(date=self.test_date_str, session=None)
            self.assertEqual(points_real["source_type"], "real")
            self.assertEqual(points_real["items"][0]["source_type"], "real")

            # 4) 发改委判重不得将 real 视为已同步，check_date_exists 也不得阻断升级
            self.assertFalse(self.svc._is_date_already_synced(self.test_date_str))
            exists_info = self.svc.check_date_exists(self.test_date_str)
            self.assertFalse(exists_info["exists"])
            self.assertEqual(exists_info["real_price_points"], 96)

            # 5) 次日发改委同步：覆盖为权威数据并将 source_type 升格为 history，同时保留售电量
            with patch.object(self.svc, "fetch_from_fgw_api", return_value=_build_fgw_payload("300.00", "310.00")):
                fgw_res = self.svc.sync_data(target_date=self.test_date_str, is_manual=False)
            self.assertTrue(fgw_res["ok"])
            self.assertTrue(self.svc._is_date_already_synced(self.test_date_str))

            p1_after_fgw = self.connection.execute(
                text(
                    "SELECT day_ahead_price, real_time_price, source_type, beihai_unit1_sales "
                    "FROM public.spot_electricity_15min_data WHERE trade_date=:d AND point_index=1"
                ),
                {"d": self.test_date},
            ).fetchone()
            self.assertEqual(p1_after_fgw.day_ahead_price, Decimal("300.0000"))
            self.assertEqual(p1_after_fgw.real_time_price, Decimal("310.0000"))
            self.assertEqual(p1_after_fgw.source_type, "history")
            self.assertEqual(p1_after_fgw.beihai_unit1_sales, Decimal("88.5000"))

            # 6) 再次运行 ElecIQ：已被标记为 history 的记录严禁被反向覆盖或降级
            payload_3 = _build_eleciq_payload(self.test_date_str, da_base=999.0, rt_limit=1)
            with patch.object(self.svc, "fetch_from_eleciq_api", return_value=payload_3):
                self.svc.sync_live_data(target_date=self.test_date_str)

            p96_after_eleciq = self.connection.execute(
                text(
                    "SELECT day_ahead_price, real_time_price, source_type "
                    "FROM public.spot_electricity_15min_data WHERE trade_date=:d AND point_index=96"
                ),
                {"d": self.test_date},
            ).fetchone()
            self.assertEqual(p96_after_eleciq.day_ahead_price, Decimal("300.0000"))
            self.assertEqual(p96_after_eleciq.real_time_price, Decimal("310.0000"))
            self.assertEqual(p96_after_eleciq.source_type, "history")

            summary_hist = api.get_spot_electricity_summary(self.test_date_str, self.test_date_str, session=None)["data"]
            self.assertEqual(summary_hist["source_type"], "history")

    def test_compute_live_bucket_15min_alignment(self):
        self.assertEqual(sync_mod._compute_live_bucket(datetime(2026, 12, 2, 0, 16, 0)), "2026-12-02 00:15")
        self.assertEqual(sync_mod._compute_live_bucket(datetime(2026, 12, 2, 0, 30, 59)), "2026-12-02 00:15")
        self.assertEqual(sync_mod._compute_live_bucket(datetime(2026, 12, 2, 0, 31, 0)), "2026-12-02 00:30")
        self.assertEqual(sync_mod._compute_live_bucket(datetime(2026, 12, 2, 0, 10, 0), interval_minutes=10), "2026-12-02 00:00")
        self.assertEqual(sync_mod._compute_live_bucket(datetime(2026, 12, 2, 0, 11, 0), interval_minutes=10), "2026-12-02 00:10")

    def test_validate_api_url_and_update_config(self):
        with self.assertRaises(ValueError):
            sync_mod._validate_api_url("ftp://invalid.example.com", "测试地址")

        svc = sync_mod.SpotElectricitySyncService()
        snapshot = svc.get_config()
        with patch.object(svc, "_persist_config", lambda *args, **kwargs: None):
            updated = svc.update_config({
                "fgw_api_url": "https://example.com/fgw",
                "eleciq_api_url": "https://example.com/eleciq",
                "live_interval_minutes": 10,
            })
            self.assertEqual(updated["fgw_api_url"], "https://example.com/fgw")
            self.assertEqual(updated["eleciq_api_url"], "https://example.com/eleciq")
            self.assertEqual(updated["live_interval_minutes"], 10)
            svc.update_config({
                "fgw_api_url": snapshot.get("fgw_api_url") or sync_mod.GET_LINE_API_URL,
                "eleciq_api_url": snapshot.get("eleciq_api_url") or sync_mod.ELECIQ_HOME_MARKET_URL,
                "live_interval_minutes": snapshot.get("live_interval_minutes") or sync_mod.LIVE_POLL_INTERVAL_MINUTES,
            })

    def test_multi_date_backfill_skips_history_and_preserves_existing_real_values(self):
        hist_date = date(2098, 6, 2)
        yest_date = date(2098, 6, 3)
        today_date = date(2098, 6, 4)

        with (
            patch.object(sync_mod, "engine", self.engine_proxy),
            patch.object(self.svc, "_persist_config", lambda *args, **kwargs: None),
        ):
            # 1) 6/2 已是发改委 history，6/3 仍是 real（含第 95 点已抓到的值 444.0000）
            with patch.object(self.svc, "fetch_from_fgw_api", return_value=_build_fgw_payload("200.00", "210.00")):
                self.svc.sync_data(target_date="2098-06-02", is_manual=False)

            yest_initial = _build_eleciq_payload("2098-06-03", da_base=100.0, rt_limit=95, rt_override={95: 444.0})
            with patch.object(self.svc, "fetch_from_eleciq_api", return_value=yest_initial):
                self.svc.sync_live_data(target_date="2098-06-03")

            # 2) 日历翻篇到 6/4 凌晨：接口同时返回 6/2、6/3（补齐第 96 点，第 95 点上游缺空为 None）以及 6/4 新日
            p_hist = _build_eleciq_payload("2098-06-02", da_base=999.0, rt_limit=10)["data"]["spot"]["points"]
            p_yest = _build_eleciq_payload("2098-06-03", da_base=110.0, rt_limit=96, rt_override={96: 555.0})["data"]["spot"]["points"]
            p_yest[94]["realTime"] = None  # 模拟第 95 点上游回传 null
            p_today = _build_eleciq_payload("2098-06-04", da_base=300.0, rt_limit=2)["data"]["spot"]["points"]
            combined_payload = {"data": {"spot": {"points": p_hist + p_yest + p_today}}}

            with patch.object(self.svc, "fetch_from_eleciq_api", return_value=combined_payload):
                res = self.svc.sync_live_data(target_date=None)

            self.assertTrue(res["ok"])
            self.assertEqual(res["synced_dates"], ["2098-06-03", "2098-06-04"])

            # 6/2 history 保持 200/210 不被改动
            row_hist = self.connection.execute(
                text("SELECT day_ahead_price, real_time_price, source_type FROM public.spot_electricity_15min_data WHERE trade_date=:d AND point_index=1"),
                {"d": hist_date},
            ).fetchone()
            self.assertEqual(row_hist.day_ahead_price, Decimal("200.0000"))
            self.assertEqual(row_hist.real_time_price, Decimal("210.0000"))
            self.assertEqual(row_hist.source_type, "history")

            # 6/3 real：第 95 点保留已有 444.0000，第 96 点补齐 555.0000，日前更新为 119.6000
            row_yest_95 = self.connection.execute(
                text("SELECT day_ahead_price, real_time_price, source_type FROM public.spot_electricity_15min_data WHERE trade_date=:d AND point_index=95"),
                {"d": yest_date},
            ).fetchone()
            row_yest_96 = self.connection.execute(
                text("SELECT real_time_price, source_type FROM public.spot_electricity_15min_data WHERE trade_date=:d AND point_index=96"),
                {"d": yest_date},
            ).fetchone()
            self.assertEqual(row_yest_95.day_ahead_price, Decimal("119.5000"))
            self.assertEqual(row_yest_95.real_time_price, Decimal("444.0000"))
            self.assertEqual(row_yest_96.real_time_price, Decimal("555.0000"))
            self.assertEqual(row_yest_96.source_type, "real")

            # 6/4 新日入库为 real
            row_today_2 = self.connection.execute(
                text("SELECT real_time_price, source_type FROM public.spot_electricity_15min_data WHERE trade_date=:d AND point_index=2"),
                {"d": today_date},
            ).fetchone()
            self.assertEqual(row_today_2.real_time_price, Decimal("102.0000"))
            self.assertEqual(row_today_2.source_type, "real")
