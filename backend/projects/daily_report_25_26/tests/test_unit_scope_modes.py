"""北部三家口径三模式（正常/停报/可比）、防漏报解除及局部联动回归测试；不写业务库。"""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.projects.daily_report_25_26.api.global_management import public_router, router as admin_router
from backend.projects.daily_report_25_26.services.daily_brief import GROUP_COMPANIES
from backend.projects.daily_report_25_26.services.monthly_coal_progress import build_monthly_coal_progress
from backend.services.auth_manager import get_current_session
from backend.services.dashboard_expression import _strip_north_three_from_dashboard
from backend.services.heating_metrics.analysis_engine import HeatingAnalysisEngine
from backend.services.heating_metrics.daily_engine import DailyDashboardEngine
from backend.services.heating_metrics.unit_scope import (
    UnitScopePolicy,
    get_unit_scope_config,
    save_unit_scope_config,
)
from backend.services.runtime_expression import render_spec


def _make_raw(company, day_str, item='consumption_std_coal', value=10.0, unit='吨'):
    return {
        'company': company,
        'company_cn': company,
        'item': item,
        'item_cn': item,
        'unit': unit,
        'date': date.fromisoformat(day_str),
        'value': Decimal(str(value)),
    }


def _policy(mode='normal', cutoff='2026-12-16', denom='max'):
    return UnitScopePolicy(
        global_mode=mode,
        effective_mode=mode,
        cutoff_date=date.fromisoformat(cutoff) if cutoff else None,
        stop_denom_mode=denom,
    )


def _const_pair():
    areas = {
        'GongRe': 100.0,
        'JinZhou': 20.0,
        'BeiFang': 30.0,
        'JinPu': 10.0,
        'ZhuangHe': 40.0,
        'YanJiuYuan': 0.0,
    }
    const_map = {(comp, 'amount_heating_fee_area'): float(val) for comp, val in areas.items()}
    const_map[('JinZhou', 'eco_season_heating_income')] = 156.0
    const_map[('BeiHai', 'eco_season_heating_income')] = 312.0
    return dict(const_map), dict(const_map)


def test_unit_scope_config_validation_and_persistence(tmp_path):
    stored = {}

    def fake_get(_sec, **kwargs):
        return stored.get('val', dict(kwargs.get('defaults') or {}))

    def fake_upd(_sec, value, **kwargs):
        stored['val'] = dict(value)
        return stored['val']

    with patch('backend.services.heating_metrics.unit_scope.get_settings_section', side_effect=fake_get), \
         patch('backend.services.heating_metrics.unit_scope.update_settings_section', side_effect=fake_upd):
        try:
            save_unit_scope_config('stop_report', None, 'max', project_key='daily_report_25_26')
            assert False, '停报模式缺少截止日期应报错'
        except ValueError:
            pass

        saved = save_unit_scope_config(
            'stop_report',
            '2026-12-16',
            'end_period',
            project_key='daily_report_25_26',
            updated_by='admin',
        )
        assert saved['mode'] == 'stop_report'
        assert saved['cutoff_date'] == '2026-12-16'
        assert saved['stop_denom_mode'] == 'end_period'
        assert get_unit_scope_config('daily_report_25_26')['mode'] == 'stop_report'


def test_global_management_unit_scope_api_auth():
    app = FastAPI()
    app.include_router(public_router)
    app.include_router(admin_router)
    client = TestClient(app)

    with patch('backend.projects.daily_report_25_26.api.global_management.get_unit_scope_config',
               return_value={'mode': 'normal', 'cutoff_date': None, 'stop_denom_mode': 'max'}):
        resp = client.get('/global-management/unit-scope')
        assert resp.status_code == 200
        assert resp.json()['mode'] == 'normal'

    app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(
        group='unit_admin',
        username='u1',
        permissions=SimpleNamespace(actions=SimpleNamespace(can_access_admin_console=False)),
    )
    resp_forbidden = client.post('/global-management/unit-scope', json={'mode': 'comparable', 'cutoff_date': '2026-12-16'})
    assert resp_forbidden.status_code == 403

    app.dependency_overrides[get_current_session] = lambda: SimpleNamespace(
        group='Global_admin',
        username='admin',
        permissions=SimpleNamespace(actions=SimpleNamespace(can_access_admin_console=True)),
    )
    with patch('backend.projects.daily_report_25_26.api.global_management.get_unit_scope_config',
               return_value={'mode': 'normal', 'cutoff_date': None, 'stop_denom_mode': 'max'}), \
         patch('backend.projects.daily_report_25_26.api.global_management.save_unit_scope_config',
               return_value={'mode': 'comparable', 'cutoff_date': '2026-12-16', 'stop_denom_mode': 'max'}), \
         patch('backend.projects.daily_report_25_26.api.global_management.log_session_operation'):
        resp_ok = client.post('/global-management/unit-scope', json={'mode': 'comparable', 'cutoff_date': '2026-12-16'})
        assert resp_ok.status_code == 200
        body = resp_ok.json()
        assert (body.get('config', {}).get('mode') or body.get('mode')) == 'comparable'


