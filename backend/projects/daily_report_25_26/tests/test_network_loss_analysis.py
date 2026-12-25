"""数据分析页三项网损率计算指标单元测试。"""

from datetime import date
from sqlalchemy import Column, Date, Integer, Numeric, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from backend.projects.daily_report_25_26.api import legacy_full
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


def _attach_base_agg_adapter(engine, session):
    """适配 SQLite 内存库（替代 PostgreSQL 专属 FILTER/tuple IN 语法），分母查询仍走真实 SQL。"""

    def _agg(biz_start, biz_end, peer_start, peer_end, companies=None, counter_anchor=None):
        comp_filter = set(companies) if companies else None
        out = {}
        for row in session.query(_DailyBasic).all():
            if comp_filter and row.company not in comp_filter:
                continue
            key = (row.company, row.item)
            entry = out.setdefault(key, {
                "company_cn": row.company_cn,
                "item_cn": row.item_cn,
                "unit": row.unit,
                "biz": 0.0,
                "peer": 0.0,
            })
            val = float(row.value or 0.0)
            if biz_start <= row.date <= biz_end:
                entry["biz"] += val
            if peer_start <= row.date <= peer_end:
                entry["peer"] += val
        return out

    engine.fetch_base_aggregated_range = _agg
    engine.fetch_constants = lambda biz_period, peer_period: ({}, {})


