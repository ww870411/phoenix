# -*- coding: utf-8 -*-
"""供暖期指标竞赛取数与持久化服务回归测试。"""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from backend.projects.monthly_data_show.services import competition_service


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class _FakeSession:
    """只读模拟数据库会话，验证取数口径而不改动生产库。"""

    def __init__(self, responses):
        self._responses = responses
        self._seen_start_years = {}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def _is_yoy_call(self, key: str, params) -> bool:
        start_d = params.get("start_d") if isinstance(params, dict) else None
        if start_d is None:
            return False
        first_year = self._seen_start_years.get(key)
        if first_year is None:
            self._seen_start_years[key] = start_d.year
            return False
        return start_d.year < first_year

    def execute(self, sql, params=None):
        sql_text = str(sql)
        if "FROM monthly_data_show" in sql_text:
            if "date = :yoy_start" in sql_text:
                return _FakeResult(self._responses.get("yoy_monthly", []))
            return _FakeResult(self._responses.get("monthly", []))
        if "sum_month_total_net_complaints" in sql_text:
            key = "yoy_complaints" if self._is_yoy_call("complaints", params) else "complaints"
            return _FakeResult(self._responses.get(key, []))
        if "FROM constant_data" in sql_text:
            return _FakeResult(self._responses.get("area", []))
        if "AVG(real_time_price)" in sql_text:
            key = "yoy_spot_rt" if self._is_yoy_call("spot_rt", params) else "spot_rt"
            return _FakeResult(self._responses.get(key, []))
        if "beihai_unit1_sales" in sql_text:
            key = "yoy_spot_beihai" if self._is_yoy_call("spot_beihai", params) else "spot_beihai"
            return _FakeResult(self._responses.get(key, []))
        if "xianghai_unit1_sales" in sql_text:
            key = "yoy_spot_xianghai" if self._is_yoy_call("spot_xianghai", params) else "spot_xianghai"
            return _FakeResult(self._responses.get(key, []))
        if "FROM competition_monthly_records" in sql_text:
            return _FakeResult(self._responses.get("yoy_archive", []))
        raise AssertionError(f"未预期的 SQL 查询: {sql_text}")


def test_in_progress_month_keeps_monthly_actual_empty_and_fetches_spot_price():
    """进行中月份月报实际值留空（不回退日报），现货电价按实时均价×1.05与加权电价取值。"""
    fake_responses = {
        "monthly": [
            ("北海", "耗标煤总量", "吨", "plan", 25130.24),
            ("北海", "电厂耗水量", "吨", "plan", 101743.2),
            ("香海", "耗标煤总量", "吨", "plan", 23173.0),
            ("供热公司", "耗标煤总量", "吨", "plan", 53207.79),
            ("庄河", "外购热量", "吉焦", "plan", 117734.73),
        ],
        "complaints": [
            ("GongRe", "供热公司", 120.0, date(2026, 11, 12)),
        ],
        "area": [
            ("GongRe", 5000.0, "2026-2027", None),
        ],
        "spot_rt": [
            (200.0, date(2026, 11, 12)),
        ],
        "spot_beihai": [
            (26063.0, 100.0, date(2026, 11, 7)),
        ],
        "spot_xianghai": [
            (24522.0, 100.0, date(2026, 11, 7)),
        ],
    }

    fake_engine_res = SimpleNamespace(
        rows=[
            {"company": "北海", "item": "全厂热效率", "type": "plan", "value": 0.8205},
            {"company": "香海", "item": "全厂热效率", "type": "plan", "value": 0.8079},
            {"company": "供热公司", "item": "供暖热耗率", "type": "plan", "value": 0.02572},
        ]
    )

    with (
        patch.object(competition_service, "SessionLocal", return_value=_FakeSession(fake_responses)),
        patch("backend.projects.monthly_data_show.api.workspace.query_month_data_show", return_value=fake_engine_res),
    ):
        res = competition_service.get_auto_fetch_competition_data("2026-11")

    assert res["ok"] is True
    assert res["is_historical"] is False
    assert res["spot_latest_date"] == "2026-11-12"
    assert res["spot_bill_latest_date"] == "2026-11-07"

    beihai = res["units"]["BeiHai"]
    assert beihai["coal_consumption"]["targetValue"] == 25130.24
    assert beihai["coal_consumption"]["actualValue"] is None
    assert beihai["heat_efficiency"]["targetValue"] == 82.05
    assert beihai["heat_efficiency"]["actualValue"] is None
    assert beihai["spot_price"]["targetValue"] == 210.0  # 200 * 1.05
    assert beihai["spot_price"]["actualValue"] == 260.63

    xianghai = res["units"]["XiangHai"]
    assert xianghai["spot_price"]["targetValue"] == 210.0
    assert xianghai["spot_price"]["actualValue"] == 245.22

    gongre = res["units"]["GongRe"]
    assert gongre["coal_consumption"]["targetValue"] == 53207.79
    assert gongre["coal_consumption"]["actualValue"] is None
    assert gongre["heat_unit_consumption"]["targetValue"] == 257.2
    assert gongre["heat_unit_consumption"]["actualValue"] is None
    assert gongre["service_complaint_rate"]["actualValue"] == 0.024

    zhuanghe = res["units"]["ZhuangHe"]
    assert zhuanghe["purchased_heat"]["targetValue"] == 117734.73
    assert zhuanghe["purchased_heat"]["actualValue"] is None