def test_daily_engine_stop_report_truncation_and_denominators():
    """停报模式：>=T 当日脏数据清零，按期末面积口径计算（>=T 按5家，T前按8家），累计分子保留T前实际，同期保持8家。"""
    const_pair = _const_pair()
    raw_rows = []
    for day in range(1, 21):
        d_curr = f'2026-12-{day:02d}'
        d_peer = f'2025-12-{day:02d}'
        for d in (d_curr, d_peer):
            raw_rows.append(_make_raw('GongRe', d, 'consumption_station_heat', 100.0, 'GJ'))
            raw_rows.append(_make_raw('JinZhou', d, 'amount_heat_supply', 100.0, 'GJ'))

    def _run_for_date(biz_str, denom='end_period'):
        policy = _policy('stop_report', '2026-12-16', denom)
        with patch('backend.services.heating_metrics.daily_engine.resolve_scope_policy', return_value=policy):
            sess = MagicMock()

            def fake_exec(stmt, params=None):
                sql = str(stmt)
                r = MagicMock()
                if 'sum_month_total_net_complaints' in sql:
                    r.mappings.return_value.all.return_value = []
                    return r
                if 'FROM daily_basic_data' in sql:
                    cutoff = params.get('north_three_cutoff')

                    def _sum_range(comp, item, start_d, end_d, apply_cutoff):
                        total = 0.0
                        for row in raw_rows:
                            if row['company'] != comp or row['item'] != item:
                                continue
                            if not (start_d <= row['date'] <= end_d):
                                continue
                            if apply_cutoff and cutoff and comp in ('JinZhou', 'BeiFang', 'JinPu') and row['date'] >= cutoff:
                                continue
                            if policy.is_comparable and comp in ('JinZhou', 'BeiFang', 'JinPu'):
                                continue
                            total += float(row['value'])
                        return total

                    pairs = sorted({(row['company'], row['item'], row['unit']) for row in raw_rows})
                    out_tuples = []
                    for comp, item, unit in pairs:
                        if policy.is_comparable and comp in ('JinZhou', 'BeiFang', 'JinPu'):
                            continue
                        v_biz = _sum_range(comp, item, params['biz_date'], params['biz_date'], True)
                        v_peer = _sum_range(comp, item, params['peer_date'], params['peer_date'], False)
                        s7_biz = _sum_range(comp, item, params['biz_7d_start'], params['biz_7d_end'], True)
                        s7_peer = _sum_range(comp, item, params['peer_7d_start'], params['peer_7d_end'], False)
                        sm_biz = _sum_range(comp, item, params['biz_month_start'], params['biz_month_end'], True)
                        sm_peer = _sum_range(comp, item, params['peer_month_start'], params['peer_month_end'], False)
                        sy_biz = _sum_range(comp, item, params['biz_ytd_start'], params['biz_ytd_end'], True)
                        sy_peer = _sum_range(comp, item, params['peer_ytd_start'], params['peer_ytd_end'], False)
                        out_tuples.append((comp, comp, item, item, unit, v_biz, v_peer, s7_biz, s7_peer, sm_biz, sm_peer, sy_biz, sy_peer))
                    r.fetchall.return_value = out_tuples
                    return r
                r.fetchall.return_value = []
                r.mappings.return_value.all.return_value = []
                return r

            sess.execute.side_effect = fake_exec
            eng = DailyDashboardEngine(sess)
            with patch.object(eng, 'fetch_constants', return_value=const_pair):
                basics = eng.compute_sum_basic_data(biz_str)
                groups = eng.compute_groups(biz_str)
            return basics, groups

    # >= T: 截断三家当日(清零)与>=T暖收入，保留<T历史累计分子(3500)，期末面积为5家(140)
    basics_after, groups_after = _run_for_date('2026-12-20', 'end_period')
    jz_heat = next(r for r in basics_after if r['company'] == 'JinZhou' and r['item'] == 'amount_heat_supply')
    assert jz_heat['value_biz_date'] == 0.0
    assert jz_heat['sum_month_biz'] == 1500.0
    assert jz_heat['value_peer_date'] == 100.0
    jz_income = next(r for r in basics_after if r['company'] == 'JinZhou' and r['item'] == 'eco_heating_supply_income')
    assert jz_income['value_biz_date'] == 0.0
    assert jz_income['sum_month_biz'] == 15.0

    rate_after = next(r for r in groups_after if r['company'] == 'Group' and r['item'] == 'rate_heat_per_10k_m2')
    assert abs(float(rate_after['value_biz_date']) - (100.0 / 140.0)) < 1e-6
    assert abs(float(rate_after['value_peer_date']) - (200.0 / 200.0)) < 1e-6
    assert abs(float(rate_after['sum_month_biz']) - (3500.0 / 140.0)) < 1e-6
    assert abs(float(rate_after['sum_month_peer']) - (4000.0 / 200.0)) < 1e-6

    # 旧配置遗留 max / min / weighted 在停报模式下也应统一使用期末 5 家面积 (140)
    for legacy_denom in ('max', 'min', 'weighted'):
        _, groups_legacy = _run_for_date('2026-12-20', legacy_denom)
        rate_legacy = next(r for r in groups_legacy if r['company'] == 'Group' and r['item'] == 'rate_heat_per_10k_m2')
        assert abs(float(rate_legacy['sum_month_biz']) - (3500.0 / 140.0)) < 1e-6

    # < T: 期末日期在T之前，三家均正常展示且分母保持8家面积(200)
    basics_before, groups_before = _run_for_date('2026-12-15', 'end_period')
    jz_before = next(r for r in basics_before if r['company'] == 'JinZhou' and r['item'] == 'amount_heat_supply')
    assert jz_before['value_biz_date'] == 100.0
    rate_before = next(r for r in groups_before if r['company'] == 'Group' and r['item'] == 'rate_heat_per_10k_m2')
    assert abs(float(rate_before['value_biz_date']) - (200.0 / 200.0)) < 1e-6
    assert abs(float(rate_before['sum_month_biz']) - (3000.0 / 200.0)) < 1e-6


