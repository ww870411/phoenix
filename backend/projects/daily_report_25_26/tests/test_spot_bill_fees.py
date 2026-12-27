"""账单电费汇总回归：本地真实数据库验证，全部变更由外层事务回滚。"""
from datetime import date
from decimal import Decimal
import unittest
from unittest.mock import patch

from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.db.database_daily_report_25_26 import engine
from backend.projects.daily_report_25_26.api import spot_electricity as api


class BillFeeTests(unittest.TestCase):
    def setUp(self):
        self.connection = engine.connect()
        self.transaction = self.connection.begin()
        self.addCleanup(self.connection.close)
        self.addCleanup(self.transaction.rollback)
        self.day = date(2098, 5, 20)
        self.factory = lambda: Session(bind=self.connection, join_transaction_mode='create_savepoint')
        self.assertEqual(self.connection.execute(text('SELECT count(*) FROM public.spot_electricity_15min_data WHERE trade_date=:day'),
                                                {'day': self.day}).scalar(), 0, '测试日期已有业务数据，停止测试')
        records = []
        for point in range(1, 97):
            row = {'trade_date': self.day, 'point_index': point, 'time_label': f'{point // 4:02d}:{point % 4 * 15:02d}',
                   'bill_real_time_price': -10 if point % 2 else 20, 'real_time_price': 999}
            for plant, units in (('beihai', 3), ('xianghai', 4)):
                for n in range(1, units + 1):
                    row[f'{plant}_unit{n}_sales'] = 0 if n == 2 else n * (3 if point % 2 else 1)
                    row[f'{plant}_unit{n}_contract_quantity'] = Decimal(n) / 2
                    row[f'{plant}_unit{n}_contract_price'] = -30 if n == 3 else n * 10
            records.append(row)
        columns = list(records[0])
        self.connection.execute(text(f'INSERT INTO public.spot_electricity_15min_data ({",".join(columns)}) '
                                     f'VALUES ({",".join(":" + c for c in columns)})'), records)

    def summary(self, end='2098-05-20'):
        with patch.object(api, 'SessionLocal', self.factory):
            return api.get_spot_electricity_summary('2098-05-20', end, session=None)['data']

    def test_per_period_products_bill_price_and_stopped_unit_contract(self):
        result = self.summary()
        # 48个负价点的电量为正价点三倍，不能用日总电量乘平均价格替代逐点乘积。
        self.assertEqual(result['sum_beihai_spot_fee'], -1920)
        self.assertEqual(result['sum_xianghai_spot_fee'], -3840)
        # 停机的2号机组仍有20元合约差价；不减实时价，不乘0.25，不舍弃负值。
        self.assertEqual(result['sum_beihai_contract_fee'], -1920)
        self.assertEqual(result['sum_xianghai_contract_fee'], 5760)

        self.assertEqual(result['sum_beihai_revenue_fee'], -3840)
        self.assertEqual(result['sum_xianghai_revenue_fee'], 1920)
        self.assertEqual(result['avg_beihai_spot_price'], -2.5)
        self.assertEqual(result['avg_xianghai_spot_price'], -2.5)
        # 参考实时价为999，账单加权均价为-2.5，不使用账单均价作为比较基准。
        self.assertAlmostEqual(result['beihai_spot_price_diff_rate'], (-2.5 - 999) / 999 * 100)

    def test_missing_contract_or_bill_price_does_not_report_partial_total(self):
        self.connection.execute(text("UPDATE public.spot_electricity_15min_data SET beihai_unit1_contract_price=NULL WHERE trade_date=:day AND point_index=1"), {'day': self.day})
        result = self.summary()
        self.assertIsNone(result['sum_beihai_contract_fee'])
        self.assertIsNone(result['sum_beihai_revenue_fee'])
        self.assertEqual(result['sum_xianghai_contract_fee'], 5760)
        self.assertEqual(result['sum_beihai_spot_fee'], -1920)
        self.connection.execute(text("UPDATE public.spot_electricity_15min_data SET bill_real_time_price=NULL WHERE trade_date=:day AND point_index=1"), {'day': self.day})
        result = self.summary()
        self.assertIsNone(result['sum_beihai_spot_fee'])
        self.assertIsNone(result['avg_beihai_spot_price'])
        self.assertIsNone(result['beihai_spot_price_diff_rate'])
        self.assertIsNone(result['sum_xianghai_spot_fee'])
        self.assertIsNone(result['sum_xianghai_revenue_fee'])
        self.assertEqual(result['sum_xianghai_contract_fee'], 5760)

    def test_missing_period_or_day_is_incomplete(self):
        self.assertIsNone(self.summary('2098-05-21')['sum_beihai_spot_fee'])
        self.connection.execute(text('DELETE FROM public.spot_electricity_15min_data WHERE trade_date=:day AND point_index=96'), {'day': self.day})
        result = self.summary()
        for key in ('sum_beihai_spot_fee', 'sum_xianghai_spot_fee', 'sum_beihai_contract_fee', 'sum_xianghai_contract_fee'):
            self.assertIsNone(result[key], key)

    def test_complete_zero_values_are_zero(self):
        assignments = [f'{plant}_unit{n}_{field}=0' for plant, units in (('beihai', 3), ('xianghai', 4))
                       for n in range(1, units + 1) for field in ('sales', 'contract_quantity')]
        self.connection.execute(text(f'UPDATE public.spot_electricity_15min_data SET {",".join(assignments)} WHERE trade_date=:day'), {'day': self.day})
        result = self.summary()
        for key in ('sum_beihai_spot_fee', 'sum_xianghai_spot_fee', 'sum_beihai_contract_fee', 'sum_xianghai_contract_fee'):
            self.assertEqual(result[key], 0, key)
        self.assertIsNone(result['avg_beihai_spot_price'])
        self.assertIsNone(result['avg_xianghai_spot_price'])

    def test_zero_reference_price_keeps_weighted_average_without_rate(self):
        self.connection.execute(text('UPDATE public.spot_electricity_15min_data SET real_time_price=0 WHERE trade_date=:day'), {'day': self.day})
        result = self.summary()
        self.assertEqual(result['avg_beihai_spot_price'], -2.5)
        self.assertIsNone(result['beihai_spot_price_diff_rate'])
        self.assertIsNone(result['xianghai_spot_price_diff_rate'])

    def test_revenue_adds_unrounded_fees(self):
        assignments = [f'{plant}_unit{n}_{field}=0' for plant, units in (('beihai', 3), ('xianghai', 4))
                       for n in range(1, units + 1) for field in ('sales', 'contract_quantity')]
        self.connection.execute(text(f'UPDATE public.spot_electricity_15min_data SET {",".join(assignments)} WHERE trade_date=:day'), {'day': self.day})
        self.connection.execute(text('UPDATE public.spot_electricity_15min_data SET beihai_unit1_sales=1, bill_real_time_price=0.4, '
                                     'beihai_unit1_contract_quantity=1, beihai_unit1_contract_price=0.4 '
                                     'WHERE trade_date=:day AND point_index=1'), {'day': self.day})
        result = self.summary()
        self.assertEqual(result['sum_beihai_spot_fee'], 0.4)
        self.assertEqual(result['sum_beihai_contract_fee'], 0.4)
        self.assertEqual(result['sum_beihai_revenue_fee'], 0.8)

    def test_sales_availability_uses_metered_fields_and_keeps_zero(self):
        self.assertTrue(self.summary()['has_plant_sales_data'])
        assignments = [f'{plant}_unit{n}_sales=NULL' for plant, units in (('beihai', 3), ('xianghai', 4))
                       for n in range(1, units + 1)]
        self.connection.execute(text(f'UPDATE public.spot_electricity_15min_data SET {",".join(assignments)} WHERE trade_date=:day'), {'day': self.day})
        self.assertFalse(self.summary()['has_plant_sales_data'])
        self.connection.execute(text('UPDATE public.spot_electricity_15min_data SET beihai_unit1_sales=0 WHERE trade_date=:day AND point_index=1'), {'day': self.day})
        # 合约数据不代表上网电量存在；真实零值代表存在，即使其他机组暂缺。
        self.assertTrue(self.summary()['has_plant_sales_data'])

    def test_day_ahead_reference_fee_and_weighted_price(self):
        # 为奇数/偶数时段设置不同日前电价：奇数点(电量3倍)为100，偶数点为200
        self.connection.execute(text(
            "UPDATE public.spot_electricity_15min_data "
            "SET day_ahead_price = CASE WHEN point_index % 2 = 1 THEN 100 ELSE 200 END "
            "WHERE trade_date=:day"
        ), {'day': self.day})
        result = self.summary()
        # 北海每日总电量 = (1+0+3)*(3+1)*48 = 768；奇数点576*100 + 偶数点192*200 = 96000，加权均价=125，算术均值=150
        self.assertEqual(result['sum_beihai_da_spot_fee'], 96000)
        self.assertEqual(result['sum_xianghai_da_spot_fee'], 192000)
        # 较实时电价现货电费差额 = 日前测算现货电费 - 账单实时现货电费
        self.assertEqual(result['sum_beihai_da_spot_fee_diff'], 96000 - (-1920))
        self.assertEqual(result['sum_xianghai_da_spot_fee_diff'], 192000 - (-3840))
        # 合约差价电费保持不变，收入 = 日前测算现货电费 + 合约差价电费
        self.assertEqual(result['sum_beihai_da_revenue_fee'], 96000 - 1920)
        self.assertEqual(result['sum_xianghai_da_revenue_fee'], 192000 + 5760)
        self.assertEqual(result['avg_beihai_da_spot_price'], 125)
        self.assertEqual(result['avg_xianghai_da_spot_price'], 125)
        self.assertEqual(result['avg_beihai_da_spot_price_diff'], 125 - (-2.5))
        self.assertEqual(result['avg_xianghai_da_spot_price_diff'], 125 - (-2.5))
        self.assertAlmostEqual(result['beihai_da_spot_price_diff_rate'], (125 - 150) / 150 * 100)

        # 缺失任意一点日前电价时不返回部分求和
        self.connection.execute(text(
            "UPDATE public.spot_electricity_15min_data SET day_ahead_price=NULL WHERE trade_date=:day AND point_index=1"
        ), {'day': self.day})
        partial = self.summary()
        self.assertIsNone(partial['sum_beihai_da_spot_fee'])
        self.assertIsNone(partial['sum_beihai_da_spot_fee_diff'])
        self.assertIsNone(partial['sum_beihai_da_revenue_fee'])
        self.assertIsNone(partial['avg_beihai_da_spot_price'])
        self.assertIsNone(partial['avg_beihai_da_spot_price_diff'])
        self.assertIsNone(partial['beihai_da_spot_price_diff_rate'])
        # 实时账单计算不受日前电价缺失影响
        self.assertEqual(partial['sum_beihai_spot_fee'], -1920)

    def test_negative_price_counts_split_day_ahead_and_real_time(self):
        # point 1..30 仅日前为负；point 31..50 仅实时为负；point 51..60 日前与实时同时为负
        self.connection.execute(text(
            "UPDATE public.spot_electricity_15min_data "
            "SET day_ahead_price = CASE WHEN point_index <= 30 OR (point_index BETWEEN 51 AND 60) THEN -5 ELSE 100 END, "
            "    real_time_price = CASE WHEN point_index BETWEEN 31 AND 60 THEN -8 ELSE 100 END "
            "WHERE trade_date=:day"
        ), {'day': self.day})
        summary = self.summary()
        self.assertEqual(summary['day_ahead_negative_points'], 40)
        self.assertEqual(summary['real_time_negative_points'], 30)
        self.assertEqual(summary['negative_price_points'], 60)
        self.assertEqual(summary['day_ahead_negative_days'], 1)
        self.assertEqual(summary['real_time_negative_days'], 1)

        with patch.object(api, 'SessionLocal', self.factory):
            day_str = self.day.isoformat()
            daily = api.get_spot_electricity_daily_trends(day_str, day_str, session=None)['days'][0]
            monthly = api.get_spot_electricity_monthly_trends(day_str, day_str, session=None)['months'][0]
            periods = api.get_spot_electricity_period_trends(day_str, day_str, session=None)['periods']

        for agg in (daily, monthly):
            self.assertEqual(agg['day_ahead_negative_count'], 40)
            self.assertEqual(agg['real_time_negative_count'], 30)
            self.assertEqual(agg['negative_count'], 60)

        p1 = next(p for p in periods if p['point_index'] == 1)
        p31 = next(p for p in periods if p['point_index'] == 31)
        p55 = next(p for p in periods if p['point_index'] == 55)
        self.assertEqual((p1['day_ahead_negative_days_count'], p1['real_time_negative_days_count']), (1, 0))
        self.assertEqual((p31['day_ahead_negative_days_count'], p31['real_time_negative_days_count']), (0, 1))
        self.assertEqual((p55['day_ahead_negative_days_count'], p55['real_time_negative_days_count']), (1, 1))

    def test_capped_dates_switches_real_time_price_and_metrics(self):
        day_str = self.day.isoformat()
        with patch.object(api, 'SessionLocal', self.factory):
            summary = api.get_spot_electricity_summary(day_str, day_str, capped_dates=day_str, session=None)['data']
            pts_resp = api.get_spot_electricity_points(date=day_str, capped_dates=day_str, session=None)
            daily = api.get_spot_electricity_daily_trends(day_str, day_str, capped_dates=day_str, session=None)['days'][0]
            monthly = api.get_spot_electricity_monthly_trends(day_str, day_str, capped_dates=day_str, session=None)['months'][0]
            periods = api.get_spot_electricity_period_trends(day_str, day_str, capped_dates=day_str, session=None)['periods']

        # bill_real_time_price 奇偶点分别为 -10 与 20，算术均值为 5.0
        self.assertEqual(summary['capped_dates_applied'], [day_str])
        self.assertEqual(summary['avg_real_time_price'], 5.0)
        self.assertEqual(summary['real_time_negative_points'], 48)
        self.assertAlmostEqual(summary['beihai_spot_price_diff_rate'], (-2.5 - 5.0) / 5.0 * 100)

        p0 = pts_resp['items'][0]
        self.assertEqual(pts_resp['capped_dates_applied'], [day_str])
        self.assertEqual(p0['real_time_price'], -10)
        self.assertEqual(p0['raw_real_time_price'], 999)
        self.assertTrue(p0['is_price_capped'])

        self.assertEqual(daily['avg_real_time_price'], 5.0)
        self.assertEqual(daily['raw_avg_real_time_price'], 999.0)
        self.assertTrue(daily['is_price_capped'])

        self.assertEqual(monthly['capped_days_count'], 1)
        self.assertEqual(periods[0]['avg_real_time_price'], -10.0)

    def test_capped_dates_config_save_and_permission(self):
        import json
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from fastapi import HTTPException

        # 未登录返回 401
        with self.assertRaises(HTTPException) as ctx_401:
            api.save_spot_electricity_capped_dates(
                api.CappedDatesSavePayload(capped_dates=['2026-12-16']),
                request=None,
                session=None,
            )
        self.assertEqual(ctx_401.exception.status_code, 401)

        # 普通非管理员返回 403
        normal_session = SimpleNamespace(
            username='viewer',
            group='Viewer',
            is_global_admin=False,
            permissions=SimpleNamespace(actions=SimpleNamespace(can_access_admin_console=False)),
        )
        with self.assertRaises(HTTPException) as ctx_403:
            api.save_spot_electricity_capped_dates(
                api.CappedDatesSavePayload(capped_dates=['2026-12-16']),
                request=None,
                session=normal_session,
            )
        self.assertEqual(ctx_403.exception.status_code, 403)

        admin_session = SimpleNamespace(
            username='admin',
            group='Global_admin',
            is_global_admin=True,
            permissions=SimpleNamespace(actions=SimpleNamespace(can_access_admin_console=True)),
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_dir = Path(tmpdir)
            cfg_path = cfg_dir / 'project_settings.json'
            cfg_path.write_text(
                json.dumps({'schema_version': 1, 'spot_electricity': {'cron_time': '07:40'}}, ensure_ascii=False),
                encoding='utf-8',
            )
            with patch('backend.services.project_settings.get_project_config_dir', return_value=cfg_dir), \
                 patch.object(api, 'log_session_operation') as mock_log:
                res = api.save_spot_electricity_capped_dates(
                    api.CappedDatesSavePayload(capped_dates=['2026-12-18', '2026-12-16', '2026-12-16']),
                    request=None,
                    session=admin_session,
                )
                self.assertTrue(res['ok'])
                self.assertEqual(res['capped_dates'], ['2026-12-16', '2026-12-18'])
                self.assertEqual(api._load_saved_capped_dates(), ['2026-12-16', '2026-12-18'])
                saved_doc = json.loads(cfg_path.read_text(encoding='utf-8'))
                self.assertEqual(saved_doc['spot_electricity']['cron_time'], '07:40')
                self.assertEqual(saved_doc['spot_electricity']['capped_dates'], ['2026-12-16', '2026-12-18'])
                self.assertTrue(mock_log.called)

                # 保存空列表时必须保留空列表，不回退默认值
                res_empty = api.save_spot_electricity_capped_dates(
                    api.CappedDatesSavePayload(capped_dates=[]),
                    request=None,
                    session=admin_session,
                )
                self.assertEqual(res_empty['capped_dates'], [])
                self.assertEqual(api._load_saved_capped_dates(), [])

                # 非法日期返回 422
                with self.assertRaises(HTTPException) as ctx_422:
                    api.save_spot_electricity_capped_dates(
                        api.CappedDatesSavePayload(capped_dates=['2026-99-99']),
                        request=None,
                        session=admin_session,
                    )
                self.assertEqual(ctx_422.exception.status_code, 422)


if __name__ == '__main__':
    unittest.main()
