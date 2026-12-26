"""数据分析页「拆分北海口径」（北海热电联产 / 北海水炉）单元测试。"""

from __future__ import annotations

import json
from datetime import date

from sqlalchemy import Column, Date, Integer, Numeric, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from backend.projects.daily_report_25_26.api import legacy_full
from backend.services import data_analysis as data_analysis_service
from backend.services.heating_metrics.analysis_engine import HeatingAnalysisEngine

_Base = declarative_base()


class _DailyBasic(_Base):
    __tablename__ = "daily_basic_data"
    id = Column(Integer, primary_key=True)
    company = Column(Text, nullable=False)
    company_cn = Column(Text)
    sheet_name = Column(Text, nullable=False)
    item = Column(Text, nullable=False)
    item_cn = Column(Text)
    value = Column(Numeric(18, 4))
    unit = Column(Text)
    date = Column(Date, nullable=False)


def _make_session():
    engine = create_engine("sqlite:///:memory:", future=True)
    _Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, future=True)()


def _add_rows(session, rows):
    for comp, comp_cn, sheet, item, item_cn, unit, d, val in rows:
        session.add(
            _DailyBasic(
                company=comp,
                company_cn=comp_cn,
                sheet_name=sheet,
                item=item,
                item_cn=item_cn,
                unit=unit,
                date=d,
                value=val,
            )
        )
    session.commit()


def _attach_sqlite_adapters(engine, session):
    """为 SQLite 内存库适配 PG 专属 FILTER 语法，保留业务推导逻辑完整执行。"""

    def _agg_beihai_sub(biz_start, biz_end, peer_start, peer_end, sheet_name=None):
        out = {}
        for row in session.query(_DailyBasic).filter(_DailyBasic.company == "BeiHai").all():
            if sheet_name and row.sheet_name != sheet_name:
                continue
            if row.sheet_name not in ("BeiHai_co_generation_Sheet", "BeiHai_water_boiler_Sheet"):
                continue
            key = (row.sheet_name, row.item)
            entry = out.setdefault(
                key,
                {
                    "sheet_name": row.sheet_name,
                    "company": row.company,
                    "company_cn": row.company_cn,
                    "item_cn": row.item_cn,
                    "unit": row.unit,
                    "biz": 0.0,
                    "peer": 0.0,
                },
            )
            val = float(row.value or 0.0)
            if biz_start <= row.date <= biz_end:
                entry["biz"] += val
            if peer_start <= row.date <= peer_end:
                entry["peer"] += val
        return out

    def _agg_company(biz_start, biz_end, peer_start, peer_end, companies=None, counter_anchor=None):
        comp_filter = set(companies) if companies else None
        out = {}
        for row in session.query(_DailyBasic).all():
            if comp_filter and row.company not in comp_filter:
                continue
            key = (row.company, row.item)
            entry = out.setdefault(
                key,
                {
                    "company_cn": row.company_cn,
                    "item_cn": row.item_cn,
                    "unit": row.unit,
                    "biz": 0.0,
                    "peer": 0.0,
                },
            )
            val = float(row.value or 0.0)
            if biz_start <= row.date <= biz_end:
                entry["biz"] += val
            if peer_start <= row.date <= peer_end:
                entry["peer"] += val
        return out

    constants = {
        ("BeiHai", "price_power_sales"): 0.33,
        ("BeiHai", "price_inner_heat_sales"): 50.0,
        ("BeiHai", "price_std_coal"): 1100.0,
        ("BeiHai", "price_std_coal_comparable"): 1000.0,
        ("BeiHai", "price_purchased_water"): 4.5,
        ("BeiHai", "price_natural_gas"): 3.2,
    }

    engine.fetch_base_beihai_sub = _agg_beihai_sub
    engine.fetch_base_aggregated_range = _agg_company
    engine.fetch_constants = lambda biz_period, peer_period: (dict(constants), dict(constants))