def test_analysis_engine_comparable_and_local_override():
    """可比模式全时段按5家算并隐藏三家；局部开关可临时切换回含三家（按停报口径）或不含三家。"""
    const_pair = _const_pair()
    preloaded_comp = {
        ('GongRe', 'consumption_station_heat'): {'company_cn': '供热公司', 'item_cn': '站耗热量', 'unit': 'GJ', 'biz': 100.0, 'peer': 100.0},
    }
    preloaded_all = {
        ('GongRe', 'consumption_station_heat'): {'company_cn': '供热公司', 'item_cn': '站耗热量', 'unit': 'GJ', 'biz': 100.0, 'peer': 100.0},
        ('JinZhou', 'amount_heat_supply'): {'company_cn': '金州热电', 'item_cn': '供热量', 'unit': 'GJ', 'biz': 100.0, 'peer': 100.0},
    }
    comp_policy = _policy('comparable', '2026-12-16', 'max')
    with patch('backend.services.heating_metrics.analysis_engine.resolve_scope_policy',
               side_effect=lambda _pk='daily_report_25_26', north_three_scope=None: (
                   _policy('stop_report', '2026-12-16', 'max') if north_three_scope == 'include' else comp_policy
               )):
        eng_comp = HeatingAnalysisEngine(MagicMock())
        with patch.object(eng_comp, 'fetch_constants', return_value=const_pair), \
             patch.object(eng_comp, 'fetch_base_aggregated_range', return_value=preloaded_comp):
            comp_rows = eng_comp.compute_company_analysis('2026-12-10', '2026-12-10')
            assert all(r['company'] != 'JinZhou' for r in comp_rows)
            grp_comp = eng_comp.compute_groups_analysis('2026-12-10', '2026-12-10')
            rate_comp = next(r for r in grp_comp if r['company'] == 'Group' and r['item'] == 'rate_heat_per_10k_m2')
            assert abs(float(rate_comp['value_biz_date']) - (100.0 / 140.0)) < 1e-6
            assert abs(float(rate_comp['value_peer_date']) - (100.0 / 140.0)) < 1e-6

        eng_inc = HeatingAnalysisEngine(MagicMock(), north_three_scope='include')
        with patch.object(eng_inc, 'fetch_constants', return_value=const_pair), \
             patch.object(eng_inc, 'fetch_base_aggregated_range', return_value=preloaded_all):
            inc_rows = eng_inc.compute_company_analysis('2026-12-10', '2026-12-10')
            assert any(r['company'] == 'JinZhou' for r in inc_rows)
            grp_inc = eng_inc.compute_groups_analysis('2026-12-10', '2026-12-10')
            rate_inc = next(r for r in grp_inc if r['company'] == 'Group' and r['item'] == 'rate_heat_per_10k_m2')
            assert abs(float(rate_inc['value_biz_date']) - (200.0 / 200.0)) < 1e-6


def test_monthly_coal_progress_stop_and_comparable_plan_rollup():
    """停报模式12月跨T沿用8家Group计划、1月按5家加总；可比模式始终隐藏三家且按5家加总计划。"""
    units = [
        {'company': c, 'company_cn': c}
        for c in ('Group', 'ZhuChengQu', 'BeiHai', 'XiangHai', 'GongRe', 'JinZhou', 'BeiFang', 'JinPu', 'ZhuangHe', 'YanJiuYuan')
    ]
    hierarchy = {'Group': GROUP_COMPANIES, 'ZhuChengQu': ['BeiHai', 'XiangHai', 'GongRe']}
    plan_rows = [
        {'company': 'Group', 'value': 1000, 'unit': '吨'},
        {'company': 'BeiHai', 'value': 200, 'unit': '吨'},
        {'company': 'XiangHai', 'value': 200, 'unit': '吨'},
        {'company': 'ZhuangHe', 'value': 100, 'unit': '吨'},
        {'company': 'JinZhou', 'value': 300, 'unit': '吨'},
        {'company': 'BeiFang', 'value': 150, 'unit': '吨'},
        {'company': 'JinPu', 'value': 50, 'unit': '吨'},
    ]
    dec_days = [f'2026-12-{d:02d}' for d in range(1, 21)]
    dec_actuals = [
        {'company': 'BeiHai', 'value': 100, 'unit': '吨', 'dates': dec_days},
        {'company': 'XiangHai', 'value': 100, 'unit': '吨', 'dates': dec_days},
        {'company': 'ZhuangHe', 'value': 50, 'unit': '吨', 'dates': dec_days},
        {'company': 'JinZhou', 'value': 90, 'unit': '吨', 'dates': [f'2026-12-{d:02d}' for d in range(1, 16)]},
        {'company': 'BeiFang', 'value': 60, 'unit': '吨', 'dates': [f'2026-12-{d:02d}' for d in range(1, 16)]},
        {'company': 'JinPu', 'value': 20, 'unit': '吨', 'dates': [f'2026-12-{d:02d}' for d in range(1, 16)]},
    ]

    stop_policy = _policy('stop_report', '2026-12-16', 'end_period')
    dec_before = build_monthly_coal_progress('2026-12-15', plan_rows, dec_actuals, units, hierarchy, scope_policy=stop_policy)
    assert dec_before['hide_north_three'] is False
    assert any(i['company'] == 'JinZhou' for i in dec_before['items'])

    dec_res = build_monthly_coal_progress('2026-12-20', plan_rows, dec_actuals, units, hierarchy, scope_policy=stop_policy)
    assert dec_res['hide_north_three'] is False
    assert any(i['company'] == 'JinZhou' for i in dec_res['items'])
    dec_grp = next(i for i in dec_res['items'] if i['company'] == 'Group')
    assert dec_grp['plan_value'] == 1000.0
    assert dec_grp['actual_value'] == 420.0
    assert dec_grp['status'] == 'ready'  # 12-16日起不再等三家，1..15日齐全即可出完成率

    jan_days = [f'2027-01-{d:02d}' for d in range(1, 6)]
    jan_actuals = [{'company': c, 'value': 50, 'unit': '吨', 'dates': jan_days} for c in ('BeiHai', 'XiangHai', 'ZhuangHe')]
    jan_res = build_monthly_coal_progress('2027-01-05', plan_rows, jan_actuals, units, hierarchy, scope_policy=stop_policy)
    assert jan_res['hide_north_three'] is False
    jan_jz = next(i for i in jan_res['items'] if i['company'] == 'JinZhou')
    assert jan_jz['actual_value'] == 0.0
    jan_grp = next(i for i in jan_res['items'] if i['company'] == 'Group')
    assert jan_grp['plan_value'] == 500.0  # 忽略Group直报1000，按留存5家(200+200+100)相加
    assert jan_grp['status'] == 'ready'

    normal_policy = _policy('normal', '2026-12-16', 'end_period')
    normal_res = build_monthly_coal_progress('2027-01-05', plan_rows, jan_actuals, units, hierarchy, scope_policy=normal_policy)
    assert normal_res['hide_north_three'] is False
    norm_jz = next(i for i in normal_res['items'] if i['company'] == 'JinZhou')
    assert norm_jz['status'] == 'missing_actual'

    comp_policy = _policy('comparable', '2026-12-16', 'end_period')
    comp_res = build_monthly_coal_progress('2026-12-20', plan_rows, dec_actuals, units, hierarchy, scope_policy=comp_policy)
    assert comp_res['hide_north_three'] is True
    assert all(i['company'] not in ('JinZhou', 'BeiFang', 'JinPu') for i in comp_res['items'])
    comp_grp = next(i for i in comp_res['items'] if i['company'] == 'Group')
    assert comp_grp['plan_value'] == 500.0
    assert comp_grp['actual_value'] == 250.0


