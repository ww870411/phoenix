"""原文保留、跨日、限定主语承接及旧拆分记录的回归；不写数据库。"""

import unittest
from backend.projects.daily_report_25_26.services.dispatch_operations import split_operations, split_timed_clauses, event_time_fields
from backend.projects.daily_report_25_26.services.dispatch_reconciliation import reconcile_report
from backend.projects.daily_report_25_26.services.dispatch_extractor import UnifiedDispatchExtractor


def operation(time, text, org='北海电厂', **extra):
    return dict(time=time, raw_description=text, responsible_org=org, **extra)


class DispatchOperationTests(unittest.TestCase):
    def imported(self, *rows, day='2026-12-16'):
        extractor = UnifiedDispatchExtractor([], [[['时间', '生产运行情况'], *rows]])
        events = extractor.extract_operations_and_tickets()[0]['events']
        items = split_operations(events, day)
        self.assertEqual(split_operations(items, day), items)
        return items

    def test_ticket_dates_split_across_rows_do_not_become_actions(self):
        ticket, restored = self.imported(['', '供热公司：'], ['', '签发工作票“民众支线查漏抢修DN200”工期 16/12'],
                                         ['19:00', '至17/12'], ['', '5:00。 17日1:00恢复。'])
        self.assertEqual(ticket['time_range'], '16/12 19:00至17/12 5:00')
        self.assertEqual(ticket['time_basis'], '工期开始')
        self.assertEqual(ticket['event_clock'], '19:00')
        self.assertTrue(ticket['is_ticket'])
        self.assertFalse(restored['is_ticket'])
        self.assertEqual(restored['time_range'], '')
        self.assertIn('民众支线', restored['raw_description'])
        self.assertEqual((restored['event_date'], restored['event_clock']), ('2026-12-17', '01:00'))
        self.assertEqual(ticket['source_description'], restored['source_description'])

    def test_ticket_name_wrap_header_and_completion(self):
        items = self.imported(['', '北海电厂 ；'], ['23:05', '#3高减投运。'], ['', '供热公司：'],
                              ['', '签发工作票“老造船DN400抽头施工（沿海街造船渔轮'],
                              ['', '西厂进户井旁） 工期:4/12 18:00至10/12 16:30。'],
                              ['12:50', '签发工作票“华城DN300抢修”工期17/12 13:30至17/12 20:00。20:54抢修工作结束完成上水。'])
        self.assertEqual(len(items), 4)
        self.assertIn('造船渔轮西厂', items[1]['raw_description'])
        self.assertEqual(items[2]['time'], '12:50')
        self.assertNotIn('time_basis', items[2])
        self.assertEqual(items[3]['time'], '20:54')
        self.assertNotIn('工期', items[3]['raw_description'])
        self.assertEqual(items[3]['pipe_size'], 'DN300')

    def test_period_belongs_to_ticket_not_close_operation(self):
        ticket, close = self.imported(['', '发工作票一份:“高温水网DN400抢修”'],
                                      ['21:53', '工期: 23/11 19:30~24/11 8:30。21:53关闭DN400大门'],
                                      day='2026-11-23')
        self.assertEqual(ticket['event_clock'], '19:30')
        self.assertEqual(close['event_clock'], '21:53')
        self.assertFalse(close['is_ticket'])
        self.assertEqual(close['time_range'], '')
        self.assertEqual(close['action'], '关闭倒闸')

    def test_plans_distinct_tickets_and_organization_boundaries(self):
        items = self.imported(['', '签发工作票“第一支线”工期16/12 9:00至16/12 12:00。13:00预计恢复。'],
                              ['', '签发工作票“第二支线（支路'], ['', '金州电厂：'], ['', '西侧）处理完成。'])
        self.assertEqual(len(items), 3)
        self.assertIn('预计恢复', items[0]['raw_description'])
        self.assertEqual(items[2]['responsible_org'], '金州热电')

    def test_slash_pair_requires_matching_clocks_and_actions(self):
        items = self.imported(['19:29/5日3:16', '#2水炉点火/并热网运行。'],
                              ['14:50/18:00', '#4机冲转/#4机与系统并列'], day='2025-11-04')
        self.assertEqual([e['event_clock'] for e in items], ['19:29', '03:16', '14:50', '18:00'])
        self.assertEqual(items[1]['event_date'], '2025-11-05')
        self.assertEqual(items[1]['main_description'], '#2水炉并热网')
        self.assertEqual(items[1]['source_time'], '19:29/5日3:16')
        for t, body in [('1:20/3:00', '#2炉点火'), ('1:20/24:15', '#2炉点火/并汽'),
                        ('1:20/3:00', '#2炉点火/预计并汽')]:
            self.assertEqual(split_timed_clauses(t, body), [(t, body)])

    def test_same_source_subject_and_day_do_not_leak_to_other_operations(self):
        items = self.imported(['17日2:25', '#6炉点火,4:40停油枪接带负荷。'],
                              ['9:05', '#3高减退出运行,13:55投运。'],
                              ['12:38', '关闭高温水莲花山支线DN800大门消缺,17:26恢复。'],
                              ['17:51', '#4汽炉乙吸风机跳闸（变频器故障）,18:30工频启动恢复,22:30切换至变频运行。'],
                              ['13:44', '#3机跳闸,#3、4炉停炉,#2首站停运。跳闸原因正在排查。'])
        self.assertEqual(len(items), 10)
        self.assertEqual(items[1]['event_date'], '2026-12-17')
        self.assertEqual(items[1]['raw_description'], '#6炉停油枪接带负荷')
        self.assertEqual(items[3]['event_date'], '2026-12-16')
        self.assertEqual(items[3]['raw_description'], '#3高减投运')
        self.assertEqual(items[5]['raw_description'], '高温水莲花山支线DN800大门恢复')
        self.assertTrue(items[8]['raw_description'].startswith('#4汽炉乙吸风机'))
        self.assertIn('跳闸原因', items[9]['raw_description'])
        self.assertTrue(items[8]['exclude_main_inference'])

    def test_comments_and_auxiliary_actions_are_not_split_at_punctuation(self):
        for text in ('#2高减投运。首站开始加热提温,东、西网厂内部分暖管。', '香北联络管开始暖管,送汽。', '#1机低真空尖峰加热器投运。'):
            result = split_operations([operation('20:50', text)], '2026-10-31')
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]['raw_description'], text)
            self.assertTrue(result[0]['exclude_main_inference'])

    def test_network_restoration_keeps_date_subject_and_reason(self):
        text = '高温水网唐山支线停运,处理漏点,1日1:40恢复。'
        result = split_operations([operation('20:00', text, '供热公司')], '2026-10-31')
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]['raw_description'], '高温水网唐山支线停运,处理漏点')
        self.assertEqual(result[1]['raw_description'], '高温水网唐山支线恢复')
        self.assertEqual((result[1]['time'], result[1]['event_date'], result[1]['event_clock']), ('1日1:40', '2026-11-01', '01:40'))
        self.assertTrue(all(e['source_description'] == text for e in result))
        self.assertEqual(split_operations(result, '2026-10-31'), result)

    def test_adjacent_legacy_main_operations_inherit_with_trace(self):
        result = split_operations([operation('15:40', '#1机并热网'), operation('15:46', '与系统并列')], '2026-10-31')
        self.assertEqual(result[1]['raw_description'], '#1机并列')
        self.assertTrue(result[1]['subject_inferred'])
        self.assertIn('相邻', result[1]['subject_inference_basis'])
        self.assertEqual(result[1]['source_description'], '与系统并列')

    def test_cross_org_time_gap_auxiliary_or_distinct_source_rows_block_inheritance(self):
        cases = [
            [operation('15:40', '#1机并热网'), operation('15:46', '与系统并列', '香海电厂')],
            [operation('15:40', '#1机并热网'), operation('17:00', '与系统并列')],
            [operation('15:40', '#1机并热网'), operation('15:41', '#2泵投运'), operation('15:46', '与系统并列')],
            [operation('15:40', '#1机并热网', source_group='a'), operation('15:46', '与系统并列', source_group='b')],
        ]
        for events in cases:
            self.assertTrue(split_operations(events, '2026-10-31')[-1]['exclude_main_inference'])

    def test_extractor_and_reconciler_share_time_splitting_without_losing_subject(self):
        text = '#4汽炉并汽,17:30 粉仓烧空停炉。'
        parts = UnifiedDispatchExtractor.split_compound_event('10:30', text)
        source = [operation(time, desc, source_group='row1', source_description=text, source_time='10:30') for time, desc in parts]
        result = split_operations(source, '2026-03-23')
        self.assertEqual([(e['time'], e['raw_description']) for e in result], [('10:30', '#4汽炉并汽'), ('17:30', '#4汽炉停炉')])
        self.assertEqual(split_operations(result, '2026-03-23'), result)

    def test_legacy_fragmented_and_v1_records_rebuild_once(self):
        text = '高温水网唐山支线停运,处理漏点,1日1:40恢复。'
        fragments = [operation(time, desc, '供热公司', source_description=text, exclude_main_inference=True) for time, desc in [('20:00', '高温水网唐山支线停运'), ('20:00', '处理漏点'), ('20:00', '1日'), ('1:40', '恢复')]]
        result = split_operations(fragments, '2026-10-31')
        self.assertEqual(len(result), 2)
        self.assertEqual(result[-1]['event_date'], '2026-11-01')
        text = '#4汽炉并汽,17:30 粉仓烧空停炉。'
        old = [operation('10:30', '#4汽炉并汽', source_description=text, operation_split_version=1), operation('17:30', '#4汽炉停炉', source_description=text, operation_split_version=1)]
        self.assertEqual(len(split_operations(old, '2026-03-23')), 2)

    def test_date_prefixes_month_year_leap_and_invalid_clock(self):
        for text, biz, expected in [('1日3:00', '2026-10-31', '2026-11-01'), ('次日03:00', '2026-12-31', '2027-01-01'), ('1日01:40', '2026-12-31', '2027-01-01'), ('29日1:00', '2028-02-28', '2028-02-29'), ('11月1日1:40', '2026-10-31', '2026-11-01')]:
            self.assertEqual(event_time_fields(text, biz)['event_date'], expected)
        self.assertEqual(event_time_fields('1日26:00', '2026-10-31'), {})
        self.assertEqual(event_time_fields('30日1:00', '2026-02-28'), {})

    def test_tickets_keep_duration_and_body_intact(self):
        text = '签发工作票，工期10/31 20:00至11/1 1:40，抢修管线。'
        result = split_operations([operation('20:00', text, is_ticket=True)], '2026-10-31')
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['raw_description'], text)
        self.assertEqual(split_timed_clauses('20:00', text), [('20:00', text)])

    def test_plan_before_clock_stays_with_operation_and_never_becomes_fact(self):
        result = split_operations([operation('', '预计17:30#1机并列')], '2026-10-31')
        self.assertEqual(len(result), 1)
        self.assertIn('预计', result[0]['raw_description'])
        self.assertTrue(result[0]['exclude_main_inference'])

    def test_next_day_main_action_does_not_override_report_day_state(self):
        r = reconcile_report({'biz_date': '2026-10-31', 'boiler_turbine_status': [{'unit_or_plant': '北海热电联产', 'standard_name': '#1汽机', 'facility_type': '汽机', 'status': '备用'}], 'operations_and_tickets': [operation('1日03:00', '#1机并列')]})
        self.assertEqual(r['boiler_turbine_status'][0]['status'], '备用')
        self.assertFalse(r['status_conflicts'])
        self.assertEqual(r['boiler_turbine_status'][0]['main_events'][0]['event_date'], '2026-11-01')

    def test_unbound_main_action_or_invalid_date_emits_review_warning(self):
        result = split_operations([operation('15:46', '与系统并列')], '2026-10-31')
        self.assertTrue(result[0]['parse_warnings'])
        invalid = split_operations([operation('1日26:00', '#1机并列')], '2026-10-31')
        self.assertNotIn('event_date', invalid[0])
        self.assertTrue(invalid[0]['parse_warnings'])

    def test_routine_normal_summary_does_not_default_to_beihai(self):
        # 无显式单位抬头且无时刻的全网“运行正常”汇总句，不应归入默认“北海电厂”
        items = self.imported(['', '热源厂、高温水网及蒸汽管网运行正常。'], day='2026-03-17')
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['responsible_org'], '')
        self.assertTrue(items[0]['source_group'].startswith('routine:'))

        # 显式出现单位抬头时，保留原单位归属
        explicit_items = self.imported(['', '北海电厂：'], ['', '热源厂、高温水网及蒸汽管网运行正常。'], day='2026-03-17')
        self.assertEqual(len(explicit_items), 1)
        self.assertEqual(explicit_items[0]['responsible_org'], '北海电厂')

        # 历史无抬头的实际设备操作仍保留默认“北海电厂”兼容行为
        op_items = self.imported(['08:30', '#1汽炉点火。'], day='2026-03-17')
        self.assertEqual(len(op_items), 1)
        self.assertEqual(op_items[0]['responsible_org'], '北海电厂')

    def test_planned_stop_fault_reason_shorthand_and_repair_text(self):
        from backend.projects.daily_report_25_26.services.dispatch_operations import (
            action_status,
            format_repair_event_text,
        )
        # “按计划”属于已发生的非事故停运，“计划”仍视为未执行事项排除
        planned_done = split_operations([operation('11:35', '#4汽炉按计划停炉。')], '2026-12-16')
        self.assertEqual(planned_done[0]['main_description'], '#4汽炉停炉')
        self.assertFalse(planned_done[0].get('exclude_main_inference', False))

        # 故障停炉、停止点炉、原因逗号隔开、解汽熄火、锅炉简称
        cases = [
            ('18:32', '#2汽炉停炉（水冷壁爆管）', '#2汽炉停炉'),
            ('10:55', '#2炉停止点炉（汽包北侧人孔门端盖漏汽）。', '#2炉停止点炉'),
            ('19:40', '#4炉因水冷壁漏泄,停炉。', '#4炉停炉'),
            ('20:35', '#3点火', '#3点火'),
            ('22:53', '#3并汽', '#3并汽'),
        ]
        for clock, desc, expected in cases:
            res = split_operations([operation(clock, desc, '香海电厂')], '2026-12-06')
            self.assertEqual(res[0]['main_description'], expected, desc)

        # 水炉“接带负荷 / 停油枪接带负荷”映射为运行
        self.assertEqual(action_status('接带负荷'), '运行')
        self.assertEqual(action_status('停油枪接带负荷'), '运行')
        self.assertEqual(action_status('停止点炉'), '停运')
        self.assertEqual(action_status('解汽'), '停运')
        self.assertEqual(action_status('熄火'), '停运')

        # 24:00 允许归并当日末，24:15 仍拒绝
        self.assertEqual(event_time_fields('24:00', '2026-11-05'), {'event_date': '2026-11-05', 'event_clock': '24:00'})
        self.assertEqual(event_time_fields('24:15', '2026-12-17'), {})

        # 去掉“签发工作票”包装字样，保留核心抢修内容与工期
        cleaned = format_repair_event_text('签发工作票“高温水星海商城支线DN150查漏抢修”,工期 24/12.19:00至25/12.8:00。')
        self.assertEqual(cleaned, '高温水星海商城支线DN150查漏抢修 工期 24/12.19:00至25/12.8:00。')
        self.assertNotIn('工作票', cleaned)

        # 供热公司简称“关...隔离门查漏,恢复”应自动补全主语
        branch_ops = split_operations([operation('12:20', '关高温水磐海支线隔离门查漏,15:10恢复。', '供热公司')], '2026-12-23')
        self.assertEqual(len(branch_ops), 2)
        self.assertEqual(branch_ops[1]['raw_description'], '高温水磐海支线隔离门恢复')
        self.assertTrue(branch_ops[1]['subject_inferred'])


if __name__ == '__main__':
    unittest.main()
