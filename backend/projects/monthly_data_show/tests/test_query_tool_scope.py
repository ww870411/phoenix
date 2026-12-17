# -*- coding: utf-8 -*-
"""
monthly_data_show 查询工具“含/不含北部三家单位”口径切换、全口径重聚与三项率值公式单元测试。
"""

from __future__ import annotations

from datetime import date, datetime
import unittest

from backend.projects.monthly_data_show.api import workspace


class QueryToolScopeAndFormulaTests(unittest.TestCase):
    def test_synthesize_full_scope_prefers_main_city_and_falls_back_to_detail_pool(self) -> None:
        dt = date(2025, 11, 1)
        op = datetime(2025, 12, 1, 8, 0, 0)
        raw_rows = [
            # 1) 售汽量仅主城区有，5家分厂无；必须从主城区+庄河+研究院聚合
            {"company": "主城区", "item": "售汽量", "unit": "吨", "value": 9550.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            {"company": "全口径", "item": "售汽量", "unit": "吨", "value": 99999.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            # 2) 锅炉设备容量仅底层分厂有，主城区无；必须回退底层留存7家
            {"company": "北海", "item": "锅炉设备容量", "unit": "兆瓦", "value": 577.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            {"company": "北海水炉", "item": "锅炉设备容量", "unit": "兆瓦", "value": 348.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            {"company": "香海", "item": "锅炉设备容量", "unit": "兆瓦", "value": 528.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            {"company": "主城区电锅炉", "item": "锅炉设备容量", "unit": "兆瓦", "value": 0.55, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            {"company": "庄河", "item": "锅炉设备容量", "unit": "兆瓦", "value": 14.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            {"company": "研究院", "item": "锅炉设备容量", "unit": "兆瓦", "value": 13.1888, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            {"company": "金州", "item": "锅炉设备容量", "unit": "兆瓦", "value": 414.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            # 3) 耗天然气量保留原全口径值
            {"company": "全口径", "item": "耗天然气量", "unit": "立方米", "value": 321.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            # 4) 主城区一次网电厂补水量从主城区::一次网电厂补水量映射
            {"company": "主城区", "item": "一次网电厂补水量", "unit": "吨", "value": 71944.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            # 5) 入厂煤低位发热量按入厂煤量加权平均
            {"company": "北海", "item": "入厂煤量", "unit": "吨", "value": 100.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            {"company": "北海", "item": "入厂煤低位发热量", "unit": "千焦/千克", "value": 18000.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            {"company": "香海", "item": "入厂煤量", "unit": "吨", "value": 300.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            {"company": "香海", "item": "入厂煤低位发热量", "unit": "千焦/千克", "value": 22000.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            # 6) 单厂专属内部项不应合成全口径
            {"company": "供热公司", "item": "各热力站耗热量", "unit": "吉焦", "value": 5000.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            # 7) 关联交易量(蒸汽)/(高温水)从股份本部映射至全口径
            {"company": "股份本部", "item": "关联交易量(蒸汽)", "unit": "吨", "value": 4415.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
            {"company": "股份本部", "item": "关联交易量(高温水)", "unit": "吉焦", "value": 14867.0, "date": dt, "period": "month", "type": "real", "report_month": dt, "operation_time": op},
        ]

        result = workspace._synthesize_full_scope_monthly_rows(
            raw_rows,
            target_base_items=[
                "售汽量",
                "锅炉设备容量",
                "耗天然气量",
                "主城区一次网电厂补水量",
                "入厂煤量",
                "入厂煤低位发热量",
                "各热力站耗热量",
                "关联交易量(蒸汽)",
                "关联交易量(高温水)",
            ],
            use_report_month_scope=False,
        )
        full_map = {r["item"]: r["value"] for r in result if r["company"] == "全口径"}
        full_unit_map = {r["item"]: r["unit"] for r in result if r["company"] == "全口径"}

        self.assertAlmostEqual(full_map["售汽量"], 9550.0)
        self.assertAlmostEqual(full_map["锅炉设备容量"], 1480.7388)
        self.assertAlmostEqual(full_map["耗天然气量"], 321.0)
        self.assertAlmostEqual(full_map["主城区一次网电厂补水量"], 71944.0)
        self.assertAlmostEqual(full_map["入厂煤低位发热量"], (100 * 18000 + 300 * 22000) / 400)
        self.assertNotIn("各热力站耗热量", full_map)
        self.assertAlmostEqual(full_map["关联交易量(蒸汽)"], 4415.0)
        self.assertEqual(full_unit_map["关联交易量(蒸汽)"], "吨")
        self.assertAlmostEqual(full_map["关联交易量(高温水)"], 14867.0)
        self.assertEqual(full_unit_map["关联交易量(高温水)"], "吉焦")

        # 含北部三家单位模式下同样映射关联交易量到全口径，但不重聚其他基础指标
        incl_rows, _comp, _cov = workspace._process_fetched_base_rows(
            raw_rows,
            companies_selected=["全口径"],
            fetch_items=["售汽量", "关联交易量(蒸汽)", "关联交易量(高温水)"],
            need_reaggregate_full=False,
            aggregate_companies=False,
            aggregate_months=False,
            use_report_month_scope=False,
        )
        incl_map = {r["item"]: r["value"] for r in incl_rows}
        self.assertAlmostEqual(incl_map["售汽量"], 99999.0)
        self.assertAlmostEqual(incl_map["关联交易量(蒸汽)"], 4415.0)
        self.assertAlmostEqual(incl_map["关联交易量(高温水)"], 14867.0)

    def test_aggregate_rows_across_months_stock_latest_and_coal_weighted(self) -> None:
        m1 = date(2025, 11, 1)
        m2 = date(2025, 12, 1)
        rows = [
            {"company": "全口径", "item": "供热量", "unit": "吉焦", "value": 100.0, "date": m1, "period": "month", "type": "real", "report_month": m1, "operation_time": None},
            {"company": "全口径", "item": "供热量", "unit": "吉焦", "value": 250.0, "date": m2, "period": "month", "type": "real", "report_month": m2, "operation_time": None},
            {"company": "全口径", "item": "期末供暖收费面积", "unit": "平方米", "value": 2500.0, "date": m1, "period": "month", "type": "real", "report_month": m1, "operation_time": None},
            {"company": "全口径", "item": "期末供暖收费面积", "unit": "平方米", "value": 2600.0, "date": m2, "period": "month", "type": "real", "report_month": m2, "operation_time": None},
            {"company": "全口径", "item": "入厂煤量", "unit": "吨", "value": 100.0, "date": m1, "period": "month", "type": "real", "report_month": m1, "operation_time": None},
            {"company": "全口径", "item": "入厂煤低位发热量", "unit": "千焦/千克", "value": 19000.0, "date": m1, "period": "month", "type": "real", "report_month": m1, "operation_time": None},
            {"company": "全口径", "item": "入厂煤量", "unit": "吨", "value": 300.0, "date": m2, "period": "month", "type": "real", "report_month": m2, "operation_time": None},
            {"company": "全口径", "item": "入厂煤低位发热量", "unit": "千焦/千克", "value": 21000.0, "date": m2, "period": "month", "type": "real", "report_month": m2, "operation_time": None},
        ]
        agg = workspace._aggregate_rows_across_months(rows, aggregate_months=True)
        agg_map = {r["item"]: r["value"] for r in agg}
        self.assertAlmostEqual(agg_map["供热量"], 350.0)
        self.assertAlmostEqual(agg_map["期末供暖收费面积"], 2600.0)
        self.assertAlmostEqual(agg_map["入厂煤低位发热量"], (100 * 19000 + 300 * 21000) / 400)

    def test_excel_aligned_calculated_formulas_for_full_scope_zhuanghe_and_main_city(self) -> None:
        companion_lookup = {
            "全口径": {
                "供热耗标煤量": 45000.0,
                "供热量": 1200000.0,
                "外购热量": 100000.0,
                "发电量": 6500.0,
                "供热厂用电量": 1500.0,
            },
            "主城区": {
                "供热耗标煤量": 40000.0,
                "供热量": 1000000.0,
            },
            "研究院": {"供热量": 3000.0, "耗水量": 600.0},
            "主城区电锅炉": {"供热量": 200.0, "耗水量": 10.0},
            "庄河": {"供热耗标煤量": 150.0, "供热量": 120000.0, "外购热量": 100000.0, "耗水量": 70000.0},
            "北海": {"供热量": 480000.0, "耗水量": 100000.0, "供汽量": 10000.0, "热网耗水量": 0.0, "供热耗标煤量": 18000.0, "耗标煤总量": 24000.0},
            "香海": {"供热量": 500000.0, "耗水量": 110000.0, "供汽量": 40000.0, "热网耗水量": 0.0, "供热耗标煤量": 20000.0, "耗标煤总量": 25000.0},
            "北海水炉": {"供热量": 170000.0, "耗水量": 2000.0},
            "供热公司": {"耗水量": 200000.0},
            "金州": {"供热量": 270000.0, "耗水量": 100000.0, "供汽量": 0.0, "热网耗水量": 50000.0, "供热耗标煤量": 10000.0, "耗标煤总量": 13000.0},
            "北方": {"供热量": 140000.0, "耗水量": 40000.0, "供汽量": 0.0, "热网耗水量": 25000.0, "供热耗标煤量": 5000.0, "耗标煤总量": 6000.0},
            "金普": {"供热量": 69000.0, "耗水量": 20000.0},
        }
        calc_items = ["供热标准煤耗率", "发电水耗率", "供热水耗率", "供热厂用电率"]

        # 1) 不含北部三家单位时的全口径
        res_excl = workspace._compute_calculated_two_pass(
            metric_values=companion_lookup["全口径"],
            selected_calc_items=calc_items,
            day_count=30,
            company_name="全口径",
            company_metrics_lookup=companion_lookup,
            north_three_scope="exclude",
        )
        expected_coal_rate = 45000.0 * 1000.0 / (1200000.0 - 3000.0 - 200.0 - 100000.0)
        bh_share = 18000.0 / 24000.0
        xh_share = 20000.0 / 25000.0
        expected_gen_water = ((100000.0 - 10000.0) * (1 - bh_share) + (110000.0 - 40000.0) * (1 - xh_share)) / 6500.0
        expected_heat_water = (
            ((100000.0 - 10000.0) * bh_share + 10000.0)
            + ((110000.0 - 40000.0) * xh_share + 40000.0)
            + 2000.0
            + 70000.0
            + 600.0
            + 10.0
        ) / 1200000.0
        self.assertAlmostEqual(res_excl["供热标准煤耗率"], expected_coal_rate, places=6)
        self.assertAlmostEqual(res_excl["发电水耗率"], expected_gen_water, places=6)
        self.assertAlmostEqual(res_excl["供热水耗率"], expected_heat_water, places=6)
        self.assertAlmostEqual(res_excl["供热厂用电率"], 1500.0 * 10000.0 / (480000.0 + 500000.0), places=6)

        # 2) 含北部三家单位时的全口径（额外纳入金州、北方、金普，仍不含供热公司）
        res_incl = workspace._compute_calculated_two_pass(
            metric_values=companion_lookup["全口径"],
            selected_calc_items=calc_items,
            day_count=30,
            company_name="全口径",
            company_metrics_lookup=companion_lookup,
            north_three_scope="include",
        )
        jz_share = 10000.0 / 13000.0
        bf_share = 5000.0 / 6000.0
        expected_gen_water_incl = (
            (100000.0 - 10000.0) * (1 - bh_share)
            + (110000.0 - 40000.0) * (1 - xh_share)
            + (100000.0 - 50000.0) * (1 - jz_share)
            + (40000.0 - 25000.0) * (1 - bf_share)
        ) / 6500.0
        expected_heat_water_incl = (
            ((100000.0 - 10000.0) * bh_share + 10000.0)
            + ((110000.0 - 40000.0) * xh_share + 40000.0)
            + ((100000.0 - 50000.0) * jz_share + 50000.0)
            + ((40000.0 - 25000.0) * bf_share + 25000.0)
            + 2000.0
            + 20000.0
            + 70000.0
            + 600.0
            + 10.0
        ) / 1200000.0
        self.assertAlmostEqual(res_incl["发电水耗率"], expected_gen_water_incl, places=6)
        self.assertAlmostEqual(res_incl["供热水耗率"], expected_heat_water_incl, places=6)
        self.assertAlmostEqual(
            res_incl["供热厂用电率"],
            1500.0 * 10000.0 / (480000.0 + 500000.0 + 270000.0 + 140000.0),
            places=6,
        )

        # 3) 庄河扣除外购热量；主城区保持原有公式不变
        res_zh = workspace._compute_calculated_two_pass(
            metric_values=companion_lookup["庄河"],
            selected_calc_items=["供热标准煤耗率"],
            day_count=30,
            company_name="庄河",
            company_metrics_lookup=companion_lookup,
            north_three_scope="exclude",
        )
        self.assertAlmostEqual(res_zh["供热标准煤耗率"], 150.0 * 1000.0 / (120000.0 - 100000.0), places=6)

        res_mc = workspace._compute_calculated_two_pass(
            metric_values=companion_lookup["主城区"],
            selected_calc_items=["供热标准煤耗率"],
            day_count=30,
            company_name="主城区",
            company_metrics_lookup=companion_lookup,
            north_three_scope="exclude",
        )
        self.assertAlmostEqual(res_mc["供热标准煤耗率"], 40000.0 * 1000.0 / 1000000.0, places=6)

    def test_single_month_window_expands_to_full_month_days_and_ai_payload_includes_scope(self) -> None:
        req = workspace.QueryRequest(
            date_from="2025-11-01",
            date_to="2025-11-01",
            periods=["month"],
            types=["real"],
            north_three_scope="exclude",
        )
        start_d, end_d = workspace._resolve_compare_window(req)
        self.assertEqual((start_d.isoformat(), end_d.isoformat()), ("2025-11-01", "2025-11-30"))
        self.assertEqual(workspace._resolve_day_count(req), 30)

        ai_payload = workspace._build_monthly_ai_payload(
            workspace.MonthlyAiReportStartPayload(
                current_window_label="2025-11-01 ~ 2025-11-30",
                north_three_scope="exclude",
            )
        )
        self.assertEqual(ai_payload["meta"]["north_three_scope"], "exclude")
        self.assertIn("不含北部三家单位", ai_payload["meta"]["unit_label"])


if __name__ == "__main__":
    unittest.main()