def test_historical_month_returns_monthly_real_values():
    """已出月报月份严格返回 monthly_data_show 计划值与实际值。"""
    fake_responses = {
        "monthly": [
            ("北海", "耗标煤总量", "吨", "plan", 57789.0),
            ("北海", "耗标煤总量", "吨", "real", 46848.88),
            ("庄河", "外购热量", "吉焦", "plan", 181300.0),
            ("庄河", "外购热量", "吉焦", "real", 249708.0),
        ],
        "complaints": [],
        "area": [],
        "spot_rt": [(125.42, date(2026, 1, 31))],
        "spot_beihai": [(13050.0, 100.0, date(2026, 1, 31))],
        "spot_xianghai": [(12316.0, 100.0, date(2026, 1, 31))],
    }
    fake_engine_res = SimpleNamespace(rows=[])

    with (
        patch.object(competition_service, "SessionLocal", return_value=_FakeSession(fake_responses)),
        patch("backend.projects.monthly_data_show.api.workspace.query_month_data_show", return_value=fake_engine_res),
    ):
        res = competition_service.get_auto_fetch_competition_data("2026-01")

    assert res["is_historical"] is True
    assert res["units"]["BeiHai"]["coal_consumption"]["targetValue"] == 57789.0
    assert res["units"]["BeiHai"]["coal_consumption"]["actualValue"] == 46848.88
    assert res["units"]["ZhuangHe"]["purchased_heat"]["actualValue"] == 249708.0
    assert res["units"]["BeiHai"]["spot_price"]["targetValue"] == 131.69
    assert res["units"]["BeiHai"]["spot_price"]["actualValue"] == 130.5


def test_save_and_get_competition_record_contract():
    """验证保存与读取接口序列化结构与入参解析。"""
    captured = {}

    class _WriteReadSession:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def execute(self, sql, params=None):
            sql_text = str(sql)
            if "INSERT INTO competition_monthly_records" in sql_text:
                captured["params"] = params
                status_val = params["status"]
                pub_val = "2026-11-13T15:30:00+08:00" if status_val == "final" else None
                return _FakeResult([(99, status_val, pub_val, "2026-11-13T15:30:00+08:00")])
            if "SELECT id, report_month" in sql_text:
                return _FakeResult([
                    (
                        99,
                        date(2026, 11, 1),
                        "final",
                        115000.0,
                        8456.0,
                        123456.0,
                        0,
                        [{"code": "BeiHai", "baseReward": 60000, "extraRewards": [{"title": "稳供", "amount": 8456}], "calculatedReward": 68456}],
                        {"month": "2026-11"},
                        "2026-11-13T15:30:00+08:00",
                        "2026-11-13T14:30:00",
                        "2026-11-13T15:30:00+08:00",
                    )
                ])
            return _FakeResult([])

        def commit(self):
            captured["committed"] = True

    with (
        patch.object(competition_service, "ensure_competition_table"),
        patch.object(competition_service, "SessionLocal", return_value=_WriteReadSession()),
    ):
        save_res = competition_service.save_competition_record(
            "2026-11",
            {
                "status": "final",
                "base_reward": 115000.0,
                "extra_reward": 8456.0,
                "total_reward": 123456.0,
                "disqualified_count": 0,
                "data_payload": [{"code": "BeiHai"}],
                "summary_payload": {"month": "2026-11"},
            },
        )
        get_res = competition_service.get_competition_record("2026-11")

    assert save_res["ok"] is True
    assert save_res["status"] == "final"
    assert save_res["published_at"] is not None
    assert captured["committed"] is True
    assert captured["params"]["report_month"] == date(2026, 11, 1)
    assert captured["params"]["status"] == "final"
    assert captured["params"]["base_reward"] == 115000.0
    assert captured["params"]["extra_reward"] == 8456.0
    assert get_res["ok"] is True
    assert get_res["found"] is True
    assert get_res["status"] == "final"
    assert get_res["base_reward"] == 115000.0
    assert get_res["extra_reward"] == 8456.0
    assert get_res["total_reward"] == 123456.0
    assert get_res["published_at"] == "2026-11-13T15:30:00+08:00"
    assert get_res["summary_payload"] == {"month": "2026-11"}