def test_workflow_coal_sheet_and_display_filtering():
    """验证 <T 与 >=T 在审批清单、煤炭库存表以及看板/全口径渲染中的筛选逻辑。"""
    from backend.projects.daily_report_25_26.api import legacy_full

    template_sample = {
        'BeiHai_Sheet': {'unit_id': 'BeiHai', 'sheet_name': '北海'},
        'JinZhou_Sheet': {'unit_id': 'JinZhou', 'sheet_name': '金州'},
        'BeiFang_Sheet': {'unit_id': 'BeiFang', 'sheet_name': '北方'},
        'JinPu_Sheet': {'unit_id': 'JinPu', 'sheet_name': '金普'},
        'ZhuangHe_Sheet': {'unit_id': 'ZhuangHe', 'sheet_name': '庄河'},
    }
    stop_policy = _policy('stop_report', '2026-12-16', 'max')
    with patch.object(legacy_full, '_read_json', return_value=template_sample), \
         patch('backend.services.heating_metrics.unit_scope.resolve_scope_policy', return_value=stop_policy):
        before_units = legacy_full._collect_seed_units(date(2026, 12, 15))
        after_units = legacy_full._collect_seed_units(date(2026, 12, 16))
        assert 'JinZhou' in before_units and 'JinZhou' not in after_units
        assert after_units == ['BeiHai', 'ZhuangHe']

    dash_data = {
        '2.边际利润': {'本期': {'集团汇总': {}, '金州热电': {}, '庄河环海': {}}, '同期': {'金州热电': {}, '北方热电': {}, '庄河环海': {}}},
        '4.供暖单耗': {'本期': {'集团汇总': {}, '金普热电': {}, '庄河环海': {}}},
        '5.标煤耗量': {'本期': {'集团汇总': 100, '金州热电': 0, '北方热电': 0, '北海': 50}},
        '6.当日省市平台投诉量': {
            '数据来源': {'groups': ['集团汇总'], 'sum_basic_data': ['金州热电', '庄河环海']},
            '当日省市平台投诉量': {
                '本期': {'集团汇总': 5, '金州热电': 1, '北方热电': 2, '金普热电': 1, '庄河环海': 1},
                '同期': {'集团汇总': 6, '金州热电': 2, '北方热电': 1, '金普热电': 1, '庄河环海': 2},
            },
            '当日净投诉量': {
                '本期': {'集团汇总': 3, '金州热电': 1, '北方热电': 1, '金普热电': 0, '庄河环海': 1},
                '同期': {'集团汇总': 4, '金州热电': 1, '北方热电': 1, '金普热电': 1, '庄河环海': 1},
            },
        },
        '7.煤炭库存明细': {'集团汇总': {}, '金州热电': {}, '北海热电': {}},
        '11.各单位运行设备数量明细表': {'单位': ['北海热电厂', '金州热电', '庄河环海'], '本期数据': {'金州热电': {'a': 1}, '北海热电厂': {'a': 2}}},
    }
    _strip_north_three_from_dashboard(dash_data)
    assert '金州热电' not in dash_data['2.边际利润']['本期']
    assert '北方热电' not in dash_data['2.边际利润']['同期']
    assert '金普热电' not in dash_data['4.供暖单耗']['本期']
    assert '金州热电' not in dash_data['5.标煤耗量']['本期']
    for metric_name in ('当日省市平台投诉量', '当日净投诉量'):
        for phase in ('本期', '同期'):
            bucket = dash_data['6.当日省市平台投诉量'][metric_name][phase]
            assert '金州热电' not in bucket and '北方热电' not in bucket and '金普热电' not in bucket
            assert '集团汇总' in bucket and '庄河环海' in bucket
    assert '金州热电' not in dash_data['7.煤炭库存明细']
    assert dash_data['11.各单位运行设备数量明细表']['单位'] == ['北海热电厂', '庄河环海']

    crosstab_spec = {
        '单位标识': 'Group/JinZhou/ZhuangHe',
        '单位名': '经济运行部',
        '表名': '分析简报',
        '查询数据源': {'主键': {'company': 'Group/JinZhou/ZhuangHe', 'row_index': 0}, '主表': {'groups': ['Group'], 'default': 'sum_basic_data'}, '缩写': {'c': 'constant_data'}},
        '类型': 'crosstab',
        '列名1': ['项目', '单位', '集团全口径', '金州热电', '庄河环海'],
        '列名2': ['', '', '(本期日)', '(本期日)', '(本期日)'],
        '数据': [['发电量', '万kWh', '10', '20', '30']],
        '项目字典': {},
        '单位字典': {'Group': '集团全口径', 'JinZhou': '金州热电', 'ZhuangHe': '庄河环海'},
    }
    comp_policy = _policy('comparable', '2026-12-16', 'max')
    fake_sess_cm = MagicMock()
    fake_sess_cm.__enter__.return_value = MagicMock()
    with patch('backend.services.runtime_expression.resolve_scope_policy', return_value=comp_policy), \
         patch('backend.services.runtime_expression.get_session', return_value=fake_sess_cm), \
         patch('backend.services.runtime_expression._fetch_metrics_from_view_batch', return_value={'Group': {}, 'JinZhou': {}, 'ZhuangHe': {}}), \
         patch('backend.services.runtime_expression._fetch_constants_for_table', return_value={}):
        rendered = render_spec(crosstab_spec, 'daily_report_25_26', {'company': 'Group'}, context={'biz_date': '2026-12-20'})
    assert len(rendered['columns']) == 4
    assert all('金州热电' not in col for col in rendered['columns'])
    assert rendered['数据'] == [['发电量', '万kWh', 10.0, 30.0]]

    # 校验煤炭库存表模板与镜像查询在 >=T 仅保留3家、切回 <T 时保留全部6家
    coal_tpl = {
        '单位标识': 'ShouDian',
        '表名': '12.煤炭库存表',
        '类型': 'crosstab',
        '列名': ['单位', '煤种', '计量单位', '在途煤炭', '港口存煤', '厂内存煤', '备注'],
        '数据': [
            ['北海热电厂', '烟煤', '吨', '', '', '', ''],
            ['香海热电厂', '烟煤', '吨', '', '', '', ''],
            ['金州热电', '烟煤', '吨', '', '', '', ''],
            ['北方热电', '烟煤', '吨', '', '', '', ''],
            ['金普热电', '烟煤', '吨', '', '', '', ''],
            ['庄河环海', '烟煤', '吨', '', '', '', ''],
        ],
        '单位字典': {'BeiHai': '北海热电厂', 'XiangHai': '香海热电厂', 'JinZhou': '金州热电', 'BeiFang': '北方热电', 'JinPu': '金普热电', 'ZhuangHe': '庄河环海'},
    }
    with patch.object(legacy_full, '_locate_sheet_payload', return_value=(coal_tpl, None, False)), \
         patch('backend.services.heating_metrics.unit_scope.resolve_scope_policy', return_value=stop_policy):
        resp_after = legacy_full.get_sheet_template(sheet_key='Coal_inventory_Sheet', config=None, biz_date=date(2026, 12, 16))
        resp_before = legacy_full.get_sheet_template(sheet_key='Coal_inventory_Sheet', config=None, biz_date=date(2026, 12, 15))
        import asyncio, json as _json
        after_rows = _json.loads(resp_after.body)['rows']
        before_rows = _json.loads(resp_before.body)['rows']
        assert [r[0] for r in after_rows] == ['北海热电厂', '香海热电厂', '庄河环海']
        assert len(before_rows) == 6

        # 镜像查询 query_sheet 同样应在 >=T 过滤北部三家，避免回填阶段覆盖回 6 家
        def _run_coal_query(q_date_str):
            fake_sess = MagicMock()
            fake_q = fake_sess.query.return_value
            fake_q.filter.return_value = fake_q
            fake_q.all.return_value = []
            async def _fake_json():
                return {'project_key': 'daily_report_25_26', 'sheet_key': 'Coal_inventory_Sheet', 'biz_date': q_date_str}
            fake_req = MagicMock()
            fake_req.json = _fake_json
            fake_req.url.path = '/data_entry/sheets/Coal_inventory_Sheet/query'
            fake_req.url.query = ''
            with patch.object(legacy_full, 'SessionLocal', return_value=fake_sess):
                return asyncio.run(legacy_full.query_sheet(request=fake_req, sheet_key='Coal_inventory_Sheet', config=None))

        q_after = _json.loads(_run_coal_query('2026-12-16').body)['rows']
        q_before = _json.loads(_run_coal_query('2026-12-15').body)['rows']
        assert [r[0] for r in q_after] == ['北海热电厂', '香海热电厂', '庄河环海']
        assert len(q_before) == 6


