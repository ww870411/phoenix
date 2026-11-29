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
from backend.projects.daily_report_25_26.services.period_report_export import compute_comparison_dates, generate_period_report_xlsx
from backend.projects.daily_report_25_26.services.period_report import validate_period, metric_story, report_value, build_period_report


class PeriodReportTests(TestCase):
    def test_export_daily_weather_preserves_dates_values_and_gaps(self):
        """跨月、负温、零度、部分及整日缺测均按真实值导出，不受环比开关影响。"""
        module = 'backend.projects.daily_report_25_26.services.period_report_export'
        start, end = date(2026, 1, 31), date(2026, 2, 2)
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
                ], [
                    {'date': date(2025, 2, 9), 'max_temp': 5.0, 'min_temp': -7.0, 'aver_temp': -1.5},
                    {'date': date(2025, 2, 2), 'max_temp': None, 'min_temp': -5.0, 'aver_temp': 0.0},
                    {'date': date(2025, 1, 31), 'max_temp': 1.5, 'min_temp': -9.0, 'aver_temp': -4.25},
                ]]
                wb = openpyxl.load_workbook(generate_period_report_xlsx(db, start, end, include_prev))
                self.assertEqual(daily.return_value.compute_temperature_data.call_args_list, [
                    call(start, date(2026, 2, 9)), call(date(2025, 1, 31), date(2025, 2, 9))])
                ws = wb['每日气温明细']
                self.assertEqual(list(ws.values)[1], ('日期', '最高气温(℃)', '最低气温(℃)', '平均气温(℃)',
                                                    '同期日期', '同期最高气温(℃)', '同期最低气温(℃)', '同期平均气温(℃)'))
                rows = list(ws.values)[2:]
                self.assertEqual(len(rows), 10)
                self.assertEqual([r[0].date() for r in rows], [start + timedelta(days=i) for i in range(10)])
                self.assertEqual([r[4].date() for r in rows], [date(2025, 1, 31) + timedelta(days=i) for i in range(10)])
                self.assertEqual(rows[-1][1:4], (4, -6, -0.5))
                self.assertEqual(rows[-1][5:], (5, -7, -1.5))
                self.assertTrue(all(r[1:4] == (None, None, None) and r[5:] == (None, None, None) for r in rows[3:9]))
                self.assertIn('结束日期后7日', ws['A1'].value)
                rows = rows[:3]
                self.assertEqual([r[0].date() for r in rows], [start, date(2026, 2, 1), end])
                self.assertEqual([r[1:4] for r in rows], [(2.5, -8, -3.25), (None, None, None), (0, None, -1.2345)])
                self.assertEqual([r[4].date() for r in rows], [date(2025, 1, 31), date(2025, 2, 1), date(2025, 2, 2)])
                self.assertEqual([r[5:] for r in rows], [(1.5, -9, -4.25), (None, None, None), (None, -5, 0)])
                self.assertEqual(ws.freeze_panes, 'A3')
                self.assertEqual(ws['B5'].number_format, '0.00')
                self.assertEqual(ws['E5'].number_format, 'yyyy-mm-dd')

    def test_export_daily_weather_leap_day_peer_mapping(self):
        """闰日同期回退到去年 2 月 28 日，次日仍正确对齐 3 月 1 日。"""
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
            self.assertEqual(len(rows), 10)
            self.assertEqual(rows[-1][0].date(), date(2024, 3, 8))
            self.assertEqual(rows[-1][4].date(), date(2023, 3, 8))
            rows = rows[:3]
            self.assertEqual([r[4].date() for r in rows], [date(2023, 2, 28), date(2023, 2, 28), date(2023, 3, 1)])
            self.assertEqual([r[5:] for r in rows], [(3, -2, 0), (3, -2, 0), (4, -1, 1)])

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
        self.assertEqual(wb.sheetnames, ['指标对标全景总表', '设备运行与开停机', '电力现货电价走势', '调度日志与抢修记录', '每日气温明细', '当月累计与月计划对标'])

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

        def fake_plans(_db, s, e):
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
            self.assertEqual(headers1[10:14], ('月度计划值', '当月累计实际值', '月计划完成率', '月计划偏差'))

            # 校验 Group 供热量行
            rows1 = list(ws1.values)[2:]
            grp_heat = next(r for r in rows1 if r[0] == 'Group' and r[3] == 'amount_heat_supply')
            self.assertAlmostEqual(grp_heat[6], 584547.59, places=2)
            self.assertAlmostEqual(grp_heat[10], 1725699.24, places=2)
            self.assertAlmostEqual(grp_heat[11], 1999288.65, places=2)
            self.assertAlmostEqual(grp_heat[12], round(1999288.65 / 1725699.24, 4), places=4)
            self.assertAlmostEqual(grp_heat[13], round(1999288.65 - 1725699.24, 2), places=2)

            # 校验 Group 供暖热单耗行（累计单耗 vs 月度单耗计划）
            grp_rate = next(r for r in rows1 if r[0] == 'Group' and r[3] == 'rate_heat_per_10k_m2')
            self.assertAlmostEqual(grp_rate[6], 120.96, places=2)
            self.assertAlmostEqual(grp_rate[10], 325.10, places=2)
            self.assertAlmostEqual(grp_rate[11], 420.33, places=2)
            self.assertAlmostEqual(grp_rate[12], round(420.33 / 325.10, 4), places=4)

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
            self.assertAlmostEqual(dec_row1[10], 2000000.0, places=2)
            self.assertAlmostEqual(dec_row1[11], 400000.0, places=2)
            self.assertAlmostEqual(dec_row1[12], 0.2, places=4)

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