def test_save_invalid_status_rejected_and_season_summary_distinguishes_final():
    """校验非法状态拒绝，并验证供暖期兑现台账仅将 final 计入已定稿统计。"""
    import pytest

    with patch.object(competition_service, "ensure_competition_table"):
        with pytest.raises(ValueError):
            competition_service.save_competition_record("2026-11", {"status": "unknown"})

    class _SeasonSession:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def execute(self, sql, params=None):
            return _FakeResult([
                (
                    date(2026, 11, 1),
                    "final",
                    260000.0,
                    5000.0,
                    265000.0,
                    0,
                    [{"code": "BeiHai", "name": "北海热电厂", "score": 100.0, "baseReward": 70000.0, "extraRewards": [{"title": "专项", "amount": 5000}], "calculatedReward": 75000.0, "eligible": True}],
                    {},
                    "2026-12-01T10:00:00",
                    "2026-12-01T10:00:00",
                ),
                (
                    date(2026, 12, 1),
                    "saved",
                    250000.0,
                    2000.0,
                    252000.0,
                    1,
                    [{"code": "BeiHai", "name": "北海热电厂", "score": 95.0, "baseReward": 66500.0, "extraRewards": [{"title": "加分", "amount": 2000}], "calculatedReward": 68500.0, "eligible": True}],
                    {},
                    None,
                    "2027-01-02T09:00:00",
                ),
            ])

    with (
        patch.object(competition_service, "ensure_competition_table"),
        patch.object(competition_service, "SessionLocal", return_value=_SeasonSession()),
    ):
        res = competition_service.get_competition_records_summary(["2026-11", "2026-12", "2027-01", "2027-02", "2027-03"])

    assert res["ok"] is True
    assert len(res["records"]) == 5
    assert res["records"][0]["status"] == "final"
    assert res["records"][1]["status"] == "saved"
    assert res["records"][2]["status"] == "unrecorded"
    assert res["final_summary"] == {
        "count": 1,
        "base_reward": 260000.0,
        "extra_reward": 5000.0,
        "total_reward": 265000.0,
    }
    assert res["all_saved_summary"] == {
        "count": 2,
        "base_reward": 510000.0,
        "extra_reward": 7000.0,
        "total_reward": 517000.0,
    }
    beihai_nov = next(u for u in res["records"][0]["units"] if u["code"] == "BeiHai")
    assert beihai_nov["extraReward"] == 5000.0
    assert beihai_nov["reward"] == 75000.0