def test_dashboard_north_three_scope_default_and_cache_bypass():
    """验证数据看板二态默认口径规则及切换 include/exclude 时绕过缓存实时重算。"""
    from backend.projects.daily_report_25_26.api import dashboard as dash_api
    from backend.services.heating_metrics.unit_scope import build_scope_signature, default_north_three_scope_for_mode

    assert default_north_three_scope_for_mode('normal') == 'include'
    assert default_north_three_scope_for_mode('stop_report') == 'include'
    assert default_north_three_scope_for_mode('comparable') == 'exclude'

    app = FastAPI()
    app.include_router(dash_api.public_router)
    client = TestClient(app)

    normal_cfg = {'mode': 'normal', 'cutoff_date': '2026-12-16', 'stop_denom_mode': 'end_period'}
    stop_cfg = {'mode': 'stop_report', 'cutoff_date': '2026-12-16', 'stop_denom_mode': 'end_period'}
    comp_cfg = {'mode': 'comparable', 'cutoff_date': '2026-12-16', 'stop_denom_mode': 'end_period'}
    normal_sig = build_scope_signature(_policy('normal', '2026-12-16', 'end_period'))
    normal_cached = {
        'ok': True,
        'project_key': 'daily_report_25_26',
        'show_date': '2026-12-17',
        'push_date': '2026-12-17',
        'unit_scope_signature': normal_sig,
        'data': {'mock': 'from_cache'},
    }
    cache_status = {'disabled': False, 'available_dates': ['2026-12-17'], 'updated_at': '2026-12-17T10:00:00'}

    eval_calls = []

    def _fake_eval(project_key, show_date='', north_three_scope=None, **_kwargs):
        eval_calls.append((show_date, north_three_scope))
        return SimpleNamespace(
            to_dict=lambda: {
                'project_key': project_key,
                'show_date': show_date,
                'push_date': show_date,
                'unit_scope_signature': f'live|{north_three_scope}',
                'data': {'mock': 'live', 'scope': north_three_scope},
            }
        )

    with patch('backend.projects.daily_report_25_26.api.dashboard.get_unit_scope_config', return_value=normal_cfg), \
         patch('backend.services.heating_metrics.unit_scope.get_unit_scope_config', return_value=normal_cfg), \
         patch('backend.projects.daily_report_25_26.api.dashboard.dashboard_cache.get_cached_payload', return_value=(normal_cached, cache_status)), \
         patch('backend.projects.daily_report_25_26.api.dashboard.evaluate_dashboard', side_effect=_fake_eval):
        r_def = client.get('/dashboard?show_date=2026-12-17')
        assert r_def.status_code == 200
        j_def = r_def.json()
        assert j_def['cache_hit'] is True
        assert j_def['default_north_three_scope'] == 'include'
        assert j_def['north_three_scope'] == 'include'

        r_excl = client.get('/dashboard?show_date=2026-12-17&north_three_scope=exclude')
        assert r_excl.status_code == 200
        j_excl = r_excl.json()
        assert j_excl['cache_hit'] is False
        assert j_excl['default_north_three_scope'] == 'include'
        assert j_excl['north_three_scope'] == 'exclude'
        assert eval_calls[-1] == ('2026-12-17', 'exclude')

    with patch('backend.projects.daily_report_25_26.api.dashboard.get_unit_scope_config', return_value=stop_cfg), \
         patch('backend.services.heating_metrics.unit_scope.get_unit_scope_config', return_value=stop_cfg), \
         patch('backend.projects.daily_report_25_26.api.dashboard.dashboard_cache.get_cached_payload', return_value=(normal_cached, cache_status)), \
         patch('backend.projects.daily_report_25_26.api.dashboard.evaluate_dashboard', side_effect=_fake_eval):
        r_stop_def = client.get('/dashboard?show_date=2026-12-17')
        assert r_stop_def.status_code == 200
        j_stop_def = r_stop_def.json()
        assert j_stop_def['cache_hit'] is False
        assert j_stop_def['default_north_three_scope'] == 'include'
        assert j_stop_def['north_three_scope'] == 'include'

    with patch('backend.projects.daily_report_25_26.api.dashboard.get_unit_scope_config', return_value=comp_cfg), \
         patch('backend.services.heating_metrics.unit_scope.get_unit_scope_config', return_value=comp_cfg), \
         patch('backend.projects.daily_report_25_26.api.dashboard.dashboard_cache.get_cached_payload', return_value=(normal_cached, cache_status)), \
         patch('backend.projects.daily_report_25_26.api.dashboard.evaluate_dashboard', side_effect=_fake_eval):
        r_comp_def = client.get('/dashboard?show_date=2026-12-17')
        assert r_comp_def.status_code == 200
        j_comp_def = r_comp_def.json()
        # 全局切换成可比模式后，旧 normal 缓存签名不一致不得误命中
        assert j_comp_def['cache_hit'] is False
        assert j_comp_def['default_north_three_scope'] == 'exclude'
        assert j_comp_def['north_three_scope'] == 'exclude'

        r_comp_inc = client.get('/dashboard?show_date=2026-12-17&north_three_scope=include')
        assert r_comp_inc.status_code == 200
        j_comp_inc = r_comp_inc.json()
        assert j_comp_inc['cache_hit'] is False
        assert j_comp_inc['north_three_scope'] == 'include'
        assert eval_calls[-1] == ('2026-12-17', 'include')