def test_schema_contains_beihai_sub_units_without_polluting_default_display():
    schema_payload, error = legacy_full._build_data_analysis_schema_payload(None)
    assert error is None
    assert schema_payload is not None

    unit_dict = schema_payload["unit_dict"]
    assert unit_dict["BeiHai"] == "北海热电厂"
    assert unit_dict["BeiHai_co_generation_Sheet"] == "北海热电联产"
    assert unit_dict["BeiHai_water_boiler_Sheet"] == "北海水炉"

    display_keys = schema_payload["display_unit_keys"]
    assert "BeiHai" in display_keys
    assert "BeiHai_co_generation_Sheet" not in display_keys
    assert "BeiHai_water_boiler_Sheet" not in display_keys
    assert len(display_keys) == 10

    assert "analysis_beihai_sub_daily" in schema_payload["view_mapping"]["单日数据"]
    assert "analysis_beihai_sub_sum" in schema_payload["view_mapping"]["累计数据"]
    assert "analysis_beihai_sub_daily" in schema_payload["metric_group_views"]["primary"]
    assert "analysis_beihai_sub_sum" in schema_payload["metric_group_views"]["primary"]


def test_beihai_sub_engine_missing_items_and_closure():
    session = _make_session()
    d = date(2026, 12, 24)
    p = date(2025, 12, 24)
    _add_rows(
        session,
        [
            # 热电联产
            ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "amount_heat_supply", "供热量", "GJ", d, 20000),
            ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "amount_power_generation", "发电量", "万kWh", d, 120),
            ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "amount_power_sales", "售电量", "万kWh", d, 70),
            ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "amount_steam_supply", "供汽量", "吨", d, 1000),
            ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "consumption_std_coal", "标煤耗量", "吨", d, 1300),
            ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "consumption_water", "耗水量", "吨", d, 3000),
            ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "amount_boiler_steam_running", "运行汽炉数", "台", d, 3),
            ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "amount_turbine_running", "运行汽轮机数", "台", d, 3),
            # 同期
            ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "amount_heat_supply", "供热量", "GJ", p, 18000),
            ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "amount_power_sales", "售电量", "万kWh", p, 60),
            ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "consumption_std_coal", "标煤耗量", "吨", p, 1200),
            # 水炉（无发电/售电/供汽/汽炉/汽轮机）
            ("BeiHai", "北海热电厂", "BeiHai_water_boiler_Sheet", "amount_heat_supply", "供热量", "GJ", d, 25000),
            ("BeiHai", "北海热电厂", "BeiHai_water_boiler_Sheet", "consumption_std_coal", "标煤耗量", "吨", d, 950),
            ("BeiHai", "北海热电厂", "BeiHai_water_boiler_Sheet", "consumption_water", "耗水量", "吨", d, 500),
            ("BeiHai", "北海热电厂", "BeiHai_water_boiler_Sheet", "amount_boiler_water_running", "运行水炉数", "台", d, 3),
            # 同期
            ("BeiHai", "北海热电厂", "BeiHai_water_boiler_Sheet", "amount_heat_supply", "供热量", "GJ", p, 14000),
            ("BeiHai", "北海热电厂", "BeiHai_water_boiler_Sheet", "consumption_std_coal", "标煤耗量", "吨", p, 520),
        ],
    )
    eng = HeatingAnalysisEngine(session)
    _attach_sqlite_adapters(eng, session)

    co_map = eng.compute_analysis_rows(
        "BeiHai_co_generation_Sheet",
        [
            "amount_heat_supply",
            "amount_power_sales",
            "amount_boiler_water_running",
            "eco_power_supply_income",
            "eco_inner_heat_supply_income",
            "eco_direct_income",
            "eco_coal_cost",
            "eco_purchased_water_cost",
            "eco_marginal_profit",
            "eco_comparable_marginal_profit",
            "rate_overall_efficiency",
        ],
        d,
        d,
    )
    wb_map = eng.compute_analysis_rows(
        "BeiHai_water_boiler_Sheet",
        [
            "amount_heat_supply",
            "amount_power_generation",
            "amount_power_sales",
            "amount_steam_supply",
            "amount_boiler_steam_running",
            "amount_turbine_running",
            "eco_power_supply_income",
            "eco_inner_heat_supply_income",
            "eco_direct_income",
            "eco_coal_cost",
            "eco_purchased_water_cost",
            "eco_marginal_profit",
            "eco_comparable_marginal_profit",
            "rate_overall_efficiency",
        ],
        d,
        d,
    )
    bh_map = eng.compute_analysis_rows(
        "BeiHai",
        [
            "amount_heat_supply",
            "amount_power_sales",
            "eco_power_supply_income",
            "eco_inner_heat_supply_income",
            "eco_direct_income",
            "eco_coal_cost",
            "eco_purchased_water_cost",
            "eco_marginal_profit",
            "eco_comparable_marginal_profit",
        ],
        d,
        d,
    )

    # 水炉缺失基础指标与售电收入均不产出（由接口层标记为 missing=True / —）
    for missing_key in (
        "amount_power_generation",
        "amount_power_sales",
        "amount_steam_supply",
        "amount_boiler_steam_running",
        "amount_turbine_running",
        "eco_power_supply_income",
    ):
        assert missing_key not in wb_map, f"水炉不应产出 {missing_key}"

    # 热电联产缺失水炉台数不产出，但产出全部联产指标
    assert "amount_boiler_water_running" not in co_map
    assert co_map["eco_power_supply_income"]["value_biz_date"] == 70 * 0.33
    assert co_map["amount_heat_supply"]["company_cn"] == "北海热电联产"
    assert wb_map["amount_heat_supply"]["company_cn"] == "北海水炉"

    # 水炉直接收入仅含内售热收入（售电收入与暖收入均按 0 参与计算）
    expected_wb_heat_inc = 25000 * 50.0 / 10000.0
    assert abs(wb_map["eco_direct_income"]["value_biz_date"] - expected_wb_heat_inc) < 1e-6

    # 可累加指标闭合：热电联产 + 水炉 == 北海全厂
    for k in (
        "amount_heat_supply",
        "eco_inner_heat_supply_income",
        "eco_direct_income",
        "eco_coal_cost",
        "eco_purchased_water_cost",
        "eco_marginal_profit",
        "eco_comparable_marginal_profit",
    ):
        sum_val = co_map[k]["value_biz_date"] + wb_map[k]["value_biz_date"]
        bh_val = bh_map[k]["value_biz_date"]
        assert abs(sum_val - bh_val) < 1e-6, f"{k}: CO+WB={sum_val} != BH={bh_val}"


    # 额外验证：即使常量表异常存在 eco_season_heating_income，子口径也绝不误分摊暖收入
    orig_fetch_const = eng.fetch_constants
    def _const_with_heating(bp, pp):
        cb, cp = orig_fetch_const(bp, pp)
        cb[("BeiHai", "eco_season_heating_income")] = 99999.0
        cp[("BeiHai", "eco_season_heating_income")] = 99999.0
        return cb, cp
    eng.fetch_constants = _const_with_heating
    wb_no_heat_inc = eng.compute_analysis_rows("BeiHai_water_boiler_Sheet", ["eco_direct_income"], d, d)
    assert abs(wb_no_heat_inc["eco_direct_income"]["value_biz_date"] - expected_wb_heat_inc) < 1e-6