def test_beihai_merges_cogeneration_and_water_boiler():
    """北海热电厂需合并“北海”（联产）与“北海水炉”双口径，全厂热效率同步按聚合后口径重算。"""
    fake_responses = {
        "monthly": [
            ("北海", "耗标煤总量", "吨", "plan", 25130.24),
            ("北海", "耗标煤总量", "吨", "real", 21837.73),
            ("北海水炉", "耗标煤总量", "吨", "plan", 4904.55),
            ("北海水炉", "耗标煤总量", "吨", "real", 15018.95),
            ("北海", "电厂耗水量", "吨", "plan", 101743.20),
            ("北海", "电厂耗水量", "吨", "real", 51023.00),
            ("北海水炉", "电厂耗水量", "吨", "plan", 1459.17),
            ("北海水炉", "电厂耗水量", "吨", "real", 5795.00),
        ],
        "complaints": [],
        "area": [],
        "spot_rt": [(175.02, date(2026, 11, 30))],
        "spot_beihai": [(20806.0, 100.0, date(2026, 11, 27))],
        "spot_xianghai": [(19879.0, 100.0, date(2026, 11, 27))],
    }

    def _mock_engine(req):
        if getattr(req, "aggregate_companies", False):
            assert req.companies == ["北海", "北海水炉"]
            return SimpleNamespace(
                rows=[
                    {"company": "聚合口径", "item": "耗标煤总量", "type": "plan", "value": 30034.79},
                    {"company": "聚合口径", "item": "耗标煤总量", "type": "real", "value": 36856.68},
                    {"company": "聚合口径", "item": "电厂耗水量", "type": "plan", "value": 103202.37},
                    {"company": "聚合口径", "item": "电厂耗水量", "type": "real", "value": 56818.00},
                    {"company": "聚合口径", "item": "全厂热效率", "type": "plan", "value": 0.8356},
                    {"company": "聚合口径", "item": "全厂热效率", "type": "real", "value": 0.8301},
                ]
            )
        return SimpleNamespace(
            rows=[
                {"company": "北海", "item": "全厂热效率", "type": "plan", "value": 0.8205},
                {"company": "北海", "item": "全厂热效率", "type": "real", "value": 0.7705},
            ]
        )

    with (
        patch.object(competition_service, "SessionLocal", return_value=_FakeSession(fake_responses)),
        patch("backend.projects.monthly_data_show.api.workspace.query_month_data_show", side_effect=_mock_engine),
    ):
        res = competition_service.get_auto_fetch_competition_data("2026-11")

    beihai = res["units"]["BeiHai"]
    assert beihai["coal_consumption"]["targetValue"] == 30034.79
    assert beihai["coal_consumption"]["actualValue"] == 36856.68
    assert beihai["water_consumption"]["targetValue"] == 103202.37
    assert beihai["water_consumption"]["actualValue"] == 56818.0
    assert beihai["heat_efficiency"]["targetValue"] == 83.56
    assert beihai["heat_efficiency"]["actualValue"] == 83.01
    assert "北海+北海水炉" in beihai["coal_consumption"]["source"]

    # 引擎未返回聚合行时，底表兜底也应自动求和 北海 + 北海水炉
    with (
        patch.object(competition_service, "SessionLocal", return_value=_FakeSession(fake_responses)),
        patch(
            "backend.projects.monthly_data_show.api.workspace.query_month_data_show",
            return_value=SimpleNamespace(rows=[]),
        ),
    ):
        fallback_res = competition_service.get_auto_fetch_competition_data("2026-11")

    fb_beihai = fallback_res["units"]["BeiHai"]
    assert fb_beihai["coal_consumption"]["targetValue"] == 30034.79
    assert fb_beihai["coal_consumption"]["actualValue"] == 36856.68
    assert fb_beihai["water_consumption"]["targetValue"] == 103202.37
    assert fb_beihai["water_consumption"]["actualValue"] == 56818.0


def test_season_summary_includes_custom_extra_rewards():
    """其他单位（手动输入单位名称）的额外嘉奖应计入月度/供暖期 extra_reward 与 total_reward，并输出 custom_extra_reward。"""
    class _CustomExtraSession:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def execute(self, sql, params=None):
            return _FakeResult([
                (
                    date(2026, 11, 1),
                    "final",
                    None,
                    None,
                    None,
                    0,
                    [
                        {
                            "code": "BeiHai",
                            "name": "北海热电厂",
                            "score": 100.0,
                            "baseReward": 70000.0,
                            "extraRewards": [{"title": "竞赛内专项", "amount": 2000}],
                            "calculatedReward": 72000.0,
                            "eligible": True,
                        }
                    ],
                    {
                        "customExtraRewards": [
                            {"unitName": "调度中心", "title": "保供抢险嘉奖", "amount": 3500},
                            {"unitName": "检修公司", "title": "应急支援", "amount": 1500},
                        ]
                    },
                    "2026-12-01T10:00:00",
                    "2026-12-01T10:00:00",
                ),
            ])

    with (
        patch.object(competition_service, "ensure_competition_table"),
        patch.object(competition_service, "SessionLocal", return_value=_CustomExtraSession()),
    ):
        res = competition_service.get_competition_records_summary(["2026-11"])

    assert res["ok"] is True
    rec = res["records"][0]
    assert rec["base_reward"] == 70000.0
    assert rec["custom_extra_reward"] == 5000.0
    assert rec["extra_reward"] == 7000.0
    assert rec["total_reward"] == 77000.0
    assert res["final_summary"] == {
        "count": 1,
        "base_reward": 70000.0,
        "extra_reward": 7000.0,
        "total_reward": 77000.0,
    }