def test_stop_report_keeps_north_three_graphics_with_zero_after_cutoff():
    """验证停报模式始终显示三家单位图形，>=T 三家本期按 0 计且补水累计总值保留 <T 历史；可比模式隐藏三家。"""
    from backend.projects.daily_report_25_26.services import network_water_service as nw_svc

    stop_policy = _policy('stop_report', '2026-12-16', 'end_period')
    assert stop_policy.should_hide_north_three(date(2026, 12, 15)) is False
    assert stop_policy.should_hide_north_three(date(2026, 12, 16)) is False
    assert _policy('normal', '2026-12-16', 'end_period').should_hide_north_three(date(2026, 12, 20)) is False
    assert _policy('comparable', '2026-12-16', 'end_period').should_hide_north_three(date(2026, 12, 10)) is True

    # 构造 12-01..12-20 每日数据：GongRe 每日 10，JinZhou 每日 20
    class FakeQuery:
        def __init__(self, rows):
            self._rows = rows
            self._filters = []

        def filter(self, *conds):
            return self

        def group_by(self, *cols):
            return self

        def all(self):
            return self._rows

    def _run_nw(show_date_str, policy_obj):
        sess = MagicMock()
        day_rows = [('GongRe', 'GongRe_Sheet', 'consumption_network_fill_water', Decimal('10.0'))]
        if show_date_str < '2026-12-16' and not policy_obj.is_comparable:
            day_rows.append(('JinZhou', 'JinZhou_Sheet', 'consumption_network_water', Decimal('20.0')))
        cum_rows = [('GongRe', 'GongRe_Sheet', 'consumption_network_fill_water', Decimal('200.0'))]
        if not policy_obj.is_comparable:
            cum_rows.append(('JinZhou', 'JinZhou_Sheet', 'consumption_network_water', Decimal('300.0')))
        peer_day_rows = [
            ('GongRe', 'GongRe_Sheet', 'consumption_network_fill_water', Decimal('12.0')),
            ('JinZhou', 'JinZhou_Sheet', 'consumption_network_water', Decimal('18.0')),
        ]
        peer_cum_rows = [
            ('GongRe', 'GongRe_Sheet', 'consumption_network_fill_water', Decimal('240.0')),
            ('JinZhou', 'JinZhou_Sheet', 'consumption_network_water', Decimal('360.0')),
        ]
        sess.query.side_effect = [
            FakeQuery(day_rows),
            FakeQuery(peer_day_rows),
            FakeQuery(cum_rows),
            FakeQuery(peer_cum_rows),
            FakeQuery(cum_rows),
            FakeQuery(peer_cum_rows),
        ]
        with patch.object(nw_svc, 'SessionLocal', return_value=sess), \
             patch.object(nw_svc, 'resolve_scope_policy', return_value=policy_obj):
            return nw_svc.get_network_water_dumbbell('daily_report_25_26', show_date=show_date_str)

    res_before = _run_nw('2026-12-15', stop_policy)
    assert any(it['key'] == 'JinZhou' for it in res_before['dimensions']['day']['items'])
    assert res_before['dimensions']['day']['total']['current'] == 30.0
    assert res_before['dimensions']['month']['total']['current'] == 500.0

    # 停报模式 >=T：图形项仍保留三家 (JinZhou 本期为 0.0、同期为 18.0)，且月累计 total 保留 <T 历史 (500.0)
    res_after = _run_nw('2026-12-20', stop_policy)
    jz_day = next(it for it in res_after['dimensions']['day']['items'] if it['key'] == 'JinZhou')
    assert jz_day['current'] == 0.0
    assert jz_day['peer'] == 18.0
    assert res_after['dimensions']['day']['total']['current'] == 10.0
    assert res_after['dimensions']['month']['total']['current'] == 500.0
    assert res_after['dimensions']['month']['total']['peer'] == 600.0

    # 可比模式：图形隐藏三家
    comp_policy = _policy('comparable', '2026-12-16', 'end_period')
    res_comp = _run_nw('2026-12-20', comp_policy)
    assert all(it['key'] not in ('JinZhou', 'BeiFang', 'JinPu') for it in res_comp['dimensions']['day']['items'])


