"""静态全月标煤计划执行：只读月计划及月初至业务日实际，不调用动态分解。"""

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from sqlalchemy import text
from backend.services.heating_metrics.unit_scope import resolve_scope_policy


def _tons(value, unit):
    if value is None:
        return None
    factor = {'吨': 1, '吨标煤': 1, 't': 1, 'tce': 1, '万吨': 10000, '万吨标煤': 10000}.get(str(unit or '').strip())
    if factor is None:
        return None
    try:
        result = Decimal(str(value)) * factor
        return result if result.is_finite() and result >= 0 else None
    except (InvalidOperation, ValueError):
        return None


def build_monthly_coal_progress(
    biz_date,
    plan_rows,
    actual_rows,
    units,
    hierarchy,
    *,
    actual_start=None,
    scope_policy=None,
    ignore_direct_group_plan=None,
):
    """保持集团/主城区直报计划优先；汇总行不与下属单位重复相加，并响应北部三家口径模式。"""
    policy = scope_policy or resolve_scope_policy()
    anchor = date.fromisoformat(biz_date)
    start_boundary = actual_start or anchor.replace(day=1)
    month_start = anchor.replace(day=1)
    expected = max(0, (anchor - start_boundary).days + 1)
    skip_group_direct = (
        policy.should_use_retained_coal_plan_sum(month_start)
        if ignore_direct_group_plan is None
        else bool(ignore_direct_group_plan)
    )

    def _unit_expected(company_code):
        if policy.is_comparable and policy.is_north_three(company_code):
            return 0
        if policy.is_stop_report and policy.cutoff_date and policy.is_north_three(company_code):
            stop_last = min(anchor, policy.cutoff_date - timedelta(days=1))
            return max(0, (stop_last - start_boundary).days + 1)
        return expected

    plans, actuals = {}, {}
    for row in plan_rows:
        code = row['company']
        if policy.is_comparable and policy.is_north_three(code):
            continue
        if code == 'Group' and skip_group_direct:
            continue
        if code in plans:
            plans[code] = None
        else:
            plans[code] = _tons(row['value'], row['unit'])
    for row in actual_rows:
        code = row['company']
        if policy.is_comparable and policy.is_north_three(code):
            continue
        raw_dates = [str(day)[:10] for day in (row.get('dates') or [])]
        if policy.is_stop_report and policy.cutoff_date and policy.is_north_three(code):
            cutoff_iso = policy.cutoff_date.isoformat()
            if raw_dates and all(day >= cutoff_iso for day in raw_dates):
                continue
        entry = actuals.setdefault(code, {'value': Decimal(0), 'days': set(), 'invalid': False})
        value = _tons(row['value'], row['unit'])
        if value is None:
            entry['invalid'] = True
        else:
            entry['value'] += value
        entry['days'].update(raw_dates)

    applicable = set(plans) | set(actuals)
    results = []
    active_units = [u for u in units if not (policy.hide_north_three_in_display and policy.is_north_three(u['company']))]
    for unit in active_units:
        code = unit['company']
        # 与现有看板一致：研究院不参与标煤统计；供热公司有标煤记录时才列示。
        if code == 'YanJiuYuan' or (code == 'GongRe' and code not in applicable):
            continue
        members = [
            member
            for member in hierarchy.get(code, [])
            if member in applicable and not (policy.hide_north_three_in_display and policy.is_north_three(member))
        ]
        plan_members = (
            [member for member in members if not (code == 'Group' and skip_group_direct and policy.is_north_three(member))]
        )
        plan = plans.get(code)
        plan_source = 'direct' if code in plans else 'missing'
        if code not in plans and plan_members and all(plans.get(m) is not None for m in plan_members):
            plan = sum((plans[m] for m in plan_members), Decimal(0))
            plan_source = 'rollup'
        unit_expected = _unit_expected(code)
        if code in hierarchy:
            active_members = [m for m in members if _unit_expected(m) > 0]
            entries = [(m, actuals.get(m)) for m in active_members]
            available = [e for _, e in entries if e is not None and e['days']]
            if active_members:
                actual = sum((e['value'] for e in available), Decimal(0)) if available else None
                complete = all(
                    e is not None and not e['invalid'] and len(e['days']) == _unit_expected(m)
                    for m, e in entries
                )
                days = min((len(e['days']) if e is not None else 0 for _, e in entries), default=0)
                invalid = any(e is not None and e['invalid'] for _, e in entries)
            else:
                actual, complete, days, invalid = (None, False, 0, False) if expected == 0 else (Decimal(0), True, 0, False)
        elif unit_expected == 0 and expected > 0 and policy.is_stop_report and policy.is_north_three(code):
            actual, days, invalid, complete = Decimal(0), 0, False, True
        else:
            entry = actuals.get(code)
            actual = entry['value'] if entry is not None and entry['days'] else None
            days = len(entry['days']) if entry else 0
            invalid = bool(entry and entry['invalid'])
            complete = days == unit_expected and not invalid
        if invalid:
            actual = None
        if plan is None:
            status = 'missing_plan'
        elif plan == 0:
            status = 'zero_plan'
        elif actual is None:
            status = 'missing_actual'
        elif not complete:
            status = 'incomplete_actual'
        else:
            status = 'over_plan' if actual > plan else 'ready'
        ratio = actual / plan * 100 if status in ('ready', 'over_plan') else None
        remaining = plan - actual if plan is not None and actual is not None and complete else None
        results.append({'company': code, 'company_cn': unit['company_cn'], 'is_rollup': code in hierarchy,
                        'plan_value': float(plan) if plan is not None else None, 'plan_source': plan_source,
                        'actual_value': float(actual) if actual is not None else None,
                        'completion_percent': float(ratio) if ratio is not None else None,
                        'remaining_value': float(remaining) if remaining is not None else None,
                        'status': status, 'reported_days': days, 'expected_days': unit_expected})
    hide_north_three = policy.should_hide_north_three(anchor)
    if hide_north_three:
        results = [r for r in results if not policy.is_north_three(r['company'])]
    return {
        'ok': True,
        'biz_date': biz_date,
        'month': biz_date[:7],
        'unit': '吨标煤',
        'scope_mode': policy.mode,
        'hide_north_three': hide_north_three,
        'items': results,
    }