def test_final_record_locked_until_unlocked():
    """已发布定稿 (final) 禁止直接覆盖保存；解除定稿 (saved) 后恢复可保存。"""
    import pytest

    state = {"status": "final", "committed": False}

    class _LockFlowSession:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def execute(self, sql, params=None):
            sql_text = str(sql)
            if "SELECT status" in sql_text:
                return _FakeResult([(state["status"],)] if state["status"] else [])
            if "SELECT id, status, updated_at" in sql_text:
                return _FakeResult([(101, state["status"], "2026-12-07T15:00:00")] if state["status"] else [])
            if "UPDATE competition_monthly_records" in sql_text:
                state["status"] = "saved"
                return _FakeResult([(101, "saved", None, "2026-12-07T15:30:00")])
            if "INSERT INTO competition_monthly_records" in sql_text:
                state["status"] = params["status"]
                return _FakeResult([(101, params["status"], None, "2026-12-07T15:31:00")])
            return _FakeResult([])

        def commit(self):
            state["committed"] = True

    with (
        patch.object(competition_service, "ensure_competition_table"),
        patch.object(competition_service, "SessionLocal", return_value=_LockFlowSession()),
    ):
        # 1) 已定稿时不允许直接 save 或覆盖
        with pytest.raises(ValueError, match="解除定稿"):
            competition_service.save_competition_record("2026-11", {"status": "saved", "data_payload": []})

        # 2) 解除定稿将状态退回 saved
        unlock_res = competition_service.unlock_competition_record("2026-11")
        assert unlock_res["ok"] is True
        assert unlock_res["status"] == "saved"
        assert unlock_res["published_at"] is None
        assert state["committed"] is True

        # 3) 解除后可重新保存
        save_res = competition_service.save_competition_record("2026-11", {"status": "saved", "data_payload": []})
        assert save_res["ok"] is True
        assert save_res["status"] == "saved"

        # 4) 未归档月份不允许解除定稿
        state["status"] = None
        with pytest.raises(ValueError, match="尚未归档"):
            competition_service.unlock_competition_record("2026-12")


def test_unapproved_extra_rewards_not_counted_in_summary():
    """未批准 (approved=False) 的额外嘉奖保留原记录，但不计入单位小计与汇总金额。"""
    class _UnapprovedSession:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def execute(self, sql, params=None):
            return _FakeResult([
                (
                    date(2026, 11, 1),
                    "saved",
                    None,
                    None,
                    None,
                    0,
                    [
                        {
                            "code": "BeiHai",
                            "name": "北海热电厂",
                            "score": 100.0,
                            "baseReward": 70000.0,
                            "extraRewardTotal": 5000.0,  # 模拟历史残留小计，列表均未批准时不应错误兜底
                            "extraRewards": [{"title": "待审专项", "amount": 5000, "approved": False}],
                            "calculatedReward": 70000.0,
                            "eligible": True,
                        },
                        {
                            "code": "XiangHai",
                            "name": "香海热电厂",
                            "score": 90.0,
                            "baseReward": 63000.0,
                            "extraRewards": [
                                {"title": "已批项目", "amount": 3000, "approved": True},
                                {"title": "待批项目", "amount": 2000, "approvalStatus": "pending"},
                                {"title": "未批项目", "amount": 8000, "approved": False},
                            ],
                            "eligible": True,
                        },
                    ],
                    {
                        "customExtraRewards": [
                            {"unitName": "调度中心", "title": "已批协同奖", "amount": 2500, "approved": True},
                            {"unitName": "调度中心", "title": "待批申请奖", "amount": 1000},
                            {"unitName": "检修公司", "title": "未批抢修奖", "amount": 4500, "approvalStatus": "rejected"},
                        ]
                    },
                    "2026-12-08T10:00:00",
                    None,
                ),
            ])

    with (
        patch.object(competition_service, "ensure_competition_table"),
        patch.object(competition_service, "SessionLocal", return_value=_UnapprovedSession()),
    ):
        res = competition_service.get_competition_records_summary(["2026-11"])

    assert res["ok"] is True
    rec = res["records"][0]
    assert rec["base_reward"] == 133000.0
    assert rec["custom_extra_reward"] == 3500.0
    assert rec["extra_reward"] == 8500.0
    assert rec["total_reward"] == 141500.0