def test_dashboard_sub_endpoints_forward_north_three_scope():
    """验证热网耗水哑铃图、标煤月计划与动态标煤对比接口均透传三态/兼容 north_three_scope。"""
    from backend.projects.daily_report_25_26.api import dashboard as dash_api
    from backend.projects.daily_report_25_26.api import dynamic_plan as dyn_api

    app = FastAPI()
    app.include_router(dash_api.public_router)
    app.include_router(dyn_api.public_router)
    client = TestClient(app)

    with patch('backend.projects.daily_report_25_26.services.network_water_service.get_network_water_dumbbell',
               return_value={'ok': True, 'dimensions': {}}) as mock_water:
        resp_w = client.get('/dashboard/network_water_dumbbell?show_date=2026-12-17&north_three_scope=stop_report')
        assert resp_w.status_code == 200
        mock_water.assert_called_once_with('daily_report_25_26', show_date='2026-12-17', north_three_scope='stop_report')

    normal_cfg = {'mode': 'normal', 'cutoff_date': '2026-12-16', 'stop_denom_mode': 'end_period'}
    with patch('backend.services.heating_metrics.unit_scope.get_unit_scope_config', return_value=normal_cfg), \
         patch('backend.projects.daily_report_25_26.api.dynamic_plan.SessionLocal') as mock_sess_cls, \
         patch('backend.projects.daily_report_25_26.services.monthly_coal_progress.get_monthly_coal_progress',
               return_value={'ok': True, 'scope_mode': 'stop_report', 'hide_north_three': True, 'items': []}) as mock_prog, \
         patch('backend.services.dynamic_decomposition_service.get_coal_plan_comparison',
               return_value={'ok': True, 'in_plan_period': False}) as mock_comp:
        mock_sess_cls.return_value.__enter__.return_value = MagicMock()
        resp_p = client.get('/dynamic_plan/monthly_coal_progress?biz_date=2026-12-17&north_three_scope=stop_report')
        assert resp_p.status_code == 200
        passed_policy = mock_prog.call_args.kwargs['scope_policy']
        assert passed_policy.effective_mode == 'stop_report'

        resp_c = client.get('/dynamic_plan/coal_plan_comparison?biz_date=2026-12-17&company=Group&north_three_scope=comparable')
        assert resp_c.status_code == 200
        assert mock_comp.call_args.kwargs['north_three_scope'] == 'comparable'


