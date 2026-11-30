# -*- coding: utf-8 -*-
"""主城区供热联合评价模型单元测试。"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[4]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.projects.daily_report_25_26.api.dashboard import public_router as dashboard_public_router  # noqa: E402
from backend.projects.daily_report_25_26.api.joint_evaluation import router as joint_eval_router  # noqa: E402
from backend.projects.daily_report_25_26.services.joint_evaluation import (  # noqa: E402
    _fetch_near_temperature_daily_map,
    _normalize_area_to_10k_m2,
    aggregate_eval_rows,
    build_daily_eval_row,
    build_forecast_payload,
    build_joint_evaluation_for_dashboard,
    collect_rolling_periods,
    is_valid_eval_date,
    resolve_nearest_valid_eval_date,
    split_date_range,
)
from backend.services.auth_manager import get_current_session  # noqa: E402


def test_eval_date_window_filtering() -> None:
    """确认 11.1-11.4 与 4.1-4.5 被剔除，仅保留 11.5-3.31。"""
    for day in (date(2026, 11, 1), date(2026, 11, 4), date(2027, 4, 1), date(2027, 4, 5), date(2026, 10, 31)):
        assert not is_valid_eval_date(day)

    for day in (date(2026, 11, 5), date(2026, 12, 31), date(2027, 1, 15), date(2027, 2, 28), date(2027, 3, 31)):
        assert is_valid_eval_date(day)

    valid, excluded = split_date_range(date(2026, 11, 1), date(2026, 11, 7))
    assert valid == [date(2026, 11, 5), date(2026, 11, 6), date(2026, 11, 7)]
    assert excluded == [date(2026, 11, 1), date(2026, 11, 2), date(2026, 11, 3), date(2026, 11, 4)]

    valid_end, excluded_end = split_date_range(date(2027, 3, 30), date(2027, 4, 5))
    assert valid_end == [date(2027, 3, 30), date(2027, 3, 31)]
    assert len(excluded_end) == 5


def test_rolling_periods_skips_excluded_dates() -> None:
    """确认滚动周期在跨过 4.1-4.5 时自动跳过测算外日期。"""
    chunks, skipped = collect_rolling_periods(date(2027, 4, 3), period_days=3, period_count=2)
    assert skipped == [date(2027, 4, 1), date(2027, 4, 2), date(2027, 4, 3)]
    assert chunks == [
        [date(2027, 3, 26), date(2027, 3, 27), date(2027, 3, 28)],
        [date(2027, 3, 29), date(2027, 3, 30), date(2027, 3, 31)],
    ]


def test_area_unit_normalization() -> None:
    """确认 constant_data 以万㎡录入时直接保留万㎡，若以㎡录入则自动换算为万㎡。"""
    assert abs(_normalize_area_to_10k_m2(2300.410422, "万㎡") - 2300.410422) < 1e-6
    assert abs(_normalize_area_to_10k_m2(2300.410422, None) - 2300.410422) < 1e-6
    assert abs(_normalize_area_to_10k_m2(23004104.22, "㎡") - 2300.410422) < 1e-6
    assert abs(_normalize_area_to_10k_m2(23004104.22, None) - 2300.410422) < 1e-6


def test_report_nov5_to_nov22_reconciliation() -> None:
    """用汇报附表（四）11月5日—22日样本数据校验参考单耗、偏差率、投诉指数与象限。"""
    area_10k = 2300.410422
    # 11月2日-4日前置气温及 11月5日-22日气温、实际单耗、实际投诉
    temps = {
        "2026-11-02": 10.52,
        "2026-11-03": 14.03,
        "2026-11-04": 16.05,
        "2026-11-05": 12.90,
        "2026-11-06": 6.09,
        "2026-11-07": 5.13,
        "2026-11-08": 1.58,
        "2026-11-09": 3.09,
        "2026-11-10": 9.90,
        "2026-11-11": 11.52,
        "2026-11-12": 12.21,
        "2026-11-13": 12.03,
        "2026-11-14": 10.83,
        "2026-11-15": 7.66,
        "2026-11-16": 5.85,
        "2026-11-17": 4.57,
        "2026-11-18": 4.42,
        "2026-11-19": 3.21,
        "2026-11-20": 2.56,
        "2026-11-21": -0.05,
        "2026-11-22": 4.34,
    }
    actual_unit_heats = [
        10.91, 12.79, 15.04, 18.68, 15.49, 13.20,
        12.54, 11.98, 10.75, 11.43, 13.73, 13.25,
        14.96, 18.94, 18.92, 18.91, 18.13, 16.05,
    ]
    complaints = [
        263, 268, 274, 242, 174, 149,
        89, 61, 50, 46, 51, 76,
        130, 87, 89, 60, 55, 101,
    ]

    heat_map = {}
    complaint_map = {}
    eval_rows = []
    start = date(2026, 11, 5)
    for idx in range(18):
        day = start + timedelta(days=idx)
        heat_map[day] = actual_unit_heats[idx] * area_10k
        complaint_map[day] = float(complaints[idx])
        eval_rows.append(build_daily_eval_row(day, area_10k, temps, heat_map, complaint_map))

    # 校验首日 11-05：参考单耗 9.29，偏差率 +17.37%左右，投诉指数 316.8，Ⅰ象限
    day1 = eval_rows[0]
    assert abs(day1["ref_unit_heat"] - 9.30) <= 0.02
    assert day1["quadrant"]["code"] == "I"
    assert abs(day1["complaint_index"] - 316.8) <= 0.2

    # 校验 18 天累计汇总：参考总耗热约 602,678 GJ，偏差率约 +1.41%，实际投诉 2265，投诉指数 151.6
    summary = aggregate_eval_rows(eval_rows)
    assert summary["valid_days"] == 18
    assert summary["actual_complaints"] == 2265
    assert abs(summary["ref_heat_gj"] - 602678) <= 300
    assert abs(summary["heat_deviation_pct"] - 1.41) <= 0.15
    assert abs(summary["complaint_index"] - 151.6) <= 0.2
    assert summary["quadrant"]["code"] == "I"


def test_joint_evaluation_api_allows_project_members_and_denies_outsiders() -> None:
    """确认 /joint-evaluation 对无项目权限账号返回 403，对有权访问生产日报项目的用户组正常放行。"""
    app = FastAPI()
    app.include_router(joint_eval_router)
    client = TestClient(app)

    app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(
        group="tube_supplier",
        has_project_access=lambda project_key: False,
    )
    denied = client.get("/joint-evaluation")
    assert denied.status_code == 403

    for group in ("Global_admin", "Group_admin", "ZhuChengQu_admin", "Unit_admin", "unit_filler", "shoudian_filler", "Group_viewer"):
        app.dependency_overrides[get_current_session] = lambda g=group: SimpleNamespace(
            group=g,
            has_project_access=lambda project_key: project_key == "daily_report_25_26",
        )
        with patch("backend.projects.daily_report_25_26.api.joint_evaluation.SessionLocal"), patch(
            "backend.projects.daily_report_25_26.api.joint_evaluation.build_joint_evaluation",
            return_value={"ok": True, "mode": "single"},
        ):
            allowed = client.get("/joint-evaluation")
        assert allowed.status_code == 200
        assert allowed.json()["ok"] is True


def test_forecast_payload_uses_five_days_after_biz_date_excluding_base() -> None:
    """确认预报固定展示业务日之后 5 日（不含业务日自身），且逐日滚算前 3 日热惯性基准。"""
    near_map = {
        "2026-11-21": {"avg_temp": 0.0, "min_temp": -2.0, "max_temp": 2.0, "hours_count": 24},
        "2026-11-22": {"avg_temp": 4.34, "min_temp": -1.8, "max_temp": 10.1, "hours_count": 24},
        "2026-11-23": {"avg_temp": 6.86, "min_temp": 3.3, "max_temp": 10.1, "hours_count": 24},
        "2026-11-24": {"avg_temp": 0.56, "min_temp": -1.0, "max_temp": 2.0, "hours_count": 24},
        "2026-11-25": {"avg_temp": 7.82, "min_temp": 1.4, "max_temp": 11.0, "hours_count": 24},
        "2026-11-26": {"avg_temp": 10.78, "min_temp": 9.6, "max_temp": 12.7, "hours_count": 24},
        "2026-11-27": {"avg_temp": 8.86, "min_temp": 6.4, "max_temp": 11.7, "hours_count": 24},
        "2026-11-28": {"avg_temp": 3.73, "min_temp": 3.0, "max_temp": 5.6, "hours_count": 24},
        "2026-11-29": {"avg_temp": 7.20, "min_temp": 2.6, "max_temp": 10.5, "hours_count": 24},
        # 第 6 日（11-30）即使存在也不应进入固定 5 日预报列表
        "2026-11-30": {"avg_temp": 10.76, "min_temp": 9.1, "max_temp": 14.4, "hours_count": 24},
    }
    area_map = {"26-27": 2323.0925}

    forecast = build_forecast_payload(
        base_date=date(2026, 11, 24),
        near_temp_map=near_map,
        fallback_avg_temp_map={},
        area_map=area_map,
        base_actual_heat_gj=40876.0,
        base_actual_complaints=95.0,
    )

    assert forecast["base_date"] == "2026-11-24"
    assert forecast["horizon_days"] == 5
    assert forecast["temperature_type"] == "near"
    assert forecast["baseline"]["date"] == "2026-11-24"
    assert forecast["baseline"]["actual_heat_gj"] == 40876.0
    assert [d["date"] for d in forecast["days"]] == [
        "2026-11-25",
        "2026-11-26",
        "2026-11-27",
        "2026-11-28",
        "2026-11-29",
    ]
    # 验证 11-25 的前 3 日均值来自 11-22/23/24 的 HDD20 均值
    d1, d2, d3, d4, d5 = forecast["days"]
    assert d1["offset_days"] == 1
    assert abs(d1["hdd20_prev3"] - ((15.66 + 13.14 + 19.44) / 3.0)) <= 0.02
    assert d1["ref_heat_gj"] > 0
    assert d2["ref_heat_gj"] < d1["ref_heat_gj"]
    # 验证第 5 日 11-29 的前 3 日均值来自 11-26/27/28 的 HDD20 均值
    assert abs(d5["hdd20_prev3"] - ((9.22 + 11.14 + 16.27) / 3.0)) <= 0.02
    assert d5["delta_vs_base_actual_gj"] is not None
    assert d5["advice"]["tag"]
    assert forecast["advisory"]["trend_type"] == "warming"
    assert forecast["advisory"]["total_ref_heat_gj"] > 0


def test_fetch_near_temperature_daily_map_filters_near_type() -> None:
    """确认预报气温查询 SQL 严格限定 type = 'near'。"""
    captured = {}

    class DummyResult:
        def mappings(self):
            return self

        def all(self):
            return [{"day": date(2026, 11, 25), "avg_temp": 7.82, "min_temp": 1.4, "max_temp": 11.0, "hours_count": 24}]

    class DummySession:
        def execute(self, sql, params):
            captured["sql"] = str(sql)
            captured["params"] = params
            return DummyResult()

    out = _fetch_near_temperature_daily_map(DummySession(), date(2026, 11, 25), date(2026, 11, 27))
    assert "type = :temp_type" in captured["sql"]
    assert captured["params"]["temp_type"] == "near"
    assert out["2026-11-25"]["hours_count"] == 24


def test_resolve_nearest_valid_eval_date_and_dashboard_fallback() -> None:
    """确认非测算期自动回退至最近有效评价日，且看板接口无权限拦截。"""
    assert resolve_nearest_valid_eval_date(date(2026, 11, 30)) == date(2026, 11, 30)
    assert resolve_nearest_valid_eval_date(date(2026, 4, 3)) == date(2026, 3, 31)
    assert resolve_nearest_valid_eval_date(date(2026, 11, 4)) == date(2026, 3, 31)

    captured = {}

    def fake_build(db, **kwargs):
        captured.update(kwargs)
        return {"ok": True, "anchor_date": kwargs["biz_date"].isoformat(), "valid_day_count": 7}

    with patch("backend.projects.daily_report_25_26.services.joint_evaluation.build_joint_evaluation", side_effect=fake_build):
        res = build_joint_evaluation_for_dashboard(object(), show_date="2026-04-03")
    assert captured["mode"] == "single"
    assert captured["biz_date"] == date(2026, 3, 31)
    assert captured["period_days"] == 1
    assert captured["period_count"] == 7
    assert res["requested_date"] == "2026-04-03"
    assert res["effective_date"] == "2026-03-31"
    assert res["fell_back_to_nearest"] is True

    app = FastAPI()
    app.include_router(dashboard_public_router, prefix="/api/v1/projects/daily_report_25_26")
    with patch("backend.projects.daily_report_25_26.api.dashboard.SessionLocal"), patch(
        "backend.projects.daily_report_25_26.services.joint_evaluation.build_joint_evaluation_for_dashboard",
        return_value={"ok": True, "effective_date": "2026-03-31", "fell_back_to_nearest": True},
    ):
        client = TestClient(app)
        resp = client.get("/api/v1/projects/daily_report_25_26/dashboard/joint_evaluation?show_date=2026-04-03")
        assert resp.status_code == 200
        assert resp.json()["effective_date"] == "2026-03-31"