def test_yoy_actual_values_fetched_across_sources():
    """验证各数据源（月报+北海聚合、供暖季面积匹配投诉率、现货电价、去年归档手工项）的同期完成值提取。"""
    import json

    fake_responses = {
        "monthly": [
            ("北海", "耗标煤总量", "吨", "plan", 26000.0),
        ],
        "yoy_monthly": [
            ("北海", "耗标煤总量", 25000.0, date(2026, 11, 1)),
            ("北海水炉", "耗标煤总量", 6500.0, date(2026, 11, 1)),
            ("香海", "耗标煤总量", 24500.0, date(2026, 11, 1)),
            ("主城区", "耗标煤总量", 56000.0, date(2026, 11, 1)),
        ],
        "complaints": [
            ("GongRe", "供热公司", 100.0, date(2026, 11, 15)),
        ],
        "yoy_complaints": [
            ("GongRe", "供热公司", 137.0, date(2025, 11, 30)),
        ],
        "area": [
            ("GongRe", 2323.0925, "26-27", None),
            ("GongRe", 2294.8925, "25-26", None),
        ],
        "spot_rt": [(200.0, date(2026, 11, 15))],
        "yoy_spot_rt": [(180.0, date(2025, 11, 30))],
        "spot_beihai": [(22000.0, 100.0, date(2026, 11, 15))],
        "yoy_spot_beihai": [(19550.0, 100.0, date(2025, 11, 30))],
        "spot_xianghai": [(21000.0, 100.0, date(2026, 11, 15))],
        "yoy_spot_xianghai": [],
        "yoy_archive": [
            (
                json.dumps([
                    {
                        "code": "GongRe",
                        "indicators": [
                            {"name": "停供断管率", "actualValue": 98.5},
                            {"name": "安全文明生产", "actualValue": 9.0},
                        ],
                    }
                ]),
            )
        ],
    }

    def _mock_engine(req):
        # 2025-11 同期查询（types=["real"], date_from="2025-11-01"）
        if req.date_from == "2025-11-01" and req.types == ["real"]:
            if getattr(req, "aggregate_companies", False):
                return SimpleNamespace(
                    rows=[
                        {"company": "聚合口径", "item": "耗标煤总量", "type": "real", "value": 31500.0},
                        {"company": "聚合口径", "item": "全厂热效率", "type": "real", "value": 0.79834},
                    ]
                )
            return SimpleNamespace(
                rows=[
                    {"company": "供热公司", "item": "供暖热耗率", "type": "real", "value": 0.026303},
                ]
            )
        return SimpleNamespace(rows=[])

    with (
        patch.object(competition_service, "SessionLocal", return_value=_FakeSession(fake_responses)),
        patch("backend.projects.monthly_data_show.api.workspace.query_month_data_show", side_effect=_mock_engine),
    ):
        res = competition_service.get_auto_fetch_competition_data("2026-11")

    assert res["yoy_month"] == "2025-11"
    beihai = res["units"]["BeiHai"]
    assert beihai["coal_consumption"]["yoyActualValue"] == 31500.0
    assert beihai["heat_efficiency"]["yoyActualValue"] == 79.83
    assert beihai["spot_price"]["yoyActualValue"] == 195.5
    assert beihai["unplanned_outage"]["yoyActualValue"] is None

    xianghai = res["units"]["XiangHai"]
    assert xianghai["coal_consumption"]["yoyActualValue"] == 24500.0
    assert xianghai["spot_price"]["yoyActualValue"] is None

    gongre = res["units"]["GongRe"]
    assert gongre["coal_consumption"]["yoyActualValue"] == 56000.0
    assert gongre["heat_unit_consumption"]["yoyActualValue"] == 263.03
    # 137 / 2294.8925 (匹配 25-26 供暖季面积) = 0.0597
    assert gongre["service_complaint_rate"]["yoyActualValue"] == 0.0597
    assert gongre["pipe_break_rate"]["yoyActualValue"] == 98.5
    assert gongre["safety_production"]["yoyActualValue"] == 9.0