def test_legacy_full_sub_scope_constants_plan_note_and_missing_flags(monkeypatch):
    schema_payload, _ = legacy_full._build_data_analysis_schema_payload(None)

    captured_const_calls = []

    def fake_query_analysis_rows(view_name, unit_key, metric_keys, start_date, end_date, sheet_name=None, north_three_scope=None):
        assert unit_key == "BeiHai"
        assert sheet_name == "BeiHai_water_boiler_Sheet"
        if "amount_heat_supply" in metric_keys:
            return {
                "amount_heat_supply": {
                    "company": "BeiHai",
                    "item": "amount_heat_supply",
                    "unit": "GJ",
                    "biz_date": start_date,
                    "peer_date": date(start_date.year - 1, start_date.month, start_date.day),
                    "value_biz_date": 25000.0,
                    "value_peer_date": 14000.0,
                },
                "eco_direct_income": {
                    "company": "BeiHai",
                    "item": "eco_direct_income",
                    "unit": "万元",
                    "biz_date": start_date,
                    "peer_date": date(start_date.year - 1, start_date.month, start_date.day),
                    "value_biz_date": 125.0,
                    "value_peer_date": 70.0,
                },
            }
        return {}

    def fake_query_constant_rows(unit_key, metric_keys):
        captured_const_calls.append((unit_key, list(metric_keys)))
        assert unit_key == "BeiHai"
        return {
            key: {"item": key, "unit": "元/吨", "value": 1100.0, "peer": 1000.0, "period": "26-27", "peer_period": "25-26"}
            for key in metric_keys
        }

    def fail_if_plan_called(*args, **kwargs):
        raise AssertionError("北海子口径不应调用全厂月度计划对比")

    monkeypatch.setattr(legacy_full, "_query_analysis_rows", fake_query_analysis_rows)
    monkeypatch.setattr(legacy_full, "_query_constant_rows", fake_query_constant_rows)
    monkeypatch.setattr(data_analysis_service, "_build_plan_comparison_payload", fail_if_plan_called)

    payload = legacy_full.DataAnalysisQueryPayload(
        unit_key="BeiHai_water_boiler_Sheet",
        metrics=[
            "amount_heat_supply",
            "amount_power_sales",
            "eco_power_supply_income",
            "eco_direct_income",
            "price_std_coal",
            "price_power_sales",
            "price_natural_gas",
            "rate_steam_network_loss",
        ],
        analysis_mode="daily",
        start_date=date(2026, 12, 24),
        end_date=date(2026, 12, 24),
        request_ai_report=False,
    )

    resp = legacy_full._execute_data_analysis_query_legacy(payload, schema_payload, None)
    assert resp.status_code == 200
    body = json.loads(resp.body.decode("utf-8"))

    assert body["unit_key"] == "BeiHai_water_boiler_Sheet"
    assert body["unit_label"] == "北海水炉"
    assert body["view"] == "analysis_beihai_sub_daily"
    assert "plan_comparison" not in body
    assert body["plan_comparison_note"] == data_analysis_service.BEIHAI_SUB_PLAN_NOTE

    # 常量查询已归并到 BeiHai 并排除水炉不适用的售电单价/天然气单价
    assert captured_const_calls == [("BeiHai", ["price_std_coal"])]

    row_map = {r["key"]: r for r in body["rows"]}
    assert row_map["amount_heat_supply"]["missing"] is False
    assert row_map["amount_heat_supply"]["current"] == 25000.0
    assert row_map["eco_direct_income"]["current"] == 125.0
    assert row_map["price_std_coal"]["missing"] is False

    for missing_key in (
        "amount_power_sales",
        "eco_power_supply_income",
        "price_power_sales",
        "price_natural_gas",
        "rate_steam_network_loss",
    ):
        assert row_map[missing_key]["missing"] is True
        assert row_map[missing_key]["current"] is None
        assert row_map[missing_key]["peer"] is None
        assert row_map[missing_key]["delta"] is None


def test_plan_unit_mapping_excludes_beihai_sub_sheets():
    for key in (
        "BeiHai_co_generation_Sheet",
        "BeiHai_water_boiler_Sheet",
        "BeiHai_co_generation_sheet",
        "BeiHai_water_boiler_sheet",
    ):
        assert key not in data_analysis_service.PLAN_UNIT_MAPPING