def test_coal_burn_days_in_exclude_mode_only():
    """验证煤炭库存“预计可烧天数”仅在不含（comparable）模式下计算，并符合全部口径边界。"""
    from datetime import datetime, timedelta
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.db.database_daily_report_25_26 import Base, CoalInventoryData, DailyBasicData
    from backend.services.dashboard_expression import _fill_coal_inventory

    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng, tables=[CoalInventoryData.__table__, DailyBasicData.__table__])
    Session = sessionmaker(bind=eng)
    target = date(2026, 12, 23)
    now_dt = datetime(2026, 12, 23, 12, 0, 0)

    def _new_section():
        return {
            "根指标": "煤炭库存明细",
            "数据来源": "coal_inventory_data",
            "查询结构": ["company_cn", "storage_type_cn"],
            "集团汇总": {
                "厂内存煤": "北海热电厂+香海热电厂+庄河环海",
                "港口存煤": "北海热电厂+香海热电厂+庄河环海",
                "在途煤炭": "北海热电厂+香海热电厂+庄河环海",
            },
            "北海热电厂": {"厂内存煤": "", "港口存煤": "", "在途煤炭": ""},
            "香海热电厂": {"厂内存煤": "", "港口存煤": "", "在途煤炭": ""},
            "庄河环海": {"厂内存煤": "", "港口存煤": "", "在途煤炭": ""},
            "计量单位": "吨",
        }

    with Session() as sess:
        # 北海库存：厂内 6500（烟煤4000+褐煤2500），港口 3000，在途 99999（必须排除）
        # 香海库存：厂内 1000，港口 2000，在途 50000（必须排除）
        sess.add_all([
            CoalInventoryData(company="BeiHai", company_cn="北海热电厂", coal_type="bituminous", coal_type_cn="烟煤",
                              storage_type="coal_at_plant", storage_type_cn="厂内存煤", value=4000, date=target, operation_time=now_dt),
            CoalInventoryData(company="BeiHai", company_cn="北海热电厂", coal_type="lignite", coal_type_cn="褐煤",
                              storage_type="coal_at_plant", storage_type_cn="厂内存煤", value=2500, date=target, operation_time=now_dt),
            CoalInventoryData(company="BeiHai", company_cn="北海热电厂", coal_type="bituminous", coal_type_cn="烟煤",
                              storage_type="coal_at_port", storage_type_cn="港口存煤", value=3000, date=target, operation_time=now_dt),
            CoalInventoryData(company="BeiHai", company_cn="北海热电厂", coal_type="bituminous", coal_type_cn="烟煤",
                              storage_type="coal_in_transit", storage_type_cn="在途煤炭", value=99999, date=target, operation_time=now_dt),
            CoalInventoryData(company="XiangHai", company_cn="香海热电厂", coal_type="bituminous", coal_type_cn="烟煤",
                              storage_type="coal_at_plant", storage_type_cn="厂内存煤", value=1000, date=target, operation_time=now_dt),
            CoalInventoryData(company="XiangHai", company_cn="香海热电厂", coal_type="bituminous", coal_type_cn="烟煤",
                              storage_type="coal_at_port", storage_type_cn="港口存煤", value=2000, date=target, operation_time=now_dt),
            CoalInventoryData(company="XiangHai", company_cn="香海热电厂", coal_type="bituminous", coal_type_cn="烟煤",
                              storage_type="coal_in_transit", storage_type_cn="在途煤炭", value=50000, date=target, operation_time=now_dt),
        ])

        # 北海原煤耗量：窗口 [12-19, 12-23] 内每天 热电联产表(800) + 水炉表(200) = 1000 吨/天
        # 故意放入窗口外 12-18(5000) 和未来日 12-24(9000)，验证均不被纳入
        for offset, co_gen, water in [(-5, 5000, 0), (-4, 800, 200), (-3, 800, 200), (-2, 800, 200), (-1, 800, 200), (0, 800, 200), (1, 9000, 0)]:
            d = target + timedelta(days=offset)
            sess.add(DailyBasicData(company="BeiHai", company_cn="北海热电厂", sheet_name="1.北海热电厂（热电联产）表",
                                    item="consumption_amount_raw_coal", item_cn="原煤耗量", value=co_gen, date=d, operation_time=now_dt))
            if water:
                sess.add(DailyBasicData(company="BeiHai", company_cn="北海热电厂", sheet_name="2.北海热电厂（水炉）表",
                                        item="consumption_amount_raw_coal", item_cn="原煤耗量", value=water, date=d, operation_time=now_dt))

        # 香海原煤耗量：5 天内仅有 2 天 >0（400 和 600），1 天为 0，2 天缺报 -> 有效天数 2，日均 500
        sess.add_all([
            DailyBasicData(company="XiangHai", company_cn="香海热电厂", sheet_name="4.香海热电厂表",
                           item="consumption_amount_raw_coal", item_cn="原煤耗量", value=400, date=date(2026, 12, 19), operation_time=now_dt),
            DailyBasicData(company="XiangHai", company_cn="香海热电厂", sheet_name="4.香海热电厂表",
                           item="consumption_amount_raw_coal", item_cn="原煤耗量", value=0, date=date(2026, 12, 21), operation_time=now_dt),
            DailyBasicData(company="XiangHai", company_cn="香海热电厂", sheet_name="4.香海热电厂表",
                           item="consumption_amount_raw_coal", item_cn="原煤耗量", value=600, date=date(2026, 12, 23), operation_time=now_dt),
        ])
        sess.commit()

        # 1. 不含（comparable）模式：正常计算
        sec_comp = _new_section()
        _fill_coal_inventory(sess, sec_comp, target, scope_policy=_policy("comparable", "2026-12-16", "end_period"))
        burn = sec_comp["预计可烧天数"]
        assert burn["测算窗口天数"] == 5
        assert burn["窗口起止"] == ["2026-12-19", "2026-12-23"]
        assert burn["完整库存口径"] == "厂内+港口"
        assert set(burn["单位明细"].keys()) == {"北海热电厂", "香海热电厂"}

        bh = burn["单位明细"]["北海热电厂"]
        assert bh["avg_daily_raw_coal"] == 1000.0
        assert bh["valid_days"] == 5
        # 6500/1000 = 6.5 -> ROUND_HALF_UP 为 7（验证非银行家舍入）
        assert bh["plant_days"] == 7
        assert bh["plant_days_exact"] == 6.5
        # (6500+3000)/1000 = 9.5 -> ROUND_HALF_UP 为 10（不含在途 99999）
        assert bh["with_port_days"] == 10
        assert bh["with_port_days_exact"] == 9.5

        xh = burn["单位明细"]["香海热电厂"]
        assert xh["avg_daily_raw_coal"] == 500.0
        assert xh["valid_days"] == 2
        assert xh["plant_days"] == 2
        assert xh["with_port_days"] == 6

        # 2. 含（normal）模式与停报（stop_report）模式：不生成预计可烧天数
        sec_norm = _new_section()
        _fill_coal_inventory(sess, sec_norm, target, scope_policy=_policy("normal", None, "end_period"))
        assert "预计可烧天数" not in sec_norm

        sec_stop = _new_section()
        _fill_coal_inventory(sess, sec_stop, target, scope_policy=_policy("stop_report", "2026-12-16", "end_period"))
        assert "预计可烧天数" not in sec_stop

        # 3. 无库存记录日：返回 None，不误算为 0 天
        sec_empty = _new_section()
        _fill_coal_inventory(sess, sec_empty, date(2026, 12, 22), scope_policy=_policy("comparable", "2026-12-16", "end_period"))
        bh_empty = sec_empty["预计可烧天数"]["单位明细"]["北海热电厂"]
        assert bh_empty["plant_days"] is None
        assert bh_empty["with_port_days"] is None