def test_network_loss_rates_daily_cumulative_and_scope():
    session = _make_session()
    d1, d2 = date(2026, 12, 1), date(2026, 12, 2)
    p1, p2 = date(2025, 12, 1), date(2025, 12, 2)
    _add_rows(session, [
        # 2026-12-01（刻意在天然气炉加大量供汽量，验证 SQL 分母查询排除天然气炉）
        ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "amount_steam_supply", "供汽量", "吨", d1, 100),
        ("BeiHai", "北海热电厂", "BeiHai_gas_boiler_Sheet", "amount_steam_supply", "供汽量", "吨", d1, 9999),
        ("XiangHai", "香海热电厂", "XiangHai_Sheet", "amount_steam_supply", "供汽量", "吨", d1, 100),
        ("GongRe", "供热公司", "GongRe_Sheet", "amount_steam_network_loss", "汽网网损量", "吨", d1, 40),
        ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "amount_first_station_heat_supply", "首站供热量", "GJ", d1, 200),
        ("BeiHai", "北海热电厂", "BeiHai_water_boiler_Sheet", "amount_first_station_heat_supply", "首站供热量", "GJ", d1, 100),
        ("XiangHai", "香海热电厂", "XiangHai_Sheet", "amount_first_station_heat_supply", "首站供热量", "GJ", d1, 200),
        ("GongRe", "供热公司", "GongRe_Sheet", "amount_high_temp_water_network_loss", "高温水网网损量", "GJ", d1, 100),
        ("XiangHai", "香海热电厂", "XiangHai_Sheet", "amount_low_vacuum_heat_supply", "低真空供热量", "GJ", d1, 100),
        ("GongRe", "供热公司", "GongRe_Sheet", "amount_low_temp_water_network_loss", "低温水网网损量", "GJ", d1, -10),

        # 2026-12-02（不等权，确保区间累计是分子累计÷分母累计）
        ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "amount_steam_supply", "供汽量", "吨", d2, 400),
        ("XiangHai", "香海热电厂", "XiangHai_Sheet", "amount_steam_supply", "供汽量", "吨", d2, 400),
        ("GongRe", "供热公司", "GongRe_Sheet", "amount_steam_network_loss", "汽网网损量", "吨", d2, 40),
        ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "amount_first_station_heat_supply", "首站供热量", "GJ", d2, 500),
        ("XiangHai", "香海热电厂", "XiangHai_Sheet", "amount_first_station_heat_supply", "首站供热量", "GJ", d2, 500),
        ("GongRe", "供热公司", "GongRe_Sheet", "amount_high_temp_water_network_loss", "高温水网网损量", "GJ", d2, 50),
        ("XiangHai", "香海热电厂", "XiangHai_Sheet", "amount_low_vacuum_heat_supply", "低真空供热量", "GJ", d2, 400),
        ("GongRe", "供热公司", "GongRe_Sheet", "amount_low_temp_water_network_loss", "低温水网网损量", "GJ", d2, 110),

        # 同期 2025-12-01（分母全为 0，验证返回 None 而非 0）
        ("GongRe", "供热公司", "GongRe_Sheet", "amount_steam_network_loss", "汽网网损量", "吨", p1, 30),
        ("GongRe", "供热公司", "GongRe_Sheet", "amount_high_temp_water_network_loss", "高温水网网损量", "GJ", p1, 20),
        ("GongRe", "供热公司", "GongRe_Sheet", "amount_low_temp_water_network_loss", "低温水网网损量", "GJ", p1, 5),

        # 同期 2025-12-02
        ("BeiHai", "北海热电厂", "BeiHai_co_generation_Sheet", "amount_steam_supply", "供汽量", "吨", p2, 100),
        ("XiangHai", "香海热电厂", "XiangHai_Sheet", "amount_steam_supply", "供汽量", "吨", p2, 100),
        ("GongRe", "供热公司", "GongRe_Sheet", "amount_steam_network_loss", "汽网网损量", "吨", p2, 50),
        ("BeiHai", "北海热电厂", "BeiHai_water_boiler_Sheet", "amount_first_station_heat_supply", "首站供热量", "GJ", p2, 250),
        ("XiangHai", "香海热电厂", "XiangHai_Sheet", "amount_first_station_heat_supply", "首站供热量", "GJ", p2, 250),
        ("GongRe", "供热公司", "GongRe_Sheet", "amount_high_temp_water_network_loss", "高温水网网损量", "GJ", p2, 100),
        ("XiangHai", "香海热电厂", "XiangHai_Sheet", "amount_low_vacuum_heat_supply", "低真空供热量", "GJ", p2, 200),
        ("GongRe", "供热公司", "GongRe_Sheet", "amount_low_temp_water_network_loss", "低温水网网损量", "GJ", p2, 20),
    ])

    engine = HeatingAnalysisEngine(session)
    _attach_base_agg_adapter(engine, session)
    rate_keys = (
        "rate_steam_network_loss",
        "rate_high_temp_water_network_loss",
        "rate_low_temp_water_network_loss",
    )

    # 1. 单日 2026-12-01：供热公司与主城区完全相等，分母含水炉首站供热量、排除天然气炉供汽量
    gr_day = engine.compute_analysis_rows("GongRe", rate_keys, d1, d1)
    zc_day = engine.compute_analysis_rows("ZhuChengQu", rate_keys, d1, d1)
    assert gr_day["rate_steam_network_loss"]["value_biz_date"] == 0.2
    assert gr_day["rate_high_temp_water_network_loss"]["value_biz_date"] == 0.2
    assert gr_day["rate_low_temp_water_network_loss"]["value_biz_date"] == -0.1
    assert gr_day["rate_steam_network_loss"]["value_peer_date"] is None
    for k in rate_keys:
        assert zc_day[k]["value_biz_date"] == gr_day[k]["value_biz_date"]
        assert zc_day[k]["value_peer_date"] is None
        assert zc_day[k]["unit"] == "%"
    assert legacy_full._scale_metric_value("rate_steam_network_loss", gr_day["rate_steam_network_loss"]["value_biz_date"]) == 20.0

    # 2. 期间累计 2026-12-01..2026-12-02：分子累计 ÷ 分母累计
    gr_sum = engine.compute_analysis_rows("GongRe", rate_keys, d1, d2, aggregate=True)
    zc_sum = engine.compute_analysis_rows("ZhuChengQu", rate_keys, d1, d2, aggregate=True)
    assert gr_sum["rate_steam_network_loss"]["value_biz_date"] == 0.08
    assert gr_sum["rate_steam_network_loss"]["value_peer_date"] == 0.4
    assert gr_sum["rate_high_temp_water_network_loss"]["value_biz_date"] == 0.1
    assert gr_sum["rate_high_temp_water_network_loss"]["value_peer_date"] == 0.24
    assert gr_sum["rate_low_temp_water_network_loss"]["value_biz_date"] == 0.2
    assert gr_sum["rate_low_temp_water_network_loss"]["value_peer_date"] == 0.125
    for k in rate_keys:
        assert zc_sum[k]["value_biz_date"] == gr_sum[k]["value_biz_date"]
        assert zc_sum[k]["value_peer_date"] == gr_sum[k]["value_peer_date"]

    # 3. 集团全口径、北海、香海不产出这三个网损率
    for other_unit in ("Group", "BeiHai", "XiangHai"):
        other_rows = engine.compute_analysis_rows(other_unit, rate_keys, d1, d1)
        assert other_rows == {}, f"Unexpected network loss rates for {other_unit}: {other_rows}"

    session.close()