def _coal_actual_scope_sql(policy):
    if policy.is_comparable:
        return " AND company NOT IN ('JinZhou', 'BeiFang', 'JinPu')", {}
    if policy.is_stop_report and policy.cutoff_date:
        return " AND NOT (company IN ('JinZhou', 'BeiFang', 'JinPu') AND date >= :cutoff_date)", {'cutoff_date': policy.cutoff_date}
    return '', {}


def get_monthly_coal_progress(session, biz_date, units, hierarchy, *, include_season=False, scope_policy=None):
    policy = scope_policy or resolve_scope_policy()
    anchor = date.fromisoformat(biz_date)
    month_start = anchor.replace(day=1)
    plans = session.execute(text('''SELECT company,value,unit FROM paln_and_real_month_data
        WHERE period=:month_start AND type='plan' AND item='consumption_std_coal' '''), {'month_start': month_start.isoformat()}).mappings().all()
    scope_sql, scope_params = _coal_actual_scope_sql(policy)
    # 原生标煤耗量与现有DailyDashboardEngine的公司/集团月累计采用同一底表和指标。
    actuals = session.execute(text(f'''SELECT company,unit,SUM(value) AS value,
        ARRAY_AGG(DISTINCT date) FILTER (WHERE value IS NOT NULL) AS dates
        FROM daily_basic_data WHERE item='consumption_std_coal' AND date BETWEEN :month_start AND :biz_date{scope_sql}
        GROUP BY company,unit'''), {'month_start': month_start, 'biz_date': anchor, **scope_params}).mappings().all()
    result = build_monthly_coal_progress(biz_date, plans, actuals, units, hierarchy, scope_policy=policy)
    if include_season:
        result['season'] = get_season_coal_progress(session, biz_date, units, hierarchy, scope_policy=policy)
    return result


def get_season_coal_progress(session, biz_date, units, hierarchy, *, scope_policy=None):
    """实际复用看板统计边界，计划按该期编制月份求和，缺编制月不冒充完整计划。"""
    from backend.services.heating_metrics.season_utils import get_season_windows
    policy = scope_policy or resolve_scope_policy()
    windows = get_season_windows(biz_date)
    start, end = windows['biz_season_start'], windows['biz_season_end']
    cutoff = min(date.fromisoformat(biz_date), end)
    months = []
    cursor = start.replace(day=1)
    while cursor <= end:
        months.append(cursor.isoformat())
        cursor = date(cursor.year + (cursor.month == 12), cursor.month % 12 + 1, 1)
    # 用户已确认：25—26全期计划仅编制11月至3月；统计截止日4月5日不增加计划月份。
    # 只限定该历史期的计划范围，实际累计边界与其他供暖期均保持原规则。
    if windows['biz_period'] == '25-26':
        months = ['2025-11-01', '2025-12-01', '2026-01-01', '2026-02-01', '2026-03-01']
    plans = session.execute(text('''SELECT company,period,value,unit FROM paln_and_real_month_data
        WHERE period BETWEEN :first_month AND :last_month AND type='plan' AND item='consumption_std_coal' '''),
        {'first_month': months[0], 'last_month': months[-1]}).mappings().all()
    scope_sql, scope_params = _coal_actual_scope_sql(policy)
    actuals = session.execute(text(f'''SELECT company,unit,SUM(value) AS value,
        ARRAY_AGG(DISTINCT date) FILTER (WHERE value IS NOT NULL) AS dates
        FROM daily_basic_data WHERE item='consumption_std_coal' AND date BETWEEN :season_start AND :biz_date{scope_sql}
        GROUP BY company,unit'''), {'season_start': start, 'biz_date': cutoff, **scope_params}).mappings().all()
    # 每个月先按既有“直报优先、成员兜底”及月份归属口径求计划，再合并全期，避免父子重复。
    month_results = [
        build_monthly_coal_progress(month, [r for r in plans if str(r['period'])[:10] == month], [], units, hierarchy, scope_policy=policy)['items']
        for month in months
    ]
    applicable = {r['company'] for r in plans} | {r['company'] for r in actuals} | set(hierarchy)
    totals = []
    active_units = [u for u in units if not (policy.hide_north_three_in_display and policy.is_north_three(u['company']))]
    for unit in active_units:
        code = unit['company']
        if code not in applicable:
            continue
        values = [next((r['plan_value'] for r in rows if r['company'] == code), None) for rows in month_results]
        total = sum((Decimal(str(v)) for v in values), Decimal(0)) if all(v is not None for v in values) else None
        totals.append({'company': code, 'value': total, 'unit': '吨标煤'})
    result = build_monthly_coal_progress(
        cutoff.isoformat(),
        totals,
        actuals,
        units,
        hierarchy,
        actual_start=start,
        scope_policy=policy,
        ignore_direct_group_plan=False,
    )
    result.update({'period': windows['biz_period'], 'start_date': start.isoformat(), 'end_date': end.isoformat(), 'actual_end_date': cutoff.isoformat(), 'plan_months': months})
    return result
