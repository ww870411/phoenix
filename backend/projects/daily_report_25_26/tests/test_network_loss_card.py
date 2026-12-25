# -*- coding: utf-8 -*-
"""数据看板主城区近 7 日热网损耗（汽网 / 高温水网）服务与接口单元测试。"""

from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.projects.daily_report_25_26.api.dashboard import public_router
from backend.projects.daily_report_25_26.services.network_loss_service import get_network_loss_7d


class NetworkLossCardTests(TestCase):
    def test_get_network_loss_7d_weighted_period_average_and_null_safety(self):
        """验证 7 日每日明细、加权平均网损率（分子累计 ÷ 分母累计）及分母为 0 时的空值保护。"""
        end_d = date(2026, 12, 7)
        start_d = end_d - timedelta(days=6)
        module = "backend.projects.daily_report_25_26.services.network_loss_service"

        # 构造每日数据：前 6 天汽网分母 1000/网损 100（10%），第 7 天分母 4000/网损 1200（30%）
        # 简单算术平均 = (10*6 + 30)/7 = 12.86%，而加权平均 = 1800/10000 = 18.00%
        def fake_compute(unit, keys, s, e, **kwargs):
            self.assertEqual(unit, "ZhuChengQu")
            if s == e:
                if s == end_d:
                    return {
                        "amount_steam_network_loss": {"value_biz_date": 1200.0, "value_peer_date": 1000.0},
                        "amount_steam_supply": {"value_biz_date": 4000.0, "value_peer_date": 4000.0},
                        "rate_steam_network_loss": {"value_biz_date": 0.30, "value_peer_date": 0.25},
                        "amount_high_temp_water_network_loss": {"value_biz_date": 3000.0, "value_peer_date": 0.0},
                        "amount_first_station_heat_supply": {"value_biz_date": 30000.0, "value_peer_date": 0.0},
                        "rate_high_temp_water_network_loss": {"value_biz_date": 0.10, "value_peer_date": None},
                    }
                return {
                    "amount_steam_network_loss": {"value_biz_date": 100.0, "value_peer_date": 120.0},
                    "amount_steam_supply": {"value_biz_date": 1000.0, "value_peer_date": 1000.0},
                    "rate_steam_network_loss": {"value_biz_date": 0.10, "value_peer_date": 0.12},
                    "amount_high_temp_water_network_loss": {"value_biz_date": 1000.0, "value_peer_date": 1500.0},
                    "amount_first_station_heat_supply": {"value_biz_date": 20000.0, "value_peer_date": 20000.0},
                    "rate_high_temp_water_network_loss": {"value_biz_date": 0.05, "value_peer_date": 0.075},
                }
            # 区间累计
            self.assertEqual((s, e), (start_d, end_d))
            return {
                "amount_steam_network_loss": {"value_biz_date": 1800.0, "value_peer_date": 1720.0},
                "amount_steam_supply": {"value_biz_date": 10000.0, "value_peer_date": 10000.0},
                "rate_steam_network_loss": {"value_biz_date": 0.18, "value_peer_date": 0.172},
                "amount_high_temp_water_network_loss": {"value_biz_date": 9000.0, "value_peer_date": 9000.0},
                "amount_first_station_heat_supply": {"value_biz_date": 150000.0, "value_peer_date": 120000.0},
                "rate_high_temp_water_network_loss": {"value_biz_date": 0.06, "value_peer_date": 0.075},
            }

        mock_session = MagicMock()
        mock_session.__enter__.return_value = mock_session
        with patch(module + ".SessionLocal", return_value=mock_session), \
                patch(module + ".HeatingAnalysisEngine") as mock_engine:
            mock_engine.return_value.compute_analysis_rows.side_effect = fake_compute
            data = get_network_loss_7d(show_date="2026-12-07", days=7)

        self.assertTrue(data["ok"])
        self.assertEqual(data["days"], 7)
        self.assertEqual(data["date_range_label"], "12-01 ~ 12-07")
        self.assertEqual([it["key"] for it in data["items"]], ["steam", "high_temp"])

        steam = data["items"][0]
        self.assertEqual(len(steam["daily"]), 7)
        self.assertEqual(steam["daily"][-1]["rate"], 30.0)
        self.assertEqual(steam["summary"]["latest_rate_diff_pp"], 5.0)
        # 严格校验加权平均 18.00%，不是算术平均 12.86%
        self.assertEqual(steam["summary"]["period_rate"], 18.0)
        self.assertEqual(steam["summary"]["period_peer_rate"], 17.2)
        self.assertEqual(steam["summary"]["period_rate_diff_pp"], 0.8)
        self.assertAlmostEqual(steam["summary"]["period_daily_avg_loss"], round(1800.0 / 7.0, 2), places=2)

        high_temp = data["items"][1]
        self.assertIsNone(high_temp["daily"][-1]["peer_rate"])
        self.assertIsNone(high_temp["summary"]["latest_rate_diff_pp"])
        self.assertEqual(high_temp["summary"]["period_rate"], 6.0)
        self.assertEqual(high_temp["summary"]["period_rate_diff_pp"], -1.5)

    def test_dashboard_network_loss_7d_endpoint(self):
        """验证公开看板接口 /dashboard/network_loss_7d 正确透传参数并返回 200。"""
        app = FastAPI()
        app.include_router(public_router)
        client = TestClient(app)

        fake_payload = {"ok": True, "days": 7, "items": []}
        with patch(
            "backend.projects.daily_report_25_26.services.network_loss_service.get_network_loss_7d",
            return_value=fake_payload,
        ) as mock_fn:
            resp = client.get("/dashboard/network_loss_7d?show_date=2026-12-24&days=7")
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.json(), fake_payload)
            mock_fn.assert_called_once_with("daily_report_25_26", show_date="2026-12-24", days=7)
