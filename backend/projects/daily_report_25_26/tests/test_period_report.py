"""周期边界、分析分支与接口权限回归；不写业务数据库。"""
from datetime import date, timedelta
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, call, patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from backend.services.auth_manager import get_current_session
from backend.projects.daily_report_25_26.api.period_report import router
import io
import zipfile
import openpyxl
from backend.projects.daily_report_25_26.services.period_report_export import (
    build_weekly_periods,
    compute_comparison_dates,
    compute_period_and_month_plans,
    generate_period_report_xlsx,
    map_weekly_peer_range,
)
from backend.projects.daily_report_25_26.services.period_report import validate_period, metric_story, report_value, build_period_report


class PeriodReportTests(TestCase):
    def test_export_daily_weather_preserves_dates_values_and_gaps(self):
        """自 11 月 1 日起至结束日期后 7 日，跨月、负温、零度、部分及整日缺测均按真实值导出，不受环比开关影响。"""
        module = 'backend.projects.daily_report_25_26.services.period_report_export'
        start, end = date(2026, 1, 31), date(2026, 2, 2)
        season_nov1, peer_nov1 = date(2025, 11, 1), date(2024, 11, 1)
        db = MagicMock()
        db.execute.return_value.mappings.return_value.all.return_value = []
        for include_prev in (False, True):
            with self.subTest(include_prev=include_prev), \
                    patch(module + '.HeatingAnalysisEngine') as analysis, \
                    patch(module + '.compute_period_and_month_plans', return_value=({}, {})), \
                    patch(module + '.compute_period_weather', return_value={}), \
                    patch(module + '.DailyDashboardEngine') as daily:
                analysis.return_value.compute_analysis_rows.return_value = {}
                daily.return_value.compute_temperature_data.side_effect = [[
                    {'date': date(2026, 2, 9), 'max_temp': 4.0, 'min_temp': -6.0, 'aver_temp': -0.5},
                    {'date': end, 'max_temp': 0.0, 'min_temp': None, 'aver_temp': -1.2345},
                    {'date': start, 'max_temp': 2.5, 'min_temp': -8.0, 'aver_temp': -3.25},
                    {'date': season_nov1, 'max_temp': 11.0, 'min_temp': 2.0, 'aver_temp': 6.5},
                ], [
                    {'date': date(2025, 2, 9), 'max_temp': 5.0, 'min_temp': -7.0, 'aver_temp': -1.5},
                    {'date': date(2025, 2, 2), 'max_temp': None, 'min_temp': -5.0, 'aver_temp': 0.0},
                    {'date': date(2025, 1, 31), 'max_temp': 1.5, 'min_temp': -9.0, 'aver_temp': -4.25},
                    {'date': peer_nov1, 'max_temp': 9.0, 'min_temp': 1.0, 'aver_temp': 5.0},
                ]]
                wb = openpyxl.load_workbook(generate_period_report_xlsx(db, start, end, include_prev))
                self.assertEqual(daily.return_value.compute_temperature_data.call_args_list, [
                    call(season_nov1, date(2026, 2, 9)), call(peer_nov1, date(2025, 2, 9))])
                ws = wb['每日气温明细']
                self.assertEqual(list(ws.values)[1], ('日期', '最高气温(℃)', '最低气温(℃)', '平均气温(℃)',
                                                    '同期日期', '同期最高气温(℃)', '同期最低气温(℃)', '同期平均气温(℃)'))
                rows = list(ws.values)[2:]
                expected_days = (date(2026, 2, 9) - season_nov1).days + 1
                self.assertEqual(len(rows), expected_days)
                self.assertEqual(rows[0][0].date(), season_nov1)
                self.assertEqual(rows[0][1:4], (11.0, 2.0, 6.5))
                self.assertEqual(rows[0][4].date(), peer_nov1)
                self.assertEqual(rows[0][5:], (9.0, 1.0, 5.0))
                self.assertIn('2025-11-01', ws['A1'].value)
                self.assertIn('结束日期后7日', ws['A1'].value)
                tail_rows = rows[-10:]
                self.assertEqual([r[0].date() for r in tail_rows], [start + timedelta(days=i) for i in range(10)])
                self.assertEqual([r[4].date() for r in tail_rows], [date(2025, 1, 31) + timedelta(days=i) for i in range(10)])
                self.assertEqual(tail_rows[-1][1:4], (4, -6, -0.5))
                self.assertEqual(tail_rows[-1][5:], (5, -7, -1.5))
                self.assertTrue(all(r[1:4] == (None, None, None) and r[5:] == (None, None, None) for r in tail_rows[3:9]))
                period_rows = tail_rows[:3]
                self.assertEqual([r[0].date() for r in period_rows], [start, date(2026, 2, 1), end])
                self.assertEqual([r[1:4] for r in period_rows], [(2.5, -8, -3.25), (None, None, None), (0, None, -1.2345)])
                self.assertEqual([r[4].date() for r in period_rows], [date(2025, 1, 31), date(2025, 2, 1), date(2025, 2, 2)])
                self.assertEqual([r[5:] for r in period_rows], [(1.5, -9, -4.25), (None, None, None), (None, -5, 0)])
                self.assertEqual(ws.freeze_panes, 'A3')
                self.assertEqual(ws['B5'].number_format, '0.00')
                self.assertEqual(ws['E5'].number_format, 'yyyy-mm-dd')

    def test_export_daily_weather_leap_day_peer_mapping(self):
        """闰日同期回退到去年 2 月 28 日，次日仍正确对齐 3 月 1 日（自 11 月 1 日起）。"""
        module = 'backend.projects.daily_report_25_26.services.period_report_export'
        db = MagicMock()
        db.execute.return_value.mappings.return_value.all.return_value = []
        with patch(module + '.HeatingAnalysisEngine') as analysis, \
                patch(module + '.compute_period_and_month_plans', return_value=({}, {})), \
                patch(module + '.compute_period_weather', return_value={}), \
                patch(module + '.DailyDashboardEngine') as daily:
            analysis.return_value.compute_analysis_rows.return_value = {}
            daily.return_value.compute_temperature_data.side_effect = [[], [
                {'date': date(2023, 2, 28), 'max_temp': 3, 'min_temp': -2, 'aver_temp': 0},
                {'date': date(2023, 3, 1), 'max_temp': 4, 'min_temp': -1, 'aver_temp': 1},
            ]]
            wb = openpyxl.load_workbook(generate_period_report_xlsx(db, date(2024, 2, 28), date(2024, 3, 1), False))
            rows = list(wb['每日气温明细'].values)[2:]
            self.assertEqual(len(rows), (date(2024, 3, 8) - date(2023, 11, 1)).days + 1)
            self.assertEqual(rows[0][0].date(), date(2023, 11, 1))
            tail_rows = rows[-10:]
            self.assertEqual(tail_rows[-1][0].date(), date(2024, 3, 8))
            self.assertEqual(tail_rows[-1][4].date(), date(2023, 3, 8))
            leap_rows = tail_rows[:3]
            self.assertEqual([r[4].date() for r in leap_rows], [date(2023, 2, 28), date(2023, 2, 28), date(2023, 3, 1)])
            self.assertEqual([r[5:] for r in leap_rows], [(3, -2, 0), (3, -2, 0), (4, -1, 1)])

    def test_missing_metrics_follow_user_zero_convention(self):
        for value in (None, '', float('nan'), float('inf')):
            self.assertEqual(report_value(value), 0)
        self.assertEqual(report_value(-12.5), -12.5)
        self.assertEqual(report_value(0), 0)

    def test_november_period_keeps_engine_peer_and_zero_fills_unknown(self):
        module = 'backend.projects.daily_report_25_26.services.period_report'
        def calculate(company, keys, start, end, **kwargs):
            self.assertEqual((start.month, start.day, end.month, end.day), (11, 1, 11, 4))
            return {'consumption_std_coal': {'value_biz_date': 400 if start.year == 2026 else 300}}
        with patch(module + '.HeatingAnalysisEngine') as engine, patch(module + '.get_monthly_coal_progress', return_value={'items': []}):
            engine.return_value.compute_analysis_rows.side_effect = calculate
            report = build_period_report(None, date(2026, 11, 1), date(2026, 11, 4), False)
        coal = next(p for p in report['pages'] if p['key'] == 'consumption_std_coal')
        self.assertEqual((coal['rows'][0]['curr'], coal['rows'][0]['sync'], coal['rows'][0]['delta']), (400, 300, 100))
        gas = next(p for p in report['pages'] if p['key'] == 'consumption_natural_gas')
        self.assertEqual((gas['rows'][0]['curr'], gas['rows'][0]['sync']), (0, 0))

    def test_period_bounds(self):
        validate_period(date(2026, 1, 16), date(2026, 1, 24))
        validate_period(date(2026, 1, 31), date(2026, 2, 2))
        for start, end in [(date(2026, 2, 1), date(2026, 1, 1)),
                           (date(2026, 9, 30), date(2026, 10, 1))]:
            with self.assertRaises(ValueError):
                validate_period(start, end)

    def test_negative_profit_and_missing(self):
        rows = [{'name': '集团', 'curr': 10, 'sync': -2, 'prev': None},
                {'name': '甲', 'curr': None, 'sync': 0, 'prev': None}]
        story = ' '.join(metric_story('边际利润', rows, '万元', False))
        self.assertIn('由亏转盈', story)
        self.assertNotIn('%', story)
        self.assertNotIn('较上期', story)
        self.assertNotIn('部分单位本期缺少完整依据', story)

    def test_offsetting_changes_do_not_create_contribution_percentage(self):
        rows = [{'name': '集团', 'curr': 100, 'sync': 99, 'prev': 100},
                {'name': '甲', 'curr': 200, 'sync': 100, 'prev': 200},
                {'name': '乙', 'curr': 0, 'sync': 99, 'prev': 0}]
        story = ' '.join(metric_story('标煤耗量', rows, '吨', True))
        self.assertIn('甲', story)
        self.assertNotIn('占集团增量', story)

    def test_permission_and_bad_dates_before_database(self):
        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)
        with patch('backend.projects.daily_report_25_26.api.period_report.SessionLocal') as session:
            for group in ('Group_viewer', 'unit_admin', 'admin', 'global_admin', 'Global_admin ', ''):
                app.dependency_overrides[get_current_session] = lambda group=group: SimpleNamespace(group=group)
                self.assertEqual(client.get('/period-report').status_code, 403)
                self.assertEqual(client.get('/period-report?start=2026-11-01&end=2026-11-04').status_code, 403)
            session.assert_not_called()

        for admin_group in ('Global_admin', 'Group_admin'):
            app.dependency_overrides[get_current_session] = lambda group=admin_group: SimpleNamespace(group=group)
            with patch('backend.projects.daily_report_25_26.api.period_report.SessionLocal') as session:
                session.return_value.__enter__.return_value.execute.return_value.scalars.return_value.all.return_value = []
                self.assertEqual(client.get('/period-report').status_code, 200)
                session.reset_mock()
                self.assertEqual(client.get('/period-report?start=2026-01-01').status_code, 422)
                self.assertEqual(client.get('/period-report?start=2026-02-01&end=2026-01-01').status_code, 422)
                session.assert_not_called()

    def test_files_management_endpoints(self):
        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)

        # 1. 权限拦截测试
        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Group_viewer')
        self.assertEqual(client.get('/period-report/files').status_code, 403)
        self.assertEqual(client.post('/period-report/files/save', json={'filename': 'a.html', 'content': 'x'}).status_code, 403)

        # 1.1 Group_admin 也具备材料空间访问权限
        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Group_admin')
        res_group_admin = client.get('/period-report/files')
        self.assertEqual(res_group_admin.status_code, 200)

        # 2. Global_admin 正常列出文件
        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Global_admin')
        res = client.get('/period-report/files')
        self.assertEqual(res.status_code, 200)
        items = res.json().get('items', [])
        # 至少存在之前创建的模板文件或材料文件
        self.assertTrue(any(it['name'].endswith('.html') for it in items))

        # 3. 保存新 HTML 文件
        test_filename = '2026-03-01_2026-03-07_test_report.html'
        test_content = '<!DOCTYPE html><html><body><h1>测试运行汇报</h1></body></html>'
        save_res = client.post('/period-report/files/save', json={'filename': test_filename, 'content': test_content})
        self.assertEqual(save_res.status_code, 200)
        self.assertEqual(save_res.json()['name'], test_filename)
        self.assertIn('created_at', save_res.json())
        self.assertIn('updated_at', save_res.json())

        # 4. 获取文件内容
        content_res = client.get(f'/period-report/files/content?path={test_filename}')
        self.assertEqual(content_res.status_code, 200)
        self.assertEqual(content_res.json()['content'], test_content)

        # 5. 重命名文件测试
        # 5.1 尝试重命名模板文件被 403 拦截
        tpl_rename = client.post('/period-report/files/rename', json={
            'path': '工作流/1.html模板与使用说明/模版引擎.html',
            'new_name': 'hacked.html'
        })
        self.assertEqual(tpl_rename.status_code, 403)

        # 5.2 正常重命名并验证自动补全/保持原扩展名
        renamed_target = '2026-03-01_2026-03-07_renamed_report'
        rename_res = client.post('/period-report/files/rename', json={
            'path': test_filename,
            'new_name': renamed_target
        })
        self.assertEqual(rename_res.status_code, 200)
        renamed_info = rename_res.json()
        self.assertEqual(renamed_info['name'], f'{renamed_target}.html')
        self.assertEqual(renamed_info['rel_path'], f'{renamed_target}.html')

        # 5.3 尝试重命名为已存在文件返回 400
        conflict_res = client.post('/period-report/files/rename', json={
            'path': f'{renamed_target}.html',
            'new_name': f'{renamed_target}.html'
        })
        # 相同名称视为未改变直接成功返回
        self.assertEqual(conflict_res.status_code, 200)

        # 6. 下载重命名后的文件
        down_res = client.get(f'/period-report/files/download?path={renamed_target}.html')
        self.assertEqual(down_res.status_code, 200)
        self.assertIn('测试运行汇报', down_res.text)

        # 7. 安全防穿越校验
        bad_path_res = client.get('/period-report/files/content?path=../../../../main.py')
        self.assertEqual(bad_path_res.status_code, 400)

        # 8. 模板保护校验（禁止通过材料空间接口删除工作流核心模板）
        del_tpl_res = client.delete('/period-report/files?path=工作流/1.html模板与使用说明/模版引擎.html')
        self.assertEqual(del_tpl_res.status_code, 403)

        # 9. 删除重命名后的文件
        del_res = client.delete(f'/period-report/files?path={renamed_target}.html')
        self.assertEqual(del_res.status_code, 200)

        # 10. 删除后再次读取返回 404
        self.assertEqual(client.get(f'/period-report/files/content?path={renamed_target}.html').status_code, 404)

    def test_comparison_dates_logic(self):
        # 1. 整月测试：3月份（31天）-> 上期为2月份（28天）
        full_res = compute_comparison_dates(date(2026, 3, 1), date(2026, 3, 31), True)
        self.assertTrue(full_res["is_full_month"])
        self.assertEqual(full_res["days_count"], 31)
        self.assertEqual(full_res["prev_start"], date(2026, 2, 1))
        self.assertEqual(full_res["prev_end"], date(2026, 2, 28))

        # 2. 非整月测试：1月16日~1月24日（9天）-> 上期向前等长追溯9天
        non_full_res = compute_comparison_dates(date(2026, 1, 16), date(2026, 1, 24), True)
        self.assertFalse(non_full_res["is_full_month"])
        self.assertEqual(non_full_res["days_count"], 9)
        self.assertEqual(non_full_res["prev_start"], date(2026, 1, 7))
        self.assertEqual(non_full_res["prev_end"], date(2026, 1, 15))

    def test_export_xlsx_endpoints_and_space_save(self):
        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)
        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Global_admin')

        # 1. 流式下载测试
        res = client.get('/period-report/export-xlsx?start=2026-01-16&end=2026-01-24&include_prev=true')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers["content-type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        wb = openpyxl.load_workbook(io.BytesIO(res.content))
        self.assertEqual(
            wb.sheetnames,
            [
                '指标对标全景总表', '设备运行与开停机', '电力现货电价走势', '调度日志与抢修记录',
                '每日气温明细', '当月累计与月计划对标', '历周精选指标趋势', '每日分主体指标宽表', '电力现货电厂分析',
            ],
        )

        # 2. 一键保存至材料仓库空间测试
        save_res = client.get('/period-report/export-xlsx?start=2026-01-16&end=2026-01-24&include_prev=true&save_to_space=true&filename=test_export.xlsx')
        self.assertEqual(save_res.status_code, 200)
        save_json = save_res.json()
        self.assertTrue(save_json["ok"])
        self.assertEqual(save_json["file"]["kind"], "excel")

        # 3. 在文件列表中验证扫描出 excel 类型
        files_res = client.get('/period-report/files')
        self.assertEqual(files_res.status_code, 200)
        items = files_res.json().get("items", [])
        excel_item = next((it for it in items if it["name"] == "test_export.xlsx"), None)
        self.assertIsNotNone(excel_item)
        self.assertEqual(excel_item["kind"], "excel")

        # 4. 下载该 excel 文件
        down_res = client.get('/period-report/files/download?path=test_export.xlsx')
        self.assertEqual(down_res.status_code, 200)
        self.assertEqual(down_res.headers["content-type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        saved_wb = openpyxl.load_workbook(io.BytesIO(down_res.content))
        self.assertEqual(list(saved_wb['每日气温明细'].values), list(wb['每日气温明细'].values))

        # 5. 清理测试文件
        del_res = client.delete('/period-report/files?path=test_export.xlsx')
        self.assertEqual(del_res.status_code, 200)

    def test_export_monthly_cumulative_comparison_single_and_cross_month(self):
        """验证单月区间(11.22~11.28)与跨月区间(11.29~12.05)的当月累计完成值与月度计划对标统计。"""
        module = 'backend.projects.daily_report_25_26.services.period_report_export'
        db = MagicMock()
        db.execute.return_value.mappings.return_value.all.return_value = []

        def fake_analysis(company, keys, s, e, **kwargs):
            # 区分期间与月初累计（如 11.1~11.28 与 11.22~11.28）
            if s == date(2026, 11, 1) and e == date(2026, 11, 28):
                val = 1999288.65 if company == 'Group' else 100000.0
                peer = 1641451.79 if company == 'Group' else 80000.0
                return {
                    'amount_heat_supply': {'value_biz_date': val, 'value_peer_date': peer},
                    'rate_heat_per_10k_m2': {'value_biz_date': 420.33, 'value_peer_date': 345.73},
                }
            if s == date(2026, 11, 1) and e == date(2026, 11, 30):
                return {'amount_heat_supply': {'value_biz_date': 2100000.0, 'value_peer_date': 1800000.0}}
            if s == date(2026, 12, 1) and e == date(2026, 12, 5):
                return {'amount_heat_supply': {'value_biz_date': 400000.0, 'value_peer_date': 350000.0}}
            return {
                'amount_heat_supply': {'value_biz_date': 584547.59, 'value_peer_date': 501685.7},
                'rate_heat_per_10k_m2': {'value_biz_date': 120.96, 'value_peer_date': 102.28},
            }

        def fake_plans(_db, s, e, **kwargs):
            if s.month == 11 and e.month == 11:
                m_plan = {
                    ('Group', 'amount_heat_supply'): 1725699.24,
                    ('Group', 'rate_heat_per_10k_m2'): 325.10,
                    ('BeiHai', 'amount_heat_supply'): 655335.60,
                }
                p_plan = {
                    ('Group', 'amount_heat_supply'): 402663.16,
                    ('Group', 'rate_heat_per_10k_m2'): 325.10,
                }
                return m_plan, p_plan
            if s.month == 12 and e.month == 12:
                return {('Group', 'amount_heat_supply'): 2000000.0}, {('Group', 'amount_heat_supply'): 322580.65}
            return {('Group', 'amount_heat_supply'): 3725699.24}, {('Group', 'amount_heat_supply'): 437627.27}

        with patch(module + '.HeatingAnalysisEngine') as analysis, \
                patch(module + '.compute_period_and_month_plans', side_effect=fake_plans), \
                patch(module + '.compute_period_weather', return_value={'avgTemp': 2.5, 'peerAvgTemp': 3.5, 'yoyDiff': -1.0}), \
                patch(module + '.DailyDashboardEngine') as daily:
            analysis.return_value.compute_analysis_rows.side_effect = fake_analysis
            daily.return_value.compute_temperature_data.return_value = []

            # 1. 单月：2026-11-22 ~ 2026-11-28 -> 当月累计 2026-11-01 ~ 2026-11-28
            wb1 = openpyxl.load_workbook(generate_period_report_xlsx(db, date(2026, 11, 22), date(2026, 11, 28), False))
            ws1 = wb1['指标对标全景总表']
            self.assertIn('当月累计(2026-11): 2026-11-01 ~ 2026-11-28 (28/30天, 时间进度93.3%)', ws1['A1'].value)
            headers1 = list(ws1.values)[1]
            self.assertEqual(headers1[7:10], ('同期实际值', '同比增减', '同比增幅'))
            self.assertEqual(headers1[10:13], ('期间计划分解测算', '期间计划完成率', '期间计划进度偏差'))
            self.assertEqual(headers1[13:17], ('月度计划值', '当月累计实际值', '月计划完成率', '月计划偏差'))

            # 校验 Group 供热量行（has_prev=False 时月计划组位于列索引 13..16）
            rows1 = list(ws1.values)[2:]
            grp_heat = next(r for r in rows1 if r[0] == 'Group' and r[3] == 'amount_heat_supply')
            self.assertAlmostEqual(grp_heat[6], 584547.59, places=2)
            self.assertAlmostEqual(grp_heat[13], 1725699.24, places=2)
            self.assertAlmostEqual(grp_heat[14], 1999288.65, places=2)
            self.assertAlmostEqual(grp_heat[15], round(1999288.65 / 1725699.24, 4), places=4)
            self.assertAlmostEqual(grp_heat[16], round(1999288.65 - 1725699.24, 2), places=2)

            # 校验 Group 供暖热单耗行（累计单耗 vs 月度单耗计划）
            grp_rate = next(r for r in rows1 if r[0] == 'Group' and r[3] == 'rate_heat_per_10k_m2')
            self.assertAlmostEqual(grp_rate[6], 120.96, places=2)
            self.assertAlmostEqual(grp_rate[13], 325.10, places=2)
            self.assertAlmostEqual(grp_rate[14], 420.33, places=2)
            self.assertAlmostEqual(grp_rate[15], round(420.33 / 325.10, 4), places=4)

            # 校验 Sheet 6 当月累计与月计划对标
            ws6 = wb1['当月累计与月计划对标']
            rows6 = list(ws6.values)[2:]
            grp_heat6 = next(r for r in rows6 if r[0] == '2026-11' and r[5] == 'Group' and r[8] == 'amount_heat_supply')
            self.assertEqual(grp_heat6[1], '2026-11-01 ~ 2026-11-28')
            self.assertEqual((grp_heat6[2], grp_heat6[3]), (28, 30))
            self.assertAlmostEqual(grp_heat6[4], round(28 / 30, 4), places=4)
            self.assertAlmostEqual(grp_heat6[11], 1999288.65, places=2)
            self.assertAlmostEqual(grp_heat6[12], 1725699.24, places=2)
            self.assertAlmostEqual(grp_heat6[16], 1641451.79, places=2)
            self.assertAlmostEqual(grp_heat6[17], round(1999288.65 - 1641451.79, 4), places=2)
            # 校验其它口径（如北海热电）也列出 11.1~11.28 累计值
            bh_heat6 = next(r for r in rows6 if r[0] == '2026-11' and r[5] == 'BeiHai' and r[8] == 'amount_heat_supply')
            self.assertAlmostEqual(bh_heat6[11], 100000.0, places=2)
            self.assertAlmostEqual(bh_heat6[12], 655335.60, places=2)

            # 2. 跨月：2026-11-29 ~ 2026-12-05 -> Sheet 1 按结束月(2026-12)，Sheet 6 覆盖 2026-11 与 2026-12 两月
            wb2 = openpyxl.load_workbook(generate_period_report_xlsx(db, date(2026, 11, 29), date(2026, 12, 5), False))
            ws2_1 = wb2['指标对标全景总表']
            self.assertIn('当月累计(2026-12): 2026-12-01 ~ 2026-12-05', ws2_1['A1'].value)
            dec_row1 = next(r for r in list(ws2_1.values)[2:] if r[0] == 'Group' and r[3] == 'amount_heat_supply')
            self.assertAlmostEqual(dec_row1[13], 2000000.0, places=2)
            self.assertAlmostEqual(dec_row1[14], 400000.0, places=2)
            self.assertAlmostEqual(dec_row1[15], 0.2, places=4)

            rows2_6 = list(wb2['当月累计与月计划对标'].values)[2:]
            nov_row6 = next(r for r in rows2_6 if r[0] == '2026-11' and r[5] == 'Group' and r[8] == 'amount_heat_supply')
            dec_row6 = next(r for r in rows2_6 if r[0] == '2026-12' and r[5] == 'Group' and r[8] == 'amount_heat_supply')
            self.assertEqual(nov_row6[1], '2026-11-01 ~ 2026-11-30')
            self.assertAlmostEqual(nov_row6[11], 2100000.0, places=2)
            self.assertEqual(dec_row6[1], '2026-12-01 ~ 2026-12-05')
            self.assertAlmostEqual(dec_row6[11], 400000.0, places=2)

    def test_workflow_management_endpoints(self):
        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)

        # 1. 权限拦截测试（仅限 Global_admin，拦截 Group_viewer 与 Group_admin）
        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Group_viewer')
        self.assertEqual(client.get('/period-report/workflow/files').status_code, 403)
        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Group_admin')
        self.assertEqual(client.get('/period-report/workflow/files').status_code, 403)

        # 2. Global_admin 正常读取工作流根目录（含子目录与文件）
        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Global_admin')
        res = client.get('/period-report/workflow/files')
        self.assertEqual(res.status_code, 200)
        data = res.json()
        items = data.get('items', [])
        breadcrumbs = data.get('breadcrumbs', [])
        directories = data.get('directories', [])
        files = data.get('files', [])

        self.assertEqual(len(breadcrumbs), 1)
        self.assertEqual(breadcrumbs[0]['path'], '')
        # 验证根目录下直接包含子目录 1.html模板与使用说明
        self.assertTrue(any(d['name'] == '1.html模板与使用说明' and d['is_dir'] for d in directories))
        # 验证根目录下直接包含直接文件 工作流概述.md
        self.assertTrue(any(f['name'] == '工作流概述.md' and not f['is_dir'] for f in files))

        # 2.1 进入子目录 1.html模板与使用说明 查看
        sub_res = client.get('/period-report/workflow/files?folder=1.html%E6%A8%A1%E6%9D%BF%E4%B8%8E%E4%BD%BF%E7%94%A8%E8%AF%B4%E6%98%8E')
        self.assertEqual(sub_res.status_code, 200)
        sub_data = sub_res.json()
        self.assertEqual(len(sub_data.get('breadcrumbs', [])), 2)
        sub_files = sub_data.get('files', [])
        self.assertTrue(any('模版引擎.html' in f['name'] for f in sub_files))

        # 3. 读取工作流 Markdown 内容
        content_res = client.get("/period-report/workflow/files/content?path=工作流概述.md")
        self.assertEqual(content_res.status_code, 200)
        content_json = content_res.json()
        self.assertEqual(content_json['kind'], 'markdown')
        self.assertTrue(len(content_json['content']) > 0)

        # 4. 安全防穿越拦截
        bad_res = client.get('/period-report/workflow/files/content?path=../../../../main.py')
        self.assertEqual(bad_res.status_code, 400)

        # 5. 在子目录下创建测试文件夹
        folder_create_res = client.post('/period-report/workflow/folders/create', json={
            'parent_folder': '',
            'folder_name': 'test_temp_subfolder'
        })
        self.assertEqual(folder_create_res.status_code, 200)
        self.assertTrue(folder_create_res.json()['ok'])

        # 6. 上传测试文件到该测试文件夹
        test_file_content = b'# Test Workflow Doc\nHello Workflow.'
        upload_res = client.post(
            '/period-report/workflow/files/upload?folder=test_temp_subfolder',
            files={'file': ('temp_test_doc.md', test_file_content, 'text/markdown')}
        )
        self.assertEqual(upload_res.status_code, 200)
        uploaded = upload_res.json()
        self.assertEqual(uploaded['name'], 'temp_test_doc.md')

        # 7. 重命名测试文件
        rename_res = client.post('/period-report/workflow/files/rename', json={
            'path': uploaded['rel_path'],
            'new_name': 'renamed_test_doc'
        })
        self.assertEqual(rename_res.status_code, 200)
        renamed = rename_res.json()
        self.assertEqual(renamed['name'], 'renamed_test_doc.md')

        # 8. 下载测试文件
        down_res = client.get(f"/period-report/workflow/files/download?path={renamed['rel_path']}")
        self.assertEqual(down_res.status_code, 200)
        self.assertIn('Test Workflow Doc', down_res.text)

        # 9. 删除测试目录（递归清理）
        del_res = client.delete("/period-report/workflow/files?path=test_temp_subfolder")
        self.assertEqual(del_res.status_code, 200)

        # 10. 一键全量打包下载工作流（ZIP 格式）
        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Group_viewer')
        self.assertEqual(client.get('/period-report/workflow/archive').status_code, 403)

        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Global_admin')
        archive_res = client.get('/period-report/workflow/archive')
        self.assertEqual(archive_res.status_code, 200)
        self.assertEqual(archive_res.headers['content-type'], 'application/zip')
        self.assertIn('Content-Disposition', archive_res.headers)

        # 验证解压全量包中的文件
        with zipfile.ZipFile(io.BytesIO(archive_res.content)) as zf:
            namelist = zf.namelist()
            self.assertTrue(any('工作流概述.md' in n for n in namelist))
            self.assertTrue(any('模版引擎.html' in n or '模板引擎说明.md' in n for n in namelist))

        # 11. 一键打包下载指定子目录
        sub_archive_res = client.get('/period-report/workflow/archive?folder=1.html%E6%A8%A1%E6%9D%BF%E4%B8%8E%E4%BD%BF%E7%94%A8%E8%AF%B4%E6%98%8E')
        self.assertEqual(sub_archive_res.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(sub_archive_res.content)) as zf_sub:
            sub_namelist = zf_sub.namelist()
            # 应该包含子目录内部的模板或说明，但不应包含工作流根目录下的工作流概述.md
            self.assertTrue(any('模版引擎.html' in n or '模板引擎说明.md' in n for n in sub_namelist))
            self.assertFalse(any('工作流概述.md' in n for n in sub_namelist))

    def test_display_config_and_space_transfer(self):
        """测试页面默认展示设定与空间文件夹/跨空间文件传输能力。"""
        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)

        from backend.projects.daily_report_25_26.services.period_report_files import STORAGE_DIR
        test_html = STORAGE_DIR / 'test_sample_report.html'
        test_html.write_text('<!DOCTYPE html><html><body>Test Report</body></html>', encoding='utf-8')

        # 1. 默认配置读取
        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Group_admin', username='group_user')
        res_cfg = client.get('/period-report/display-config')
        self.assertEqual(res_cfg.status_code, 200)
        self.assertIn('mode', res_cfg.json())

        # 2. 权限拦截：Group_admin 禁止修改默认展示
        res_deny = client.post('/period-report/display-config', json={'mode': 'custom_html', 'target_file': 'test_sample_report.html'})
        self.assertEqual(res_deny.status_code, 403)

        # 3. Global_admin 设定与校验
        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Global_admin', username='super_admin')
        # 非法模式
        self.assertEqual(client.post('/period-report/display-config', json={'mode': 'invalid_mode'}).status_code, 400)
        # 不存在的文件
        self.assertEqual(client.post('/period-report/display-config', json={'mode': 'custom_html', 'target_file': 'not_exist_file.html'}).status_code, 404)

        # 正常设定为 custom_html
        set_res = client.post('/period-report/display-config', json={'mode': 'custom_html', 'target_file': 'test_sample_report.html'})
        self.assertEqual(set_res.status_code, 200)
        self.assertEqual(set_res.json()['mode'], 'custom_html')
        self.assertEqual(set_res.json()['target_file'], 'test_sample_report.html')

        # 还原为 generated
        revert_res = client.post('/period-report/display-config', json={'mode': 'generated', 'target_file': ''})
        self.assertEqual(revert_res.status_code, 200)
        self.assertEqual(revert_res.json()['mode'], 'generated')

        # 4. 获取空间文件夹列表
        # Group_admin 读取 material
        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Group_admin')
        mat_folders = client.get('/period-report/folders?space=material')
        self.assertEqual(mat_folders.status_code, 200)
        self.assertTrue(any(f['path'] == '' for f in mat_folders.json()['folders']))

        # Group_admin 读取 workflow 被拦截
        self.assertEqual(client.get('/period-report/folders?space=workflow').status_code, 403)

        # Global_admin 读取 workflow
        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Global_admin')
        wf_folders = client.get('/period-report/folders?space=workflow')
        self.assertEqual(wf_folders.status_code, 200)
        self.assertTrue(any(f['path'] == '1.html模板与使用说明' for f in wf_folders.json()['folders']))

        # 5. 在材料空间创建测试子文件夹
        create_folder_res = client.post('/period-report/folders/create-in-space', json={
            'space': 'material',
            'parent_folder': '',
            'folder_name': 'test_material_folder'
        })
        self.assertEqual(create_folder_res.status_code, 200)

        # 6. 跨空间复制：将材料空间已有的 test_sample_report.html 复制到工作流根目录
        copy_res = client.post('/period-report/files/transfer', json={
            'source_space': 'material',
            'source_path': 'test_sample_report.html',
            'target_space': 'workflow',
            'target_folder': '',
            'action': 'copy',
            'overwrite': True
        })
        self.assertEqual(copy_res.status_code, 200)
        copied_name = copy_res.json()['target_name']
        self.assertTrue(copied_name.startswith('test_sample_report'))

        # 7. 工作流空间内移动：将刚刚复制的文件移动到 1.html模板与使用说明
        move_res = client.post('/period-report/files/transfer', json={
            'source_space': 'workflow',
            'source_path': copied_name,
            'target_space': 'workflow',
            'target_folder': '1.html模板与使用说明',
            'action': 'move',
            'overwrite': True
        })
        self.assertEqual(move_res.status_code, 200)
        moved_rel = move_res.json()['target_rel_path']

        # 8. 清理工作流测试文件与材料空间测试文件夹及测试文件
        client.delete(f'/period-report/workflow/files?path={moved_rel}')
        if test_html.exists():
            test_html.unlink()
        test_dir_to_clean = STORAGE_DIR / 'test_material_folder'
        if test_dir_to_clean.exists():
            test_dir_to_clean.rmdir()

        # 12. 非法路径穿越打包测试
        bad_archive = client.get('/period-report/workflow/archive?folder=../../')
        self.assertEqual(bad_archive.status_code, 400)

    def test_image_files_support_in_spaces(self):
        """测试材料空间与工作流空间对图片文件（PNG/JPG等）的识别、上传、下载类型与重命名支持。"""
        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)
        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Global_admin', username='super_admin')

        from backend.projects.daily_report_25_26.services.period_report_files import STORAGE_DIR
        from backend.projects.daily_report_25_26.services.period_report_workflow import WORKFLOW_DIR

        # 1. 在材料空间创建测试图片文件
        sample_png = STORAGE_DIR / 'test_chart.png'
        sample_png.write_bytes(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01')

        # 2. 列出材料空间文件，验证识别出 kind='image'
        files_res = client.get('/period-report/files')
        self.assertEqual(files_res.status_code, 200)
        items = files_res.json()['items']
        matched = next((f for f in items if f['name'] == 'test_chart.png'), None)
        self.assertIsNotNone(matched)
        self.assertEqual(matched['kind'], 'image')
        self.assertEqual(matched['ext'], '.png')

        # 3. 下载材料空间图片，验证 media_type 为 image/png
        down_res = client.get('/period-report/files/download?path=test_chart.png')
        self.assertEqual(down_res.status_code, 200)
        self.assertEqual(down_res.headers['content-type'], 'image/png')

        # 4. 重命名图片文件，验证自动保留 .png 扩展名
        rename_res = client.post('/period-report/files/rename', json={
            'path': 'test_chart.png',
            'new_name': 'renamed_chart'
        })
        self.assertEqual(rename_res.status_code, 200)
        self.assertEqual(rename_res.json()['name'], 'renamed_chart.png')
        self.assertEqual(rename_res.json()['kind'], 'image')

        # 5. 在工作流空间创建测试 JPG 图片
        sample_jpg = WORKFLOW_DIR / 'test_workflow_bg.jpg'
        sample_jpg.write_bytes(b'\xff\xd8\xff\xe0\x00\x10JFIF')

        # 6. 列出工作流空间文件，验证识别出 kind='image'
        wf_files_res = client.get('/period-report/workflow/files')
        self.assertEqual(wf_files_res.status_code, 200)
        wf_items = wf_files_res.json()['items']
        wf_matched = next((f for f in wf_items if f['name'] == 'test_workflow_bg.jpg'), None)
        self.assertIsNotNone(wf_matched)
        self.assertEqual(wf_matched['kind'], 'image')
        self.assertEqual(wf_matched['ext'], '.jpg')

        # 7. 下载工作流图片，验证 media_type 为 image/jpeg
        wf_down_res = client.get('/period-report/workflow/files/download?path=test_workflow_bg.jpg')
        self.assertEqual(wf_down_res.status_code, 200)
        self.assertEqual(wf_down_res.headers['content-type'], 'image/jpeg')

        # 8. 清理测试产生的图片文件
        renamed_png = STORAGE_DIR / 'renamed_chart.png'
        if renamed_png.exists():
            renamed_png.unlink()
        if sample_jpg.exists():
            sample_jpg.unlink()

    def test_weekly_periods_and_leap_year_mapping(self):
        """验证自 11 月 1 日起按 7 天切分历周（残余不足 7 天合并）及闰年同期天数的双向规则。"""
        # 1. 非整周起始：11.1~11.7、11.8~11.14、11.15~11.17(不足7天) + 本期(11.18~11.24)
        periods = build_weekly_periods(date(2026, 11, 18), date(2026, 11, 24))
        self.assertEqual(
            [(p['label'], p['start'], p['end'], p['days'], p['is_current']) for p in periods],
            [
                ('第1周', date(2026, 11, 1), date(2026, 11, 7), 7, False),
                ('第2周', date(2026, 11, 8), date(2026, 11, 14), 7, False),
                ('第3周(不足7天)', date(2026, 11, 15), date(2026, 11, 17), 3, False),
                ('本期(11.18-11.24)', date(2026, 11, 18), date(2026, 11, 24), 7, True),
            ],
        )

        # 2. 对齐第 4 周：11.22~11.28
        aligned = build_weekly_periods(date(2026, 11, 22), date(2026, 11, 28))
        self.assertEqual(aligned[-1]['label'], '第4周(本期)')

        # 3. 本期为闰年且包含 2.29：平年同期少一天
        self.assertEqual(
            map_weekly_peer_range(date(2024, 2, 28), date(2024, 3, 5)),
            (date(2023, 2, 28), date(2023, 3, 5), 6),
        )
        self.assertEqual(
            map_weekly_peer_range(date(2024, 2, 29), date(2024, 3, 6)),
            (date(2023, 3, 1), date(2023, 3, 6), 6),
        )
        self.assertEqual(
            map_weekly_peer_range(date(2024, 2, 29), date(2024, 2, 29)),
            (None, None, 0),
        )

        # 4. 同期为闰年且本期横跨 2.28~3.01：闰年同期多一天（含 2.29）
        self.assertEqual(
            map_weekly_peer_range(date(2025, 2, 28), date(2025, 3, 6)),
            (date(2024, 2, 28), date(2024, 3, 6), 8),
        )

    def test_export_spot_electricity_from_nov1_with_plant_sales(self):
        """验证电力现货 Sheet 3 自 11 月 1 日起导出，且正确求和北海/香海分厂上网电量。"""
        module = 'backend.projects.daily_report_25_26.services.period_report_export'
        start, end = date(2026, 11, 22), date(2026, 11, 28)
        db = MagicMock()

        def fake_execute(sql_obj, params=None):
            sql_text = str(sql_obj)
            m = MagicMock()
            if 'spot_electricity_15min_data' in sql_text:
                self.assertEqual(params, {'start': '2026-11-01', 'end': '2026-11-28'})
                m.mappings.return_value.all.return_value = [
                    {
                        'trade_date': date(2026, 11, 1),
                        'point_index': 1,
                        'time_label': '00:15',
                        'day_ahead_price': 300.0,
                        'real_time_price': 250.0,
                        'bill_real_time_price': 255.0,
                        'beihai_unit1_sales': 10.5,
                        'beihai_unit2_sales': None,
                        'beihai_unit3_sales': 12.0,
                        'xianghai_unit1_sales': None,
                        'xianghai_unit2_sales': None,
                        'xianghai_unit3_sales': None,
                        'xianghai_unit4_sales': None,
                    },
                    {
                        'trade_date': date(2026, 11, 28),
                        'point_index': 96,
                        'time_label': '24:00',
                        'day_ahead_price': 200.0,
                        'real_time_price': -50.0,
                        'bill_real_time_price': -45.0,
                        'beihai_unit1_sales': 8.0,
                        'beihai_unit2_sales': 7.0,
                        'beihai_unit3_sales': 5.0,
                        'xianghai_unit1_sales': 6.0,
                        'xianghai_unit2_sales': 4.0,
                        'xianghai_unit3_sales': None,
                        'xianghai_unit4_sales': 5.0,
                    },
                ]
            else:
                m.mappings.return_value.all.return_value = []
            return m

        db.execute.side_effect = fake_execute

        with patch(module + '.HeatingAnalysisEngine') as analysis, \
                patch(module + '.compute_period_and_month_plans', return_value=({}, {})), \
                patch(module + '.compute_period_weather', return_value={}), \
                patch(module + '.DailyDashboardEngine') as daily:
            analysis.return_value.compute_analysis_rows.return_value = {}
            daily.return_value.compute_temperature_data.return_value = []

            wb = openpyxl.load_workbook(generate_period_report_xlsx(db, start, end, False))
            ws3 = wb['电力现货电价走势']
            self.assertIn('2026-11-01 ~ 2026-11-28', ws3['A1'].value)
            rows3 = list(ws3.values)
            self.assertEqual(
                rows3[1],
                (
                    '交易日期', '点位序号', '点位时刻',
                    '日前电价(元/MWh)', '实时电价(元/MWh)', '账单实时电价(元/MWh)', '实时与日前价差(元/MWh)',
                    '北海上网电量(MWh)', '香海上网电量(MWh)', '两厂合计上网电量(MWh)', '电价口径标注',
                ),
            )
            # 第1行：北海部分机组停机空值按非空相加(22.5)，香海全空留空，两厂合计=22.5
            self.assertEqual(rows3[2], ('2026-11-01', 1, '00:15', 300.0, 250.0, 255.0, -50.0, 22.5, None, 22.5, None))
            # 第2行：北海=20.0，香海=15.0，合计=35.0
            self.assertEqual(rows3[3], ('2026-11-28', 96, '24:00', 200.0, -50.0, -45.0, -250.0, 20.0, 15.0, 35.0, None))

    def test_export_spot_electricity_capped_dates_in_sheet3_and_sheet9(self):
        """验证配置限价日后，周期汇报 XLSX 的 Sheet 3 与 Sheet 9 均按限价后实时电价导出并标注。"""
        module = 'backend.projects.daily_report_25_26.services.period_report_export'
        start, end = date(2026, 12, 16), date(2026, 12, 16)
        mock_spot_rows = [
            {
                'trade_date': date(2026, 12, 16),
                'point_index': i,
                'time_label': f'{i // 4:02d}:{(i % 4) * 15:02d}',
                'day_ahead_price': 600.0,
                'real_time_price': 677.33,
                'bill_real_time_price': 557.34,
                'beihai_unit1_sales': 10.0, 'beihai_unit2_sales': 0.0, 'beihai_unit3_sales': 0.0,
                'xianghai_unit1_sales': 10.0, 'xianghai_unit2_sales': 0.0, 'xianghai_unit3_sales': 0.0, 'xianghai_unit4_sales': 0.0,
                'beihai_unit1_contract_quantity': 0.0, 'beihai_unit1_contract_price': 0.0,
                'beihai_unit2_contract_quantity': 0.0, 'beihai_unit2_contract_price': 0.0,
                'beihai_unit3_contract_quantity': 0.0, 'beihai_unit3_contract_price': 0.0,
                'xianghai_unit1_contract_quantity': 0.0, 'xianghai_unit1_contract_price': 0.0,
                'xianghai_unit2_contract_quantity': 0.0, 'xianghai_unit2_contract_price': 0.0,
                'xianghai_unit3_contract_quantity': 0.0, 'xianghai_unit3_contract_price': 0.0,
                'xianghai_unit4_contract_quantity': 0.0, 'xianghai_unit4_contract_price': 0.0,
            }
            for i in range(1, 97)
        ]

        db = MagicMock()
        def fake_execute(sql_obj, params=None):
            res = MagicMock()
            res.mappings.return_value.all.return_value = mock_spot_rows if 'spot_electricity_15min_data' in str(sql_obj) else []
            return res
        db.execute.side_effect = fake_execute

        with patch(module + '._load_spot_capped_dates', return_value={'2026-12-16'}), \
                patch(module + '.HeatingAnalysisEngine') as analysis, \
                patch(module + '.compute_period_plans', return_value={}), \
                patch(module + '.compute_period_and_month_plans', return_value=({}, {})), \
                patch(module + '.compute_period_weather', return_value={}), \
                patch(module + '.DailyDashboardEngine') as daily:
            analysis.return_value.compute_analysis_rows.return_value = {}
            daily.return_value.compute_temperature_data.return_value = []

            wb = openpyxl.load_workbook(generate_period_report_xlsx(db, start, end, False))

            ws3 = wb['电力现货电价走势']
            self.assertIn('2026-12-16', ws3['A1'].value)
            rows3 = list(ws3.values)
            self.assertEqual(rows3[2][4], 557.34)
            self.assertEqual(rows3[2][6], -42.66)
            self.assertIn('二级限价', rows3[2][10])
            self.assertIn('677.33', rows3[2][10])

            ws9 = wb['电力现货电厂分析']
            self.assertIn('2026-12-16', ws9['A1'].value)
            rows9 = list(ws9.values)
            self.assertTrue(any(r[0] and '二级限价口径计算' in str(r[0]) and '2026-12-16' in str(r[0]) for r in rows9))
            mkt_row = next(r for r in rows9 if r[1] == '全省市场大盘' and r[0] == '本期(12.16-12.16)')
            self.assertEqual(mkt_row[8], 557.34)
            day_row = next(r for r in rows9 if r[0] == '2026-12-16' and r[1] == 96)
            self.assertEqual(day_row[5], 557.34)
            self.assertIn('二级限价', day_row[22])
            self.assertIn('677.33', day_row[22])

    def test_export_new_metrics_and_weekly_trend_sheet(self):
        """验证全厂热效率、工商业售热量、热网补水量及 Sheet 7 历周精选指标趋势。"""
        module = 'backend.projects.daily_report_25_26.services.period_report_export'
        start, end = date(2026, 11, 8), date(2026, 11, 14)
        db = MagicMock()
        db.execute.return_value.mappings.return_value.all.return_value = []

        def fake_analysis(company, keys, s, e, **kwargs):
            # 确认三项补水键已被展开查询
            if s == date(2026, 11, 1) and e == date(2026, 11, 7) and company == 'Group':
                return {
                    'consumption_std_coal': {'value_biz_date': 1000.0},
                    'amount_hot_water_sales': {'value_biz_date': 200.0},
                    'amount_steam_sales': {'value_biz_date': 10.0},
                    'consumption_network_fill_water': {'value_biz_date': 120.0},
                    'consumption_station_fill_water': {'value_biz_date': 80.0},
                    'consumption_network_water': {'value_biz_date': 50.0},
                    'rate_heat_per_10k_m2': {'value_biz_date': 18.5},
                }
            if s == date(2025, 11, 1) and e == date(2025, 11, 7) and company == 'Group':
                return {
                    'consumption_std_coal': {'value_biz_date': 900.0},
                    'amount_hot_water_sales': {'value_biz_date': 100.0},
                    'amount_steam_sales': {'value_biz_date': 10.0},
                    'consumption_network_fill_water': {'value_biz_date': 100.0},
                    'consumption_station_fill_water': {'value_biz_date': 50.0},
                    'consumption_network_water': {'value_biz_date': 50.0},
                    'rate_heat_per_10k_m2': {'value_biz_date': 17.5},
                }
            if company == 'Group' and s == start and e == end:
                return {
                    'rate_overall_efficiency': {'value_biz_date': 0.8523},
                    'amount_hot_water_sales': {'value_biz_date': 300.0},
                    'amount_steam_sales': {'value_biz_date': 20.0},
                    'consumption_network_fill_water': {'value_biz_date': 150.0},
                    'consumption_station_fill_water': {'value_biz_date': 100.0},
                    'consumption_network_water': {'value_biz_date': 60.0},
                    'consumption_oil': {'value_biz_date': 43.12},
                    'consumption_acid': {'value_biz_date': 15.30},
                    'consumption_alkali': {'value_biz_date': 14.20},
                    'consumption_limestone_powder': {'value_biz_date': 836.96},
                    'consumption_limestone': {'value_biz_date': 267.57},
                    'consumption_ammonia_water': {'value_biz_date': 326.18},
                }
            if company == 'BeiHai' and s == start and e == end:
                return {
                    'consumption_oil': {'value_biz_date': 12.50},
                    'consumption_acid': {'value_biz_date': 5.10},
                    'consumption_alkali': {'value_biz_date': 4.80},
                    'consumption_limestone_powder': {'value_biz_date': 300.00},
                    'consumption_limestone': {'value_biz_date': 90.00},
                    'consumption_ammonia_water': {'value_biz_date': 110.00},
                }
            if company == 'Group' and s == date(2025, 11, 8) and e == date(2025, 11, 14):
                return {
                    'rate_overall_efficiency': {'value_biz_date': 0.8400},
                    'amount_hot_water_sales': {'value_biz_date': 250.0},
                    'amount_steam_sales': {'value_biz_date': 10.0},
                    'consumption_network_fill_water': {'value_biz_date': 140.0},
                    'consumption_station_fill_water': {'value_biz_date': 90.0},
                    'consumption_network_water': {'value_biz_date': 50.0},
                    'consumption_oil': {'value_biz_date': 14.67},
                    'consumption_acid': {'value_biz_date': 9.30},
                    'consumption_alkali': {'value_biz_date': 7.50},
                    'consumption_limestone_powder': {'value_biz_date': 883.62},
                    'consumption_limestone': {'value_biz_date': 106.41},
                    'consumption_ammonia_water': {'value_biz_date': 235.67},
                }
            return {}

        def fake_temp(s, e):
            if s == date(2026, 11, 1):
                return [
                    {'date': date(2026, 11, 1), 'aver_temp': 10.0},
                    {'date': date(2026, 11, 2), 'aver_temp': 12.0},
                ]
            if s == date(2025, 11, 1):
                return [
                    {'date': date(2025, 11, 1), 'aver_temp': 8.0},
                    {'date': date(2025, 11, 2), 'aver_temp': 10.0},
                ]
            return []

        with patch(module + '.HeatingAnalysisEngine') as analysis, \
                patch(module + '.compute_period_and_month_plans', return_value=({}, {})), \
                patch(module + '.compute_period_weather', return_value={}), \
                patch(module + '.DailyDashboardEngine') as daily:
            analysis.return_value.compute_analysis_rows.side_effect = fake_analysis
            daily.return_value.compute_temperature_data.side_effect = fake_temp

            wb = openpyxl.load_workbook(generate_period_report_xlsx(db, start, end, False))

            # 1. 验证 Sheet 1 新增指标及全厂热效率格式
            ws1 = wb['指标对标全景总表']
            rows1 = list(ws1.values)[2:]
            eff_row = next(r for r in rows1 if r[0] == 'Group' and r[3] == 'rate_overall_efficiency')
            self.assertAlmostEqual(eff_row[6], 0.8523, places=4)
            self.assertAlmostEqual(eff_row[7], 0.8400, places=4)
            self.assertAlmostEqual(eff_row[8], 0.0123, places=4)
            ic_row = next(r for r in rows1 if r[0] == 'Group' and r[3] == 'amount_industrial_commercial_heat_sales')
            self.assertAlmostEqual(ic_row[6], 300.0 + 20.0 * 2.952, places=2)
            wf_row = next(r for r in rows1 if r[0] == 'Group' and r[3] == 'consumption_total_network_fill_water')
            self.assertAlmostEqual(wf_row[6], 310.0, places=2)
            # 确认全厂热效率单元格百分比格式
            eff_row_idx = next(idx for idx, r in enumerate(ws1.iter_rows(min_row=3, values_only=True), start=3)
                               if r[0] == 'Group' and r[3] == 'rate_overall_efficiency')
            self.assertEqual(ws1.cell(row=eff_row_idx, column=7).number_format, '0.00%')
            self.assertEqual(ws1.cell(row=eff_row_idx, column=9).number_format, '+0.00%;-0.00%;0.00%')
            # 确认 Sheet 1 包含 6 项新增辅材/燃油耗量指标且覆盖全部 10 家主体
            aux_expected = {
                'consumption_oil': ('耗油量', 43.12, 14.67, 12.50),
                'consumption_acid': ('耗酸量', 15.30, 9.30, 5.10),
                'consumption_alkali': ('耗碱量', 14.20, 7.50, 4.80),
                'consumption_limestone_powder': ('耗石灰石粉量', 836.96, 883.62, 300.00),
                'consumption_limestone': ('耗石灰石量', 267.57, 106.41, 90.00),
                'consumption_ammonia_water': ('耗氨水量', 326.18, 235.67, 110.00),
            }
            for aux_key, (aux_cn, grp_curr, grp_sync, bh_curr) in aux_expected.items():
                aux_rows = [r for r in rows1 if r[3] == aux_key]
                self.assertEqual(len(aux_rows), 10)
                grp_aux = next(r for r in aux_rows if r[0] == 'Group')
                bh_aux = next(r for r in aux_rows if r[0] == 'BeiHai')
                self.assertEqual((grp_aux[4], grp_aux[5]), (aux_cn, '吨'))
                self.assertAlmostEqual(grp_aux[6], grp_curr, places=2)
                self.assertAlmostEqual(grp_aux[7], grp_sync, places=2)
                self.assertAlmostEqual(bh_aux[6], bh_curr, places=2)

            # 2. 验证 Sheet 7 历周精选指标趋势（第1周 + 第2周(本期)）
            ws7 = wb['历周精选指标趋势']
            rows7 = list(ws7.values)[2:]
            # 平均气温：10.0 与 12.0 -> 均值 11.0，同期 9.0，温差 +2.0，无同比增幅%
            w1_temp = next(r for r in rows7 if r[0] == '第1周' and r[5] == 'Group' and r[8] == 'aver_temp_main_city')
            self.assertAlmostEqual(w1_temp[11], 11.0, places=2)
            self.assertAlmostEqual(w1_temp[12], 9.0, places=2)
            self.assertAlmostEqual(w1_temp[13], 2.0, places=2)
            self.assertIsNone(w1_temp[14])
            # HDD20：20-10=10, 20-12=8 -> 累计 18.0，日均 9.0
            w1_hdd_sum = next(r for r in rows7 if r[0] == '第1周' and r[5] == 'Group' and r[8] == 'hdd20_sum')
            w1_hdd_avg = next(r for r in rows7 if r[0] == '第1周' and r[5] == 'Group' and r[8] == 'hdd20_avg')
            self.assertAlmostEqual(w1_hdd_sum[11], 18.0, places=2)
            self.assertAlmostEqual(w1_hdd_avg[11], 9.0, places=2)
            # 第1周 Group 工商业售热量 & 热网补水量
            w1_ic = next(r for r in rows7 if r[0] == '第1周' and r[5] == 'Group' and r[8] == 'amount_industrial_commercial_heat_sales')
            self.assertAlmostEqual(w1_ic[11], 200.0 + 10.0 * 2.952, places=2)
            self.assertAlmostEqual(w1_ic[12], 100.0 + 10.0 * 2.952, places=2)
            w1_wf = next(r for r in rows7 if r[0] == '第1周' and r[5] == 'Group' and r[8] == 'consumption_total_network_fill_water')
            self.assertAlmostEqual(w1_wf[11], 250.0, places=2)
            self.assertAlmostEqual(w1_wf[12], 200.0, places=2)
            # 确认全部 10 家主体均出现在第 1 周与第 2 周(本期)
            subjects_in_w2 = {r[5] for r in rows7 if r[0] == '第2周(本期)'}
            self.assertEqual(len(subjects_in_w2), 10)
            # 确认历周表包含扩展后的收入/成本/利润/发售电/外购电/投诉指标（总计 30 项业务指标 + Group 3 项气象）
            w1_group_keys = {r[8] for r in rows7 if r[0] == '第1周' and r[5] == 'Group'}
            self.assertTrue({
                'amount_power_generation', 'amount_power_sales', 'consumption_purchased_power',
                'eco_direct_income', 'eco_total_cost', 'eco_marginal_profit', 'eco_comparable_marginal_profit',
                'eco_natural_gas_cost', 'eco_outer_heat_cost', 'eco_inner_purchased_heat_cost',
                'amount_daily_service_complaints', 'amount_daily_net_complaints',
            }.issubset(w1_group_keys))

            # 3. 验证 Sheet 8 每日分主体指标宽表
            ws8 = wb['每日分主体指标宽表']
            rows8 = list(ws8.values)[2:]
            # 7天本期 + 7天同期 = 14天 × 10主体 = 140行
            self.assertEqual(len(rows8), 140)
            headers8 = list(ws8.values)[1]
            self.assertEqual(headers8[:7], (
                '日期', '主体编码', '单位名称',
                '主城区最高气温(℃)', '主城区最低气温(℃)', '主城区平均气温(℃)', '采暖度日数HDD20(℃·日)',
            ))
            self.assertNotIn('对比期别', headers8)
            self.assertNotIn('业务日期', headers8)
            self.assertNotIn('对应本期日期', headers8)
            self.assertEqual(rows8[0][:3], ('2026-11-08', 'Group', '集团全口径汇总'))
            self.assertIn('总成本(万元)', headers8)
            self.assertIn('全厂热效率(%)', headers8)
            for aux_header in ('耗油量(吨)', '耗酸量(吨)', '耗碱量(吨)', '耗石灰石粉量(吨)', '耗石灰石量(吨)', '耗氨水量(吨)'):
                self.assertIn(aux_header, headers8)

    def test_period_plan_dynamic_decomposition_and_rate_fallback(self):
        """验证跨月期间计划测算：优先聚合情景分解模型日计划；缺全月气温时降级按比例折算单耗而非全月相加。"""
        module = 'backend.projects.daily_report_25_26.services.period_report_export'
        start, end = date(2026, 11, 29), date(2026, 12, 4)
        db = MagicMock()

        def fake_execute(sql_obj, params=None):
            period = (params or {}).get('period')
            m = MagicMock()
            if period == '2026-11-01':
                m.mappings.return_value.all.return_value = [
                    {'company': 'Group', 'item': 'rate_heat_per_10k_m2', 'value': 300.0, 'unit': 'GJ/万㎡'},
                    {'company': 'Group', 'item': 'consumption_std_coal', 'value': 30000.0, 'unit': '吨'},
                ]
            elif period == '2026-12-01':
                m.mappings.return_value.all.return_value = [
                    {'company': 'Group', 'item': 'rate_heat_per_10k_m2', 'value': 620.0, 'unit': 'GJ/万㎡'},
                    {'company': 'Group', 'item': 'consumption_std_coal', 'value': 62000.0, 'unit': '吨'},
                ]
            else:
                m.mappings.return_value.all.return_value = []
            return m

        db.execute.side_effect = fake_execute

        # 1. 降级场景（无全月气温）：11月(2/30) + 12月(4/31)
        with patch(module + '.check_temperature_completeness', return_value=(False, [], ['2026-12-30'], 31)):
            m_plans, p_plans = compute_period_and_month_plans(db, start, end)
            self.assertAlmostEqual(m_plans[('Group', 'rate_heat_per_10k_m2')], 920.0, places=2)
            expected_rate_fallback = 300.0 * (2 / 30) + 620.0 * (4 / 31)
            self.assertAlmostEqual(p_plans[('Group', 'rate_heat_per_10k_m2')], expected_rate_fallback, places=2)
            expected_coal_fallback = 30000.0 * (2 / 30) + 62000.0 * (4 / 31)
            self.assertAlmostEqual(p_plans[('Group', 'consumption_std_coal')], expected_coal_fallback, places=2)

        # 2. 动态情景分解模型场景：按对应日期聚合逐日分解值
        nov_dates = [f'2026-11-{d:02d}' for d in range(1, 31)]
        dec_dates = [f'2026-12-{d:02d}' for d in range(1, 32)]
        nov_rate_daily = [10.0] * 28 + [12.5, 13.5]  # 11.29~11.30 合计 26.0
        dec_rate_daily = [21.0, 22.0, 23.0, 24.0] + [19.0] * 27  # 12.1~12.4 合计 90.0

        def fake_decomp(comp, ym, _db):
            if comp != 'Group':
                return {'has_full_month': True, 'dates': nov_dates if ym == '2026-11' else dec_dates, 'metrics': []}
            if ym == '2026-11':
                return {
                    'has_full_month': True,
                    'dates': nov_dates,
                    'metrics': [{'item': 'rate_heat_per_10k_m2', 'daily_plans': nov_rate_daily}],
                }
            return {
                'has_full_month': True,
                'dates': dec_dates,
                'metrics': [{'item': 'rate_heat_per_10k_m2', 'daily_plans': dec_rate_daily}],
            }

        with patch(module + '.check_temperature_completeness', return_value=(True, [], [], 30)), \
                patch(module + '.get_dynamic_daily_decomposition', side_effect=fake_decomp):
            _, p_plans_dyn = compute_period_and_month_plans(db, start, end)
            self.assertAlmostEqual(p_plans_dyn[('Group', 'rate_heat_per_10k_m2')], 26.0 + 90.0, places=4)

    def test_group_complaints_per_10k_m2_and_consolidated_costs(self):
        """验证 HeatingAnalysisEngine 对集团与主城区的万㎡净投诉量重算非零，以及导出内部抵消总成本闭合。"""
        from backend.services.heating_metrics.analysis_engine import HeatingAnalysisEngine

        fake_session = MagicMock()
        engine = HeatingAnalysisEngine(fake_session)

        # 构造 GongRe 与 JinZhou 的底表和常数数据，直接调用 compute_groups_analysis
        company_rows = [
            {'company': 'GongRe', 'item': 'amount_daily_net_complaints', 'item_cn': '净投诉', 'unit': '件', 'value_biz_date': 12.0, 'value_peer_date': 18.0},
            {'company': 'JinZhou', 'item': 'amount_daily_net_complaints', 'item_cn': '净投诉', 'unit': '件', 'value_biz_date': 8.0, 'value_peer_date': 6.0},
            {'company': 'BeiHai', 'item': 'eco_inner_heat_supply_income', 'item_cn': '内售热收入', 'unit': '万元', 'value_biz_date': 50.0, 'value_peer_date': 40.0},
            {'company': 'GongRe', 'item': 'eco_inner_purchased_heat_cost', 'item_cn': '内购热成本', 'unit': '万元', 'value_biz_date': 50.0, 'value_peer_date': 40.0},
            {'company': 'GongRe', 'item': 'eco_heating_supply_income', 'item_cn': '供暖收入', 'unit': '万元', 'value_biz_date': 200.0, 'value_peer_date': 190.0},
            {'company': 'GongRe', 'item': 'eco_marginal_profit', 'item_cn': '边际利润', 'unit': '万元', 'value_biz_date': 120.0, 'value_peer_date': 110.0},
        ]
        const_biz = {
            ('GongRe', 'amount_heating_fee_area'): 100.0,
            ('JinZhou', 'amount_heating_fee_area'): 100.0,
        }
        const_peer = {
            ('GongRe', 'amount_heating_fee_area'): 100.0,
            ('JinZhou', 'amount_heating_fee_area'): 100.0,
        }
        with patch.object(engine, 'compute_company_analysis', return_value=company_rows), \
                patch.object(engine, 'fetch_constants', return_value=(const_biz, const_peer)):
            grp_rows = engine.compute_groups_analysis(date(2026, 11, 29), date(2026, 12, 4), None, aggregate=True, clip_to_season=False)

        zc_comp = next(r for r in grp_rows if r['company'] == 'ZhuChengQu' and r['item'] == 'amount_daily_net_complaints_per_10k_m2')
        grp_comp = next(r for r in grp_rows if r['company'] == 'Group' and r['item'] == 'amount_daily_net_complaints_per_10k_m2')
        self.assertAlmostEqual(zc_comp['value_biz_date'], 12.0 / 100.0, places=4)
        self.assertAlmostEqual(grp_comp['value_biz_date'], 20.0 / 200.0, places=4)
        self.assertAlmostEqual(grp_comp['value_peer_date'], 24.0 / 200.0, places=4)

    def test_spot_plant_analytics_and_sheet9(self):
        """验证电力现货电厂分析指标（电费、加权均价、浮动率、波形相关系数、区间分布）及 Sheet 9 输出。"""
        module = 'backend.projects.daily_report_25_26.services.period_report_export'
        start, end = date(2026, 11, 1), date(2026, 11, 1)
        db = MagicMock()

        # 构造 2026-11-01 完整 96 点测试数据，覆盖负电价、低电价、常规、高电价四区间
        # 第 25 点特意设置 real_time_price > 0 而 bill_real_time_price < 0，用于验证：
        # 1) 两厂现货电费与加权平均电价采用账单实时电价；
        # 2) 单价区间分布与时段点数采用辽宁省统一结算点实时电价。
        pts = []
        for idx in range(1, 97):
            if idx <= 24:
                da_p, rt_p, bill_p, bh1, xh1 = -20.0, -40.0, -35.0, 2.0, 1.0
            elif idx == 25:
                da_p, rt_p, bill_p, bh1, xh1 = 150.0, 10.0, -5.0, 5.0, 3.0
            elif idx <= 48:
                da_p, rt_p, bill_p, bh1, xh1 = 150.0, 120.0, 130.0, 5.0, 3.0
            elif idx <= 72:
                da_p, rt_p, bill_p, bh1, xh1 = 300.0, 280.0, 290.0, 8.0, 6.0
            else:
                da_p, rt_p, bill_p, bh1, xh1 = 450.0, 480.0, 460.0, 12.0, 10.0
            pts.append({
                'trade_date': start,
                'point_index': idx,
                'time_label': f'{idx:02d}',
                'day_ahead_price': da_p,
                'real_time_price': rt_p,
                'bill_real_time_price': bill_p,
                'beihai_unit1_sales': bh1, 'beihai_unit2_sales': 0.0, 'beihai_unit3_sales': 0.0,
                'xianghai_unit1_sales': xh1, 'xianghai_unit2_sales': 0.0, 'xianghai_unit3_sales': 0.0, 'xianghai_unit4_sales': 0.0,
                'beihai_unit1_contract_quantity': 4.0, 'beihai_unit1_contract_price': 10.0,
                'beihai_unit2_contract_quantity': 0.0, 'beihai_unit2_contract_price': 0.0,
                'beihai_unit3_contract_quantity': 0.0, 'beihai_unit3_contract_price': 0.0,
                'xianghai_unit1_contract_quantity': 3.0, 'xianghai_unit1_contract_price': 10.0,
                'xianghai_unit2_contract_quantity': 0.0, 'xianghai_unit2_contract_price': 0.0,
                'xianghai_unit3_contract_quantity': 0.0, 'xianghai_unit3_contract_price': 0.0,
                'xianghai_unit4_contract_quantity': 0.0, 'xianghai_unit4_contract_price': 0.0,
            })

        def fake_execute(sql_obj, params=None):
            m = MagicMock()
            if 'spot_electricity_15min_data' in str(sql_obj):
                m.mappings.return_value.all.return_value = pts
            else:
                m.mappings.return_value.all.return_value = []
            return m

        db.execute.side_effect = fake_execute

        with patch(module + '.HeatingAnalysisEngine') as analysis, \
                patch(module + '.compute_period_and_month_plans', return_value=({}, {})), \
                patch(module + '.compute_period_weather', return_value={}), \
                patch(module + '.DailyDashboardEngine') as daily:
            analysis.return_value.compute_analysis_rows.return_value = {}
            daily.return_value.compute_temperature_data.return_value = []

            wb = openpyxl.load_workbook(generate_period_report_xlsx(db, start, end, False))
            ws9 = wb['电力现货电厂分析']
            rows9 = list(ws9.values)
            bh_summary = next(r for r in rows9 if r[1] == '北海热电厂' and r[0] == '本期(11.01-11.01)')
            # 北海售电量 = 24*(2+5+8+12) = 648 MWh
            self.assertAlmostEqual(bh_summary[16], 648.0, places=2)
            # 北海合约电费 = 96 * (4 * 10) = 3840 元
            self.assertAlmostEqual(bh_summary[18], 3840.0, places=2)
            # 北海实时现货电费 = 24*2*-35 + 5*-5 + 23*5*130 + 24*8*290 + 24*12*460 = 201405 元（使用账单实时电价）
            self.assertAlmostEqual(bh_summary[17], 201405.0, places=2)
            # 北海加权平均现货电价 = 201405 / 648 ≈ 310.81 元/MWh
            self.assertAlmostEqual(bh_summary[20], round(201405.0 / 648.0, 2), places=2)
            # 北海总电费收入 = 201405 + 3840 = 205245 元
            self.assertAlmostEqual(bh_summary[19], 205245.0, places=2)
            # 北海对实时电价全局正相关 (>0.95)
            self.assertGreater(bh_summary[30], 0.95)
            # 负电价区间两厂总计电量 = 24*(2+1) = 72 MWh，覆盖时段点数 = 24（与统一结算实时电价点数一致，不含第25点）
            mkt_summary = next(r for r in rows9 if r[1] == '全省市场大盘' and r[0] == '本期(11.01-11.01)')
            neg_row = next(r for r in rows9 if r[0] == '本期(11.01-11.01)' and r[1] == '实时电价口径' and r[2] == '两厂总计' and r[4] == '负电价 (<0)')
            self.assertAlmostEqual(neg_row[5], 72.0, places=2)
            self.assertEqual(neg_row[7], mkt_summary[14])
            self.assertEqual(neg_row[7], 24)
            # 区块三逐日趋势行存在 2026-11-01
            day_row = next(r for r in rows9 if r[0] == '2026-11-01' and r[1] == 96)
            self.assertAlmostEqual(day_row[11], 648.0, places=2)

    def test_export_xlsx_north_three_exclude_filters_sheets_and_dispatch(self):
        """不含北部三家单位口径下：Sheet 1/6/7/8 仅保留 7 家主体，Sheet 2/4 过滤北部三家调度记录，默认标题同步标注口径。"""
        module = 'backend.projects.daily_report_25_26.services.period_report_export'
        start, end = date(2026, 12, 12), date(2026, 12, 12)
        db = MagicMock()
        dispatch_rows = [
            {
                'biz_date': start,
                'boiler_turbine_status': [
                    {'unit_or_plant': '北海热电联产', 'facility_type': '锅炉', 'standard_name': '#1炉', 'status': '运行'},
                    {'unit_or_plant': '金州热电', 'facility_type': '锅炉', 'standard_name': '#2炉', 'status': '运行'},
                    {'unit_or_plant': '北方热电', 'facility_type': '汽机', 'standard_name': '#1机', 'status': '停备'},
                    {'unit_or_plant': '香海电厂', 'facility_type': '锅炉', 'standard_name': '#4炉', 'status': '运行'},
                ],
                'operations_and_tickets': [
                    {'responsible_org': '北海热电联产', 'time': '08:00', 'raw_description': '北海并汽', 'is_ticket': False},
                    {'responsible_org': '金州热电', 'time': '09:00', 'raw_description': '金州消缺', 'is_ticket': True},
                    {'responsible_org': '北方热电', 'time': '10:00', 'raw_description': '北方停炉', 'is_ticket': False},
                    {'responsible_org': '金普公司', 'time': '11:00', 'raw_description': '金普抢修', 'is_ticket': True},
                    {'responsible_org': '庄河环海', 'time': '12:00', 'raw_description': '庄河巡检', 'is_ticket': False},
                ],
            }
        ]

        def fake_execute(sql_obj, params=None):
            m = MagicMock()
            if 'dispatch_daily_reports' in str(sql_obj):
                m.mappings.return_value.all.return_value = dispatch_rows
            else:
                m.mappings.return_value.all.return_value = []
            return m

        db.execute.side_effect = fake_execute

        with patch(module + '.resolve_scope_policy') as mock_policy, \
                patch(module + '.HeatingAnalysisEngine') as analysis, \
                patch(module + '.compute_period_and_month_plans', return_value=({}, {})), \
                patch(module + '.compute_period_weather', return_value={}), \
                patch(module + '.DailyDashboardEngine') as daily:
            from backend.services.heating_metrics.unit_scope import UnitScopePolicy
            mock_policy.return_value = UnitScopePolicy(
                global_mode='normal',
                effective_mode='comparable',
                cutoff_date=date(2026, 12, 17),
                stop_denom_mode='end_period',
            )
            analysis.return_value.compute_analysis_rows.return_value = {}
            daily.return_value.compute_temperature_data.return_value = []

            stream = generate_period_report_xlsx(db, start, end, include_prev=True, north_three_scope='exclude')
            self.assertEqual(analysis.call_args.kwargs.get('north_three_scope'), 'exclude')
            self.assertEqual(daily.call_args.kwargs.get('north_three_scope'), 'exclude')

            wb = openpyxl.load_workbook(stream)
            # Sheet 1 主体校验与标题校验
            ws1 = wb['指标对标全景总表']
            self.assertIn('不含北部三家单位（可比模式，7家主体）', ws1['A1'].value)
            s1_codes = {r[0] for r in list(ws1.values)[2:] if r[0]}
            self.assertEqual(
                s1_codes,
                {'Group', 'ZhuChengQu', 'BeiHai', 'XiangHai', 'GongRe', 'ZhuangHe', 'YanJiuYuan'},
            )
            # Sheet 2 设备行过滤北部三家
            ws2 = wb['设备运行与开停机']
            self.assertIn('不含北部三家单位（可比模式，7家主体）', ws2['A1'].value)
            s2_units = {r[1] for r in list(ws2.values)[2:] if r[1]}
            self.assertEqual(s2_units, {'北海热电联产', '香海电厂'})
            # Sheet 4 调度日志过滤北部三家
            ws4 = wb['调度日志与抢修记录']
            self.assertIn('不含北部三家单位（可比模式，7家主体）', ws4['A1'].value)
            s4_orgs = {r[2] for r in list(ws4.values)[2:] if r[2]}
            self.assertEqual(s4_orgs, {'北海热电联产', '庄河环海'})
            # Sheet 6/7/8 主体校验
            ws6 = wb['当月累计与月计划对标']
            self.assertIn('不含北部三家单位（可比模式，7家主体）', ws6['A1'].value)
            s6_codes = {r[5] for r in list(ws6.values)[2:] if r[5]}
            self.assertFalse(s6_codes & {'JinZhou', 'BeiFang', 'JinPu'})
            ws7 = wb['历周精选指标趋势']
            self.assertIn('7家主体', ws7['A1'].value)
            s7_codes = {r[5] for r in list(ws7.values)[2:] if r[5]}
            self.assertFalse(s7_codes & {'JinZhou', 'BeiFang', 'JinPu'})
            ws8 = wb['每日分主体指标宽表']
            self.assertIn('不含北部三家单位（可比模式，7家主体）', ws8['A1'].value)
            s8_codes = {r[1] for r in list(ws8.values)[2:] if r[1]}
            self.assertFalse(s8_codes & {'JinZhou', 'BeiFang', 'JinPu'})

    def test_compute_period_plans_exclude_recomputes_group_rates_and_leaves_missing_blank(self):
        """不含北部三家模式下：集团总量计划按留存 5 家加总，4 项单耗按留存 5 家分子/面积重算，缺分子留空。"""
        module = 'backend.projects.daily_report_25_26.services.period_report_export'
        plan_rows = [
            {'company': 'Group', 'item': 'consumption_std_coal', 'value': 150000.0, 'unit': '吨'},
            {'company': 'Group', 'item': 'rate_heat_per_10k_m2', 'value': 634.43, 'unit': 'GJ/万㎡'},
            {'company': 'Group', 'item': 'rate_power_per_10k_m2', 'value': 2932.19, 'unit': 'kWh/万㎡'},
            {'company': 'Group', 'item': 'rate_water_per_10k_m2', 'value': 71.28, 'unit': '吨/万㎡'},
            {'company': 'JinZhou', 'item': 'consumption_std_coal', 'value': 24000.0, 'unit': '吨'},
            {'company': 'BeiHai', 'item': 'consumption_std_coal', 'value': 60000.0, 'unit': '吨'},
            {'company': 'XiangHai', 'item': 'consumption_std_coal', 'value': 40000.0, 'unit': '吨'},
            {'company': 'ZhuangHe', 'item': 'consumption_std_coal', 'value': 0.0, 'unit': '吨'},
            {'company': 'GongRe', 'item': 'consumption_station_heat', 'value': 1200000.0, 'unit': 'GJ'},
            {'company': 'ZhuangHe', 'item': 'amount_heat_supply', 'value': 200000.0, 'unit': 'GJ'},
            {'company': 'YanJiuYuan', 'item': 'amount_heat_supply', 'value': 8000.0, 'unit': 'GJ'},
            {'company': 'GongRe', 'item': 'consumption_station_purchased_power', 'value': 500.0, 'unit': '万kWh'},
            {'company': 'ZhuangHe', 'item': 'consumption_station_purchased_power', 'value': 100.0, 'unit': '万kWh'},
            {'company': 'YanJiuYuan', 'item': 'consumption_station_purchased_power', 'value': 170.0, 'unit': '万kWh'},
            # 刻意缺失 GongRe 补水分子计划，验证不会回退原 8 家 Group 水单耗计划
        ]
        area_rows = [
            {'company': 'GongRe', 'value': 2300.0},
            {'company': 'ZhuangHe', 'value': 200.0},
            {'company': 'YanJiuYuan', 'value': 10.0},
        ]
        db = MagicMock()

        def fake_execute(sql_obj, params=None):
            m = MagicMock()
            sql_text = str(sql_obj)
            if 'paln_and_real_month_data' in sql_text:
                m.mappings.return_value.all.return_value = plan_rows
            elif 'constant_data' in sql_text:
                m.mappings.return_value.all.return_value = area_rows
            else:
                m.mappings.return_value.all.return_value = []
            return m

        db.execute.side_effect = fake_execute
        from backend.services.heating_metrics.unit_scope import UnitScopePolicy
        with patch(module + '.resolve_scope_policy', return_value=UnitScopePolicy(
            global_mode='comparable',
            effective_mode='comparable',
            cutoff_date=date(2026, 12, 17),
            stop_denom_mode='end_period',
        )), patch(module + '.check_temperature_completeness', return_value=(False, [], [], 31)):
            month_plans, period_plans = compute_period_and_month_plans(
                db, date(2026, 12, 1), date(2026, 12, 15), north_three_scope='exclude'
            )

        area_5 = 2510.0
        area_5_net = 2500.0
        self.assertAlmostEqual(month_plans[('Group', 'consumption_std_coal')], 100000.0, places=2)
        self.assertAlmostEqual(month_plans[('Group', 'rate_std_coal_per_heat')], round(100000.0 / area_5, 4), places=4)
        self.assertAlmostEqual(month_plans[('Group', 'rate_heat_per_10k_m2')], round((1200000.0 + 200000.0 + 8000.0) / area_5, 4), places=4)
        # 集团电单耗剔除研究院 (170 万kWh 与 10 万㎡)
        self.assertAlmostEqual(month_plans[('Group', 'rate_power_per_10k_m2')], round(600.0 * 10000.0 / area_5_net, 4), places=4)
        # 缺补水分子计划时留空，不得回退原 8 家 Group 水单耗 71.28
        self.assertNotIn(('Group', 'rate_water_per_10k_m2'), month_plans)
        self.assertNotIn(('Group', 'rate_water_per_10k_m2'), period_plans)

    def test_export_xlsx_endpoint_forwards_scope_and_keeps_default_filename(self):
        """export-xlsx 接口应透传 north_three_scope 参数，且默认下载文件名保持原样。"""
        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)
        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Global_admin')

        fake_stream = io.BytesIO(b'xlsx-bytes')
        with patch('backend.projects.daily_report_25_26.api.period_report.SessionLocal'), \
                patch('backend.projects.daily_report_25_26.api.period_report.generate_period_report_xlsx', return_value=fake_stream) as mock_gen:
            res = client.get('/period-report/export-xlsx?start=2026-12-12&end=2026-12-18&include_prev=true&north_three_scope=exclude')
            self.assertEqual(res.status_code, 200)
            self.assertEqual(mock_gen.call_args.kwargs.get('north_three_scope'), 'exclude')
            cd = res.headers.get('content-disposition', '')
            self.assertIn('2026-12-12_2026-12-18_', cd)
            self.assertNotIn('%E4%B8%8D%E5%90%AB%E5%8C%97%E9%83%A8', cd)

    def test_compute_period_plans_backfills_station_heat_for_special_plants(self):
        """站内耗热量计划值：补齐庄河、研究院（等于供热量）及含三家口径下的北部三家（供热量-高温水销售量），并同步重算集团汇总。"""
        module = 'backend.projects.daily_report_25_26.services.period_report_export'
        plan_rows = [
            {'company': 'GongRe', 'item': 'consumption_station_heat', 'value': 1000.0, 'unit': 'GJ'},
            {'company': 'ZhuangHe', 'item': 'amount_heat_supply', 'value': 200.0, 'unit': 'GJ'},
            {'company': 'YanJiuYuan', 'item': 'amount_heat_supply', 'value': 10.0, 'unit': 'GJ'},
            {'company': 'JinZhou', 'item': 'amount_heat_supply', 'value': 500.0, 'unit': 'GJ'},
            {'company': 'JinZhou', 'item': 'amount_hot_water_sales', 'value': 20.0, 'unit': 'GJ'},
            {'company': 'BeiFang', 'item': 'amount_heat_supply', 'value': 300.0, 'unit': 'GJ'},
            {'company': 'BeiFang', 'item': 'amount_hot_water_sales', 'value': 10.0, 'unit': 'GJ'},
            {'company': 'JinPu', 'item': 'amount_heat_supply', 'value': 100.0, 'unit': 'GJ'},
            {'company': 'JinPu', 'item': 'amount_hot_water_sales', 'value': 5.0, 'unit': 'GJ'},
        ]
        db = MagicMock()

        def fake_execute(sql_obj, params=None):
            m = MagicMock()
            if 'paln_and_real_month_data' in str(sql_obj):
                m.mappings.return_value.all.return_value = plan_rows
            else:
                m.mappings.return_value.all.return_value = []
            return m

        db.execute.side_effect = fake_execute
        from backend.services.heating_metrics.unit_scope import UnitScopePolicy

        # 1. 不含北部三家（可比模式）：仅补齐庄河与研究院，Group = 1000 + 200 + 10
        with patch(module + '.resolve_scope_policy', return_value=UnitScopePolicy(
            global_mode='comparable', effective_mode='comparable',
            cutoff_date=date(2026, 12, 17), stop_denom_mode='end_period',
        )), patch(module + '.check_temperature_completeness', return_value=(False, [], [], 31)):
            m_excl, p_excl = compute_period_and_month_plans(
                db, date(2026, 12, 1), date(2026, 12, 31), north_three_scope='exclude'
            )
        self.assertAlmostEqual(m_excl[('ZhuangHe', 'consumption_station_heat')], 200.0, places=2)
        self.assertAlmostEqual(m_excl[('YanJiuYuan', 'consumption_station_heat')], 10.0, places=2)
        self.assertAlmostEqual(m_excl[('ZhuChengQu', 'consumption_station_heat')], 1000.0, places=2)
        self.assertAlmostEqual(m_excl[('Group', 'consumption_station_heat')], 1210.0, places=2)
        self.assertAlmostEqual(p_excl[('Group', 'consumption_station_heat')], 1210.0, places=2)
        self.assertNotIn(('JinZhou', 'consumption_station_heat'), m_excl)

        # 2. 含北部三家（正常模式）：同步补齐金州/北方/金普，Group = 1210 + 480 + 290 + 95
        with patch(module + '.resolve_scope_policy', return_value=UnitScopePolicy(
            global_mode='normal', effective_mode='normal',
            cutoff_date=None, stop_denom_mode='end_period',
        )), patch(module + '.check_temperature_completeness', return_value=(False, [], [], 31)):
            m_incl, p_incl = compute_period_and_month_plans(
                db, date(2026, 12, 1), date(2026, 12, 31), north_three_scope='include'
            )
        self.assertAlmostEqual(m_incl[('ZhuangHe', 'consumption_station_heat')], 200.0, places=2)
        self.assertAlmostEqual(m_incl[('YanJiuYuan', 'consumption_station_heat')], 10.0, places=2)
        self.assertAlmostEqual(m_incl[('JinZhou', 'consumption_station_heat')], 480.0, places=2)
        self.assertAlmostEqual(m_incl[('BeiFang', 'consumption_station_heat')], 290.0, places=2)
        self.assertAlmostEqual(m_incl[('JinPu', 'consumption_station_heat')], 95.0, places=2)
        self.assertAlmostEqual(m_incl[('ZhuChengQu', 'consumption_station_heat')], 1000.0, places=2)
        self.assertAlmostEqual(m_incl[('Group', 'consumption_station_heat')], 2075.0, places=2)
        self.assertAlmostEqual(p_incl[('Group', 'consumption_station_heat')], 2075.0, places=2)

    def test_export_xlsx_recomputes_gongre_net_complaints_from_kdocs_across_all_sheets(self):
        """26-27 底表覆盖范围内：Sheet 1/6/7/8 的供热公司、主城区、集团净投诉量及万㎡净投诉量联动重算，2025 同期保持原库值。"""
        module = 'backend.projects.daily_report_25_26.services.period_report_export'
        start, end = date(2026, 11, 8), date(2026, 11, 14)
        fake_kdocs = {
            'ok': True,
            'daily_counts': {
                date(2026, 11, 2): 3,  # 第1周 (11.01~11.07)
                date(2026, 11, 9): 2,  # 本期 (11.08~11.14)
                date(2026, 11, 12): 1, # 本期 (11.08~11.14)
            },
            'min_date': date(2026, 11, 1),
            'max_date': date(2026, 11, 14),
            'filename': 'fake_12345.xlsx',
            'note': '主城区/供热公司净投诉量已按12345底表重算(2026-11-01~2026-11-14，去年同期沿用库值)',
        }
        area_rows = [
            {'company': 'GongRe', 'value': 2000.0},
            {'company': 'ZhuangHe', 'value': 400.0},
            {'company': 'YanJiuYuan', 'value': 100.0},
        ]
        db = MagicMock()

        def fake_execute(sql_obj, params=None):
            m = MagicMock()
            if 'constant_data' in str(sql_obj):
                m.mappings.return_value.all.return_value = area_rows
            else:
                m.mappings.return_value.all.return_value = []
            return m

        db.execute.side_effect = fake_execute

        def fake_analysis(company, keys, s, e, **kwargs):
            # 模拟数据库原值：2026 期间供热公司有旧值 9（应被 KDocs 覆盖），2025 同期值为 5（应保留）
            if s.year == 2025:
                base = 5.0 if company in ('GongRe', 'ZhuChengQu', 'Group') else 0.0
                return {
                    'amount_daily_net_complaints': {'value_biz_date': base},
                    'amount_daily_net_complaints_per_10k_m2': {'value_biz_date': base / 2000.0 if base else 0.0},
                }
            if company == 'ZhuangHe':
                return {
                    'amount_daily_net_complaints': {'value_biz_date': 4.0},
                    'amount_daily_net_complaints_per_10k_m2': {'value_biz_date': 4.0 / 400.0},
                }
            if company == 'GongRe':
                return {
                    'amount_daily_net_complaints': {'value_biz_date': 9.0},
                    'amount_daily_net_complaints_per_10k_m2': {'value_biz_date': 9.0 / 2000.0},
                }
            if company == 'ZhuChengQu':
                return {
                    'amount_daily_net_complaints': {'value_biz_date': 9.0},
                    'amount_daily_net_complaints_per_10k_m2': {'value_biz_date': 9.0 / 2000.0},
                }
            if company == 'Group':
                return {
                    'amount_daily_net_complaints': {'value_biz_date': 13.0},
                    'amount_daily_net_complaints_per_10k_m2': {'value_biz_date': 13.0 / 2500.0},
                }
            return {}

        from backend.services.heating_metrics.unit_scope import UnitScopePolicy
        with patch(module + '.resolve_scope_policy', return_value=UnitScopePolicy(
            global_mode='comparable', effective_mode='comparable',
            cutoff_date=date(2026, 12, 17), stop_denom_mode='end_period',
        )), patch(module + '._load_kdocs_gongre_net_complaints', return_value=fake_kdocs), \
                patch(module + '.HeatingAnalysisEngine') as analysis, \
                patch(module + '.compute_period_and_month_plans', return_value=({}, {})), \
                patch(module + '.compute_period_weather', return_value={}), \
                patch(module + '.DailyDashboardEngine') as daily:
            analysis.return_value.compute_analysis_rows.side_effect = fake_analysis
            daily.return_value.compute_temperature_data.return_value = []

            wb = openpyxl.load_workbook(generate_period_report_xlsx(db, start, end, include_prev=True, north_three_scope='exclude'))

        # Sheet 1：本期[6]=3/7, 同期[7]=5, 上期[10]=3/7, 当月累计[17]=6/10
        ws1 = wb['指标对标全景总表']
        self.assertIn('已按12345底表重算', ws1['A1'].value)
        headers1 = list(ws1.values)[1]
        self.assertEqual(
            headers1[6:],
            (
                '本期实际值', '同期实际值', '同比增减', '同比增幅',
                '上期实际值', '环比增减', '环比增幅',
                '期间计划分解测算', '期间计划完成率', '期间计划进度偏差',
                '月度计划值', '当月累计实际值', '月计划完成率', '月计划偏差',
            ),
        )
        s1_rows = list(ws1.values)[2:]
        gr_s1 = next(r for r in s1_rows if r[0] == 'GongRe' and r[3] == 'amount_daily_net_complaints')
        grp_s1 = next(r for r in s1_rows if r[0] == 'Group' and r[3] == 'amount_daily_net_complaints')
        grp_rate_s1 = next(r for r in s1_rows if r[0] == 'Group' and r[3] == 'amount_daily_net_complaints_per_10k_m2')
        self.assertEqual((gr_s1[6], gr_s1[7], gr_s1[10], gr_s1[17]), (3.0, 5.0, 3.0, 6.0))
        self.assertEqual((grp_s1[6], grp_s1[7], grp_s1[10], grp_s1[17]), (7.0, 5.0, 7.0, 10.0))
        self.assertAlmostEqual(grp_rate_s1[6], 7.0 / 2500.0, places=6)

        # Sheet 6：当月累计供热=6, 集团=10
        ws6 = wb['当月累计与月计划对标']
        self.assertIn('已按12345底表重算', ws6['A1'].value)
        s6_rows = list(ws6.values)[2:]
        gr_s6 = next(r for r in s6_rows if r[5] == 'GongRe' and r[8] == 'amount_daily_net_complaints')
        grp_s6 = next(r for r in s6_rows if r[5] == 'Group' and r[8] == 'amount_daily_net_complaints')
        self.assertEqual(gr_s6[11], 6.0)
        self.assertEqual(grp_s6[11], 10.0)

        # Sheet 7：第1周 (11.01~11.07) 供热=3, 集团=7；本期 (11.08~11.14) 供热=3, 集团=7
        ws7 = wb['历周精选指标趋势']
        self.assertIn('已按12345底表重算', ws7['A1'].value)
        s7_rows = list(ws7.values)[2:]
        w1_gr = next(r for r in s7_rows if r[0] == '第1周' and r[5] == 'GongRe' and r[8] == 'amount_daily_net_complaints')
        w1_grp = next(r for r in s7_rows if r[0] == '第1周' and r[5] == 'Group' and r[8] == 'amount_daily_net_complaints')
        w2_gr = next(r for r in s7_rows if '本期' in r[0] and r[5] == 'GongRe' and r[8] == 'amount_daily_net_complaints')
        self.assertEqual((w1_gr[11], w1_grp[11], w2_gr[11]), (3.0, 7.0, 3.0))

        # Sheet 8：逐日宽表 2026-11-09 供热=2, 集团=6；2026-11-10 供热=0, 集团=4
        ws8 = wb['每日分主体指标宽表']
        self.assertIn('已按12345底表重算', ws8['A1'].value)
        headers8 = list(ws8.values)[1]
        net_col = headers8.index('当日净投诉量(件)')
        s8_rows = list(ws8.values)[2:]
        d09_gr = next(r for r in s8_rows if r[0] == '2026-11-09' and r[1] == 'GongRe')
        d09_grp = next(r for r in s8_rows if r[0] == '2026-11-09' and r[1] == 'Group')
        d10_gr = next(r for r in s8_rows if r[0] == '2026-11-10' and r[1] == 'GongRe')
        self.assertEqual((d09_gr[net_col], d09_grp[net_col], d10_gr[net_col]), (2.0, 6.0, 0.0))

    def test_export_zhuchengqu_only_network_loss_and_supply_metrics(self):
        """验证导出 XLSX 在 Sheet 1/6/7/8 仅为主城区口径新增 9 项供汽/首站/低真空/网损指标及百分比格式与 None 保护。"""
        module = 'backend.projects.daily_report_25_26.services.period_report_export'
        start, end = date(2026, 11, 8), date(2026, 11, 14)
        db = MagicMock()
        db.execute.return_value.mappings.return_value.all.return_value = []

        zc_specs = [
            ('amount_steam_supply', '供汽量', '吨', 1200.0, 1000.0),
            ('amount_first_station_heat_supply', '首站供热量', 'GJ', 50000.0, 48000.0),
            ('amount_low_vacuum_heat_supply', '低真空供热量', 'GJ', 8000.0, 0.0),
            ('amount_steam_network_loss', '汽网网损量', '吨', 60.0, 50.0),
            ('amount_high_temp_water_network_loss', '高温水网网损量', 'GJ', 1000.0, 960.0),
            ('amount_low_temp_water_network_loss', '低温水网网损量', 'GJ', 240.0, 0.0),
            ('rate_steam_network_loss', '汽网网损率', '%', 0.05, 0.05),
            ('rate_high_temp_water_network_loss', '高温水网网损率', '%', 0.02, 0.02),
            ('rate_low_temp_water_network_loss', '低温水网网损率', '%', 0.03, None),
        ]
        zc_keys = [s[0] for s in zc_specs]
        zc_key_set = set(zc_keys)
        rate_keys = {
            'rate_steam_network_loss',
            'rate_high_temp_water_network_loss',
            'rate_low_temp_water_network_loss',
        }

        def fake_analysis(company, keys, s, e, **kwargs):
            # 对非主城区主体刻意返回干扰值，验证过滤逻辑完全生效
            if company != 'ZhuChengQu':
                return {
                    k: {'value_biz_date': 999.0, 'value_peer_date': 888.0}
                    for k in zc_keys
                    if k in keys
                }
            idx = 4 if s.year == 2025 else 3
            return {
                spec[0]: {'value_biz_date': spec[idx], 'value_peer_date': spec[4]}
                for spec in zc_specs
                if spec[0] in keys
            }

        with patch(module + '._load_kdocs_gongre_net_complaints', return_value={'ok': False, 'note': ''}), \
                patch(module + '.HeatingAnalysisEngine') as analysis, \
                patch(module + '.compute_period_and_month_plans', return_value=({}, {})), \
                patch(module + '.compute_period_weather', return_value={}), \
                patch(module + '.DailyDashboardEngine') as daily:
            analysis.return_value.compute_analysis_rows.side_effect = fake_analysis
            daily.return_value.compute_temperature_data.return_value = []

            wb = openpyxl.load_workbook(
                generate_period_report_xlsx(db, start, end, include_prev=False, north_three_scope='include')
            )

        # 1. Sheet 1 指标对标全景总表
        ws1 = wb['指标对标全景总表']
        rows1 = list(ws1.iter_rows(min_row=3, values_only=True))
        zc_rows1 = [r for r in rows1 if r[0] == 'ZhuChengQu' and r[3] in zc_key_set]
        non_zc_rows1 = [r for r in rows1 if r[0] != 'ZhuChengQu' and r[3] in zc_key_set]
        self.assertEqual([r[3] for r in zc_rows1], zc_keys)
        self.assertEqual(non_zc_rows1, [])
        for r, (key, cn, unit, curr_v, sync_v) in zip(zc_rows1, zc_specs):
            self.assertEqual((r[4], r[5]), (cn, unit))
            self.assertAlmostEqual(r[6], curr_v, places=4)
            if sync_v is None:
                self.assertIsNone(r[7])
                self.assertIsNone(r[8])
                self.assertIsNone(r[9])
            else:
                self.assertAlmostEqual(r[7], sync_v, places=4)
        for excel_r_idx in range(3, ws1.max_row + 1):
            if ws1.cell(excel_r_idx, 1).value == 'ZhuChengQu' and ws1.cell(excel_r_idx, 4).value in rate_keys:
                self.assertEqual(ws1.cell(excel_r_idx, 7).number_format, '0.00%')
                if ws1.cell(excel_r_idx, 4).value != 'rate_low_temp_water_network_loss':
                    self.assertEqual(ws1.cell(excel_r_idx, 8).number_format, '0.00%')
                    self.assertEqual(ws1.cell(excel_r_idx, 9).number_format, '+0.00%;-0.00%;0.00%')
                else:
                    self.assertIsNone(ws1.cell(excel_r_idx, 8).value)
                    self.assertIsNone(ws1.cell(excel_r_idx, 9).value)
                    self.assertEqual(ws1.cell(excel_r_idx, 9).number_format, 'General')

        # 2. Sheet 6 当月累计与月计划对标
        ws6 = wb['当月累计与月计划对标']
        rows6 = list(ws6.iter_rows(min_row=3, values_only=True))
        zc_rows6 = [r for r in rows6 if r[5] == 'ZhuChengQu' and r[8] in zc_key_set]
        non_zc_rows6 = [r for r in rows6 if r[5] != 'ZhuChengQu' and r[8] in zc_key_set]
        self.assertEqual([r[8] for r in zc_rows6], zc_keys)
        self.assertEqual(non_zc_rows6, [])
        for excel_r_idx in range(3, ws6.max_row + 1):
            if ws6.cell(excel_r_idx, 6).value == 'ZhuChengQu' and ws6.cell(excel_r_idx, 9).value in rate_keys:
                self.assertEqual(ws6.cell(excel_r_idx, 12).number_format, '0.00%')
                if ws6.cell(excel_r_idx, 9).value != 'rate_low_temp_water_network_loss':
                    self.assertEqual(ws6.cell(excel_r_idx, 18).number_format, '+0.00%;-0.00%;0.00%')
                else:
                    self.assertIsNone(ws6.cell(excel_r_idx, 18).value)

        # 3. Sheet 7 历周精选指标趋势
        ws7 = wb['历周精选指标趋势']
        rows7 = list(ws7.iter_rows(min_row=3, values_only=True))
        non_zc_rows7 = [r for r in rows7 if r[5] != 'ZhuChengQu' and r[8] in zc_key_set]
        self.assertEqual(non_zc_rows7, [])
        for week_label in ('第1周', '第2周(本期)'):
            wk_zc = [r for r in rows7 if r[0] == week_label and r[5] == 'ZhuChengQu' and r[8] in zc_key_set]
            self.assertEqual([r[8] for r in wk_zc], zc_keys)
        for excel_r_idx in range(3, ws7.max_row + 1):
            if ws7.cell(excel_r_idx, 6).value == 'ZhuChengQu' and ws7.cell(excel_r_idx, 9).value in rate_keys:
                self.assertEqual(ws7.cell(excel_r_idx, 12).number_format, '0.00%')
                if ws7.cell(excel_r_idx, 9).value != 'rate_low_temp_water_network_loss':
                    self.assertEqual(ws7.cell(excel_r_idx, 13).number_format, '0.00%')
                    self.assertEqual(ws7.cell(excel_r_idx, 14).number_format, '+0.00%;-0.00%;0.00%')
                else:
                    self.assertIsNone(ws7.cell(excel_r_idx, 13).value)

        # 4. Sheet 8 每日分主体指标宽表
        ws8 = wb['每日分主体指标宽表']
        headers8 = list(ws8.values)[1]
        expected_tail_headers = tuple(f'{cn}({unit})' for _, cn, unit, _, _ in zc_specs)
        self.assertEqual(headers8[-9:], expected_tail_headers)
        rows8 = list(ws8.iter_rows(min_row=3, values_only=True))
        self.assertEqual(len(rows8), 140)
        tail_start_col = len(headers8) - 8  # 1-indexed first of the 9 tail columns
        for excel_r_idx in range(3, ws8.max_row + 1):
            comp_code = ws8.cell(excel_r_idx, 2).value
            if comp_code == 'ZhuChengQu':
                day_str = str(ws8.cell(excel_r_idx, 1).value)
                expected_steam = 1000.0 if day_str.startswith('2025-') else 1200.0
                self.assertAlmostEqual(ws8.cell(excel_r_idx, tail_start_col).value, expected_steam, places=2)
                self.assertEqual(ws8.cell(excel_r_idx, tail_start_col + 6).number_format, '0.00%')
                self.assertEqual(ws8.cell(excel_r_idx, tail_start_col + 7).number_format, '0.00%')
                # 本期日 2026-11-xx 低温水网损率为 0.03，同期日为 None
                low_cell = ws8.cell(excel_r_idx, tail_start_col + 8)
                if day_str.startswith('2025-'):
                    self.assertIsNone(low_cell.value)
                else:
                    self.assertAlmostEqual(low_cell.value, 0.03, places=4)
                    self.assertEqual(low_cell.number_format, '0.00%')
            else:
                for col_i in range(tail_start_col, tail_start_col + 9):
                    self.assertIsNone(ws8.cell(excel_r_idx, col_i).value)

    def test_export_xlsx_split_beihai_and_weekly_heat_efficiency_metrics(self):
        """split_beihai=True 时：四张表紧跟 BeiHai 输出两子口径，计划/非拥有指标留空，经营指标与热效率置 0 并闭合，Sheet 7 新增供热量与全厂热效率。"""
        module = 'backend.projects.daily_report_25_26.services.period_report_export'
        start, end = date(2026, 11, 8), date(2026, 11, 14)
        db = MagicMock()
        db.execute.return_value.mappings.return_value.all.return_value = []

        def fake_analysis(company, keys, s, e, **kwargs):
            if company == 'BeiHai':
                return {
                    'amount_heat_supply': {'value_biz_date': 45000.0},
                    'amount_power_generation': {'value_biz_date': 120.0},
                    'amount_power_sales': {'value_biz_date': 70.0},
                    'eco_power_supply_income': {'value_biz_date': 23.1},
                    'eco_inner_heat_supply_income': {'value_biz_date': 225.0},
                    'eco_direct_income': {'value_biz_date': 248.1},
                    'eco_marginal_profit': {'value_biz_date': 50.0},
                    'eco_coal_cost': {'value_biz_date': 180.0},
                    'eco_purchased_water_cost': {'value_biz_date': 18.1},
                    'rate_overall_efficiency': {'value_biz_date': 0.85},
                }
            if company == 'BeiHai_co_generation_Sheet':
                return {
                    'amount_heat_supply': {'value_biz_date': 20000.0},
                    'amount_power_generation': {'value_biz_date': 120.0},
                    'amount_power_sales': {'value_biz_date': 70.0},
                    'eco_power_supply_income': {'value_biz_date': 23.1},
                    'eco_inner_heat_supply_income': {'value_biz_date': 100.0},
                    'eco_direct_income': {'value_biz_date': 123.1},
                    'eco_marginal_profit': {'value_biz_date': 20.0},
                    'eco_coal_cost': {'value_biz_date': 90.0},
                    'eco_purchased_water_cost': {'value_biz_date': 13.1},
                    'rate_overall_efficiency': {'value_biz_date': 0.80},
                }
            if company == 'BeiHai_water_boiler_Sheet':
                # 刻意缺失发电/售电/售电收入/天然气成本/热效率（模拟停炉），验证非拥有项留空、经营与热效率置 0
                return {
                    'amount_heat_supply': {'value_biz_date': 25000.0},
                    'eco_inner_heat_supply_income': {'value_biz_date': 125.0},
                    'eco_direct_income': {'value_biz_date': 125.0},
                    'eco_marginal_profit': {'value_biz_date': 30.0},
                    'eco_coal_cost': {'value_biz_date': 90.0},
                    'eco_purchased_water_cost': {'value_biz_date': 5.0},
                }
            return {'amount_heat_supply': {'value_biz_date': 1000.0}, 'rate_overall_efficiency': {'value_biz_date': 0.82}}

        def fake_plans(_db, s, e, **kwargs):
            return {('BeiHai', 'amount_heat_supply'): 100000.0}, {('BeiHai', 'amount_heat_supply'): 20000.0}

        from backend.services.heating_metrics.unit_scope import UnitScopePolicy
        with patch(module + '.resolve_scope_policy', return_value=UnitScopePolicy(
            global_mode='comparable', effective_mode='comparable',
            cutoff_date=date(2026, 12, 17), stop_denom_mode='end_period',
        )), patch(module + '._load_kdocs_gongre_net_complaints', return_value={'ok': False, 'note': ''}), \
                patch(module + '.HeatingAnalysisEngine') as analysis, \
                patch(module + '.compute_period_and_month_plans', side_effect=fake_plans), \
                patch(module + '.compute_period_weather', return_value={}), \
                patch(module + '.DailyDashboardEngine') as daily:
            analysis.return_value.compute_analysis_rows.side_effect = fake_analysis
            daily.return_value.compute_temperature_data.return_value = []

            wb = openpyxl.load_workbook(
                generate_period_report_xlsx(db, start, end, include_prev=False, north_three_scope='exclude', split_beihai=True)
            )

        expected_order = [
            'Group', 'ZhuChengQu', 'BeiHai',
            'BeiHai_co_generation_Sheet', 'BeiHai_water_boiler_Sheet',
            'XiangHai', 'GongRe', 'ZhuangHe', 'YanJiuYuan',
        ]

        # 1. Sheet 1 主体顺序、文案、空值/置0/计划留空
        ws1 = wb['指标对标全景总表']
        self.assertIn('不含北部三家单位（可比模式，9家主体·含北海拆分）', ws1['A1'].value)
        rows1 = list(ws1.iter_rows(min_row=3, values_only=True))
        s1_codes_ordered = []
        for r in rows1:
            if r[0] and r[0] not in s1_codes_ordered:
                s1_codes_ordered.append(r[0])
        self.assertEqual(s1_codes_ordered, expected_order)

        def _r1(code, key):
            return next(r for r in rows1 if r[0] == code and r[3] == key)

        # 计划列留空（has_prev=False 时：10..13 为期间计划/月计划，14 为当月累计实际值，15..16 为月计划完成率/偏差）
        for sub_code, expected_mtd in (
            ('BeiHai_co_generation_Sheet', 20000.0),
            ('BeiHai_water_boiler_Sheet', 25000.0),
        ):
            heat_r = _r1(sub_code, 'amount_heat_supply')
            self.assertEqual(heat_r[10:14], (None, None, None, None))
            self.assertAlmostEqual(heat_r[14], expected_mtd, places=2)
            self.assertEqual(heat_r[15:17], (None, None))
            # 非拥有生产/单耗/投诉指标留空（同比增减与增幅也为空）
            for blank_key in (
                'amount_hot_water_sales', 'amount_steam_sales',
                'amount_industrial_commercial_heat_sales', 'consumption_total_network_fill_water',
                'rate_heat_per_10k_m2', 'amount_daily_net_complaints',
            ):
                br = _r1(sub_code, blank_key)
                self.assertIsNone(br[6], f'{sub_code}.{blank_key} 本期应为空')
                self.assertIsNone(br[7], f'{sub_code}.{blank_key} 同期应为空')
                self.assertIsNone(br[8], f'{sub_code}.{blank_key} 同比增减应为空')
            # 经营指标与热效率均置 0 或实数（绝不为 None）
            for zero_or_val_key in (
                'eco_direct_income', 'eco_total_cost', 'eco_marginal_profit',
                'eco_power_supply_income', 'eco_heating_supply_income',
                'eco_natural_gas_cost', 'rate_overall_efficiency',
            ):
                zr = _r1(sub_code, zero_or_val_key)
                self.assertIsNotNone(zr[6], f'{sub_code}.{zero_or_val_key} 不应为空')

        # 水炉发电量、售电量留空；售电收入、热效率（停炉缺值）置 0
        self.assertIsNone(_r1('BeiHai_water_boiler_Sheet', 'amount_power_generation')[6])
        self.assertIsNone(_r1('BeiHai_water_boiler_Sheet', 'amount_power_sales')[6])
        self.assertEqual(_r1('BeiHai_water_boiler_Sheet', 'eco_power_supply_income')[6], 0.0)
        self.assertEqual(_r1('BeiHai_water_boiler_Sheet', 'rate_overall_efficiency')[6], 0.0)
        # 财务与供热量闭合校验：热电联产 + 水炉 == 北海热电厂
        for k in ('amount_heat_supply', 'eco_direct_income', 'eco_total_cost', 'eco_marginal_profit'):
            self.assertAlmostEqual(
                _r1('BeiHai_co_generation_Sheet', k)[6] + _r1('BeiHai_water_boiler_Sheet', k)[6],
                _r1('BeiHai', k)[6],
                places=4,
            )

        # 2. Sheet 6 主体数量与计划留空
        ws6 = wb['当月累计与月计划对标']
        rows6 = list(ws6.iter_rows(min_row=3, values_only=True))
        self.assertEqual({r[5] for r in rows6 if r[5]}, set(expected_order))
        wb_heat6 = next(r for r in rows6 if r[5] == 'BeiHai_water_boiler_Sheet' and r[8] == 'amount_heat_supply')
        self.assertIsNone(wb_heat6[12])  # 月度计划值留空
        wb_gen6 = next(r for r in rows6 if r[5] == 'BeiHai_water_boiler_Sheet' and r[8] == 'amount_power_generation')
        self.assertIsNone(wb_gen6[11])

        # 3. Sheet 7 包含新增的供热量与全厂热效率，并校验百分比格式
        ws7 = wb['历周精选指标趋势']
        rows7 = list(ws7.iter_rows(min_row=3, values_only=True))
        self.assertEqual({r[5] for r in rows7 if r[5]}, set(expected_order))
        co_heat7 = next(r for r in rows7 if r[0] == '第2周(本期)' and r[5] == 'BeiHai_co_generation_Sheet' and r[8] == 'amount_heat_supply')
        self.assertAlmostEqual(co_heat7[11], 20000.0, places=2)
        co_eff7_idx = next(
            idx for idx in range(3, ws7.max_row + 1)
            if ws7.cell(idx, 1).value == '第2周(本期)'
            and ws7.cell(idx, 6).value == 'BeiHai_co_generation_Sheet'
            and ws7.cell(idx, 9).value == 'rate_overall_efficiency'
        )
        self.assertAlmostEqual(ws7.cell(co_eff7_idx, 12).value, 0.80, places=4)
        self.assertEqual(ws7.cell(co_eff7_idx, 12).number_format, '0.00%')
        wb_eff7 = next(r for r in rows7 if r[0] == '第2周(本期)' and r[5] == 'BeiHai_water_boiler_Sheet' and r[8] == 'rate_overall_efficiency')
        self.assertEqual(wb_eff7[11], 0.0)

        # 4. Sheet 8 每日宽表行数 = 14 天 × 9 主体 = 126 行
        ws8 = wb['每日分主体指标宽表']
        rows8 = list(ws8.iter_rows(min_row=3, values_only=True))
        self.assertEqual(len(rows8), 126)
        headers8 = list(ws8.values)[1]
        gen_col = headers8.index('发电量(万kWh)')
        eff_col = headers8.index('全厂热效率(%)')
        wb_d_row = next(r for r in rows8 if r[0] == '2026-11-08' and r[1] == 'BeiHai_water_boiler_Sheet')
        self.assertIsNone(wb_d_row[gen_col])
        self.assertEqual(wb_d_row[eff_col], 0.0)

        # 5. 路由参数 split_beihai 透传校验
        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)
        app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(group='Global_admin')
        with patch('backend.projects.daily_report_25_26.api.period_report.SessionLocal'), \
                patch('backend.projects.daily_report_25_26.api.period_report.generate_period_report_xlsx', return_value=io.BytesIO(b'xlsx')) as mock_gen:
            res = client.get('/period-report/export-xlsx?start=2026-12-18&end=2026-12-24&split_beihai=true&north_three_scope=exclude')
            self.assertEqual(res.status_code, 200)
            self.assertIs(mock_gen.call_args.kwargs.get('split_beihai'), True)
            self.assertEqual(mock_gen.call_args.kwargs.get('north_three_scope'), 'exclude')
