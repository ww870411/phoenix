# -*- coding: utf-8 -*-
"""
智慧供热旁路精算与质检平台 —— 数据清洗与过滤透视服务。

将分散在采集清洗引擎（cleaning_engine）、表底校准（collector_engine）与
查询汇总层（report_query_service）中的过滤、纠偏、降级和剔除行为，
按“换热站 / 商业用户 / 热源与网口 / 居民室温”四大主体拆分为可点击下钻的
流水线关卡结构，全部使用直观易懂的供热业务语言输出：
1. 每条规则的通俗原理与判定阈值；
2. 选定日期（或单小时）的真实命中站点/户数及“原始值 -> 清洗后”对照明细；
3. 清洗前原始总量 vs 清洗后正式报表总量的对账摘要。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import text

from backend.db.database_daily_report_25_26 import engine
from backend.projects.smart_heating_platform.services.cleaning_engine import (
    EAST_8,
    STATION_METER_SCALE_FACTORS,
    UPSTREAM_MAX_HEAT_GJH,
)
from backend.projects.smart_heating_platform.services.db_schema import ensure_smart_heating_fact_tables
from backend.projects.smart_heating_platform.services.report_query_service import (
    _detect_broken_meter_stations,
    _detect_zero_heat_station_days,
    _f,
    _num_differs,
    _round,
)

MAX_RULE_SAMPLES = 50
MAX_STAGE_VIEW_SAMPLES = 500

_VALUE_SOURCE_LABELS: Dict[str, str] = {
    "REAL": "源站实测原值",
    "MASKED_PREV_HOLD": "屏蔽异常值，改用前 6 小时内最后一次正常读数顶替",
    "INTERP_TEMP_OFFLINE": "短时离线，改用前 6 小时内最后一次正常读数顶替",
    "OFFLINE_PERMANENT": "长期离线（留空不造数）",
    "SOURCE_EMPTY": "源站未返回数据（已留空）",
}


def _humanize_source(val_src: str) -> str:
    return _VALUE_SOURCE_LABELS.get(val_src, val_src or "已清洗修正")


def _fmt_val(val: Any, unit: str = "", digits: int = 2) -> str:
    num = _f(val)
    if num is None:
        return "空"
    txt = f"{num:.{digits}f}".rstrip("0").rstrip(".") if digits > 0 else f"{num:.0f}"
    if txt == "-0":
        txt = "0"
    return f"{txt}{unit}"


def _fmt_num_simple(val: Any) -> str:
    return _fmt_val(val, "", 1)


def _fmt_hour(dt: Any) -> str:
    if isinstance(dt, datetime):
        return dt.astimezone(EAST_8).strftime("%m-%d %H:00")
    return str(dt or "")


def _split_tags(tag_text: Any) -> List[str]:
    return [t.strip() for t in str(tag_text or "").split(",") if t.strip()]


def _make_rule(
    rule_id: str,
    title: str,
    owner_label: str,
    plain_rule: str,
    strategy: str,
    samples: Sequence[Dict[str, Any]],
    *,
    entity_key: str = "entity_name",
    extra_note: Optional[str] = None,
) -> Dict[str, Any]:
    """构造统一的流水线过滤规则节点，去重统计命中主体数并截断展示明细。"""
    sample_list = list(samples)
    uniq_entities = {str(item.get(entity_key) or item.get("entity_id") or idx) for idx, item in enumerate(sample_list)}
    return {
        "rule_id": rule_id,
        "title": title,
        "owner_label": owner_label,
        "status": "triggered" if sample_list else "standby",
        "hit_entities_count": len(uniq_entities),
        "hit_records_count": len(sample_list),
        "plain_rule": plain_rule,
        "strategy": strategy,
        "extra_note": extra_note,
        "samples": sample_list[:MAX_RULE_SAMPLES],
        "truncated": len(sample_list) > MAX_RULE_SAMPLES,
    }


def _ticket_sample(t: Dict[str, Any], clean_hint: str) -> Dict[str, Any]:
    return {
        "entity_id": t.get("entity_id") or "",
        "entity_name": t.get("entity_name") or "",
        "biz_hour": _fmt_hour(t.get("biz_hour")),
        "raw_text": t.get("raw_value_text") or "-",
        "clean_text": clean_hint,
        "note": t.get("clean_strategy") or t.get("rule_desc") or "",
    }


def _make_stage_inspector(
    view_id: str,
    badge_label: str,
    title: str,
    owner_label: str,
    plain_rule: str,
    strategy: str,
    records: Sequence[Dict[str, Any]],
    *,
    col_raw_title: Optional[str] = None,
    col_clean_title: Optional[str] = None,
) -> Dict[str, Any]:
    """为阶段卡或单指标结果生成可点击下钻的全量主体明细清单。"""
    rec_list = list(records)
    return {
        "rule_id": view_id,
        "badge_label": badge_label,
        "title": title,
        "owner_label": owner_label,
        "status": "inspector",
        "hit_entities_count": len(rec_list),
        "hit_records_count": len(rec_list),
        "plain_rule": plain_rule,
        "strategy": strategy,
        "col_raw_title": col_raw_title,
        "col_clean_title": col_clean_title,
        "samples": rec_list[:MAX_STAGE_VIEW_SAMPLES],
        "truncated": len(rec_list) > MAX_STAGE_VIEW_SAMPLES,
        "limit": MAX_STAGE_VIEW_SAMPLES,
    }


def _build_metric_stage_inspectors(
    prefix: str,
    metric_specs: List[Dict[str, Any]],
    per_metric_traces: Dict[str, List[Dict[str, Any]]],
    stage_configs: Sequence[Tuple[str, str, str, str]],
) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """为每个阶段的每项指标自动生成按本层变动优先排序的状态快照 inspector。"""
    result: Dict[str, Dict[str, Dict[str, Any]]] = {sid: {} for sid, _, _, _ in stage_configs}
    spec_by_key = {m["key"]: m for m in metric_specs}
    for key, traces in per_metric_traces.items():
        m = spec_by_key[key]
        label, unit = m["label"], m["unit"]
        for stage_id, step_no, role_label, action_desc in stage_configs:
            buckets: List[Tuple[int, str, Dict[str, Any]]] = []
            changed_cnt = 0
            valid_cnt = 0
            for item in traces:
                prio, is_valid_here, raw_t, clean_t, note_t = item["layers"][stage_id]
                if prio == 0:
                    changed_cnt += 1
                if is_valid_here:
                    valid_cnt += 1
                buckets.append((
                    prio,
                    item["entity_name"],
                    {
                        "entity_id": item["entity_id"],
                        "entity_name": item["entity_name"],
                        "biz_hour": item["biz_hour"],
                        "raw_text": raw_t,
                        "clean_text": clean_t,
                        "note": note_t,
                    },
                ))
            buckets.sort(key=lambda x: (x[0], x[1]))
            sorted_records = [b[2] for b in buckets]
            result[stage_id][key] = _make_stage_inspector(
                f"{prefix}_{stage_id}_{key}",
                f"{label}结果",
                f"{step_no} {role_label} · 「{label}」处理后快照（可用 {valid_cnt} {unit} · 本层变动 {changed_cnt} {unit}）",
                f"{step_no} {role_label}",
                action_desc,
                f"展示全量台账经 {step_no} 层作用后的「{label}」状态；本层新发生的拦截/纠偏/清洗/增益主体已置顶排序。",
                sorted_records,
                col_raw_title="进入本层前状态 / 原值",
                col_clean_title=f"经 {step_no} 作用后结果",
            )
    return result


def _build_funnel_stages(
    metric_specs: List[Dict[str, Any]],
    stage_defs: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """按 S(数据源) -> L0(拦截) -> L1/L2(过滤) -> G(增益补全) -> R(结果) 逐层递推各指标数量，保证守恒。"""
    running: Dict[str, int] = {m["key"]: int(m["total"]) for m in metric_specs}
    stages: List[Dict[str, Any]] = []
    for sdef in stage_defs:
        deduct_map: Dict[str, int] = sdef.get("deduct_map") or {}
        gain_map: Dict[str, int] = sdef.get("gain_map") or {}
        rescue_map: Dict[str, Tuple[int, str]] = sdef.get("rescue_map") or {}
        metric_inspectors: Dict[str, Dict[str, Any]] = sdef.get("metric_inspectors") or {}
        tracker: List[Dict[str, Any]] = []
        for m in metric_specs:
            key = m["key"]
            before = running[key]
            ded = max(0, min(before, int(deduct_map.get(key, 0))))
            gained = max(0, int(gain_map.get(key, 0)))
            after = before - ded + gained
            running[key] = after
            res_info = rescue_map.get(key)
            rescued_cnt = int(res_info[0]) if res_info else 0
            rescue_label = str(res_info[1]) if res_info else ""
            tracker.append({
                "key": key,
                "label": m["label"],
                "unit": m["unit"],
                "total": int(m["total"]),
                "before": before,
                "deducted": ded,
                "gained": gained,
                "rescued": rescued_cnt,
                "rescue_label": rescue_label,
                "remaining": after,
                "inspector": metric_inspectors.get(key),
            })
        stages.append({
            "stage_id": sdef["stage_id"],
            "step_no": sdef["step_no"],
            "role": sdef["role"],
            "role_label": sdef["role_label"],
            "title": sdef["title"],
            "subtitle": sdef["subtitle"],
            "accent": sdef["accent"],
            "entity_badge": sdef.get("entity_badge") or "",
            "metric_tracker": tracker,
            "metrics": sdef.get("metrics") or [],
            "rules": sdef.get("rules") or [],
            "stage_inspector": sdef.get("stage_inspector"),
        })
    return stages


def _build_station_pipeline(
    target_d: date,
    hour: Optional[int],
    stations_meta: List[Dict[str, Any]],
    st_rows: List[Dict[str, Any]],
    tickets: List[Dict[str, Any]],
    day_mode: str = "net",
) -> Dict[str, Any]:
    """构建换热站（242座）四阶段纯正清洗流水线。"""
    is_strict = hour is None and day_mode == "strict"
    meta_by_sid = {s["station_id"]: s for s in stations_meta}
    areas_by_sid = {s["station_id"]: _f(s.get("covered_area")) for s in stations_meta}
    broken_elec_notes, broken_water_notes = _detect_broken_meter_stations(st_rows, areas_by_sid)
    zero_heat_days = _detect_zero_heat_station_days(st_rows)

    st_tickets = [t for t in tickets if t.get("entity_type") == "STATION"]
    heat_jump_ticket_map: Dict[Tuple[str, str], Dict[str, Any]] = {}
    water_jump_tickets: List[Dict[str, Any]] = []
    elec_jump_tickets: List[Dict[str, Any]] = []
    for tk in st_tickets:
        if str(tk.get("fault_code") or "") == "METER_JUMP":
            raw_txt = str(tk.get("raw_value_text") or "")
            if "电表" in raw_txt or "f253" in raw_txt:
                elec_jump_tickets.append(tk)
            elif "补水" in raw_txt or "f254" in raw_txt:
                water_jump_tickets.append(tk)
            else:
                heat_jump_ticket_map[(str(tk.get("entity_id") or ""), _fmt_hour(tk.get("biz_hour")))] = tk

    missing_area_count = sum(1 for s in stations_meta if s.get("covered_area") is None)

    scale_samples: List[Dict[str, Any]] = []
    fallback_heat_samples: List[Dict[str, Any]] = []
    zero_heat_samples: List[Dict[str, Any]] = []
    sensor_hold_samples: List[Dict[str, Any]] = []
    empty_samples: List[Dict[str, Any]] = []

    raw_heat_total = 0.0
    clean_heat_total = 0.0
    has_raw_heat = False
    has_clean_heat = False
    meter_diff_sids: set[str] = set()
    fallback_sids: set[str] = set()
    empty_or_offline_sids: set[str] = set()
    present_sids: set[str] = set()

    for r in st_rows:
        sid = r["station_id"]
        st_meta = meta_by_sid.get(sid, {})
        sname = st_meta.get("name") or sid
        bh_txt = _fmt_hour(r.get("biz_hour"))
        tags = _split_tags(r.get("fault_tag"))
        val_src = str(r.get("value_source") or "")
        h_src = str(r.get("hour_heat_source") or "")

        if h_src != "SOURCE_EMPTY" and val_src != "SOURCE_EMPTY":
            present_sids.add(sid)
        else:
            empty_or_offline_sids.add(sid)
            empty_samples.append({
                "entity_id": sid,
                "entity_name": sname,
                "biz_hour": bh_txt,
                "raw_text": "源站这一小时没有传回任何历史记录",
                "clean_text": "留空（不强行造数）",
                "note": "源站未上报或历史表底缺失",
            })

        hr_raw = _f(r.get("hour_heat_raw_gj"))
        hr_clean = _f(r.get("hour_heat_gj"))
        if hr_raw is not None:
            raw_heat_total += hr_raw
            has_raw_heat = True
        if hr_clean is not None:
            clean_heat_total += hr_clean
            has_clean_heat = True

        if h_src == "METER_DIFF" and hr_clean is not None:
            meter_diff_sids.add(sid)
        elif h_src in ("FALLBACK_INTEGRAL_15M", "INTEGRAL_15M"):
            fallback_sids.add(sid)

        if sname in STATION_METER_SCALE_FACTORS and hr_raw is not None and hr_clean is not None and _num_differs(hr_raw, hr_clean):
            factor, note = STATION_METER_SCALE_FACTORS[sname]
            if abs(hr_clean - hr_raw * factor) <= max(1.0, abs(hr_raw * factor) * 0.2):
                scale_samples.append({
                    "entity_id": sid,
                    "entity_name": sname,
                    "biz_hour": bh_txt,
                    "raw_text": f"原表底差值 {_fmt_val(hr_raw, ' GJ')}",
                    "clean_text": f"按倍率折算为 {_fmt_val(hr_clean, ' GJ')} (×{factor})",
                    "note": note,
                })

        heat_tk = heat_jump_ticket_map.get((sid, bh_txt))
        if h_src == "FALLBACK_INTEGRAL_15M" or heat_tk is not None:
            raw_desc = (
                str(heat_tk.get("raw_value_text"))
                if (heat_tk and heat_tk.get("raw_value_text"))
                else f"原表底差值 {_fmt_val(hr_raw, ' GJ')}"
            )
            fallback_heat_samples.append({
                "entity_id": sid,
                "entity_name": sname,
                "biz_hour": bh_txt,
                "raw_text": raw_desc,
                "clean_text": f"改用瞬时热量积分 {_fmt_val(hr_clean, ' GJ')}",
                "note": "累计热表出现清零、倒走、突变跳表或与瞬时负荷相差超过 4 倍",
            })

        if "HEAT_METER_ZERO" in tags:
            zero_heat_samples.append({
                "entity_id": sid,
                "entity_name": sname,
                "biz_hour": bh_txt,
                "raw_text": f"流量 {_fmt_val(r.get('e1_clean'), ' t/h')}, 供/回温 {_fmt_val(r.get('e3_clean'), '℃')}/{_fmt_val(r.get('e4_clean'), '℃')}, 小时热 {_fmt_val(hr_clean, ' GJ')}",
                "clean_text": "保留 0/空，但在全平台标红告警",
                "note": zero_heat_days.get(sid) or "站点在线且明显在供热，但热表未走字",
            })

        has_sensor_fault = "SENSOR_OUT_OF_RANGE" in tags or "TEMP_INVERSION" in tags
        has_prev_hold = val_src in ("MASKED_PREV_HOLD", "INTERP_TEMP_OFFLINE")
        if has_sensor_fault or has_prev_hold:
            diffs = []
            for fld, lbl, u in (
                ("e3", "供温", "℃"),
                ("e4", "回温", "℃"),
                ("e7", "供压", "MPa"),
                ("e8", "回压", "MPa"),
                ("e11", "瞬时热量", "GJ/h"),
                ("e14", "瞬时补水", "t/h"),
            ):
                rv, cv = r.get(f"{fld}_raw"), r.get(f"{fld}_clean")
                if _num_differs(rv, cv):
                    diffs.append(f"{lbl} {_fmt_val(rv, u)} → {_fmt_val(cv, u)}")
            raw_summary = (
                "；".join(diffs)
                if diffs
                else (
                    f"供温 {_fmt_val(r.get('e3_raw'), '℃')}, 瞬热 {_fmt_val(r.get('e11_raw'), ' GJ/h')}"
                    if has_prev_hold
                    else "传感器读数超限或供回温倒挂"
                )
            )
            if has_prev_hold:
                clean_summary = f"已屏蔽并用前 6 小时正常值顶替（供温 {_fmt_val(r.get('e3_clean'), '℃')}, 瞬热 {_fmt_val(r.get('e11_clean'), ' GJ/h')}）"
                note_txt = "出现断路极值、倒挂或短时掉线，系统从前 6 小时内最后一次正常读数复制顶替（连续坏超 6 小时则留空）"
            else:
                clean_summary = _humanize_source(val_src)
                note_txt = "水温<=0℃或>150℃、压力<0或>2.5MPa、供温<=回温倒挂，或瞬时热量/补水超极限"
            sensor_hold_samples.append({
                "entity_id": sid,
                "entity_name": sname,
                "biz_hour": bh_txt,
                "raw_text": raw_summary,
                "clean_text": clean_summary,
                "note": note_txt,
            })

    seen_zero_sids = {item["entity_id"] for item in zero_heat_samples}
    for sid, msg in zero_heat_days.items():
        if sid not in seen_zero_sids:
            sname = (meta_by_sid.get(sid) or {}).get("name") or sid
            zero_heat_samples.append({
                "entity_id": sid,
                "entity_name": sname,
                "biz_hour": "全天综合判定",
                "raw_text": "全天在线，但小时耗热量始终 <= 0.01 GJ",
                "clean_text": "标红提示为「热表挂零/冻结站」",
                "note": msg,
            })

    broken_meter_samples: List[Dict[str, Any]] = []
    seen_water_sids: set[str] = set()
    seen_elec_sids: set[str] = set()
    for sid, msg in broken_water_notes.items():
        seen_water_sids.add(sid)
        sname = (meta_by_sid.get(sid) or {}).get("name") or sid
        broken_meter_samples.append({
            "entity_id": sid,
            "entity_name": sname,
            "biz_hour": "全天序列检查",
            "raw_text": "累计补水表底出现锯齿倒走或突变跳表",
            "clean_text": "改用瞬时补水流量积分，若仍异常则留空",
            "note": msg,
        })
    for tk in water_jump_tickets:
        sid = str(tk.get("entity_id") or "")
        if sid not in seen_water_sids:
            seen_water_sids.add(sid)
            broken_meter_samples.append(_ticket_sample(tk, "补水表异常，改用瞬时补水积分或留空"))
    for sid, msg in broken_elec_notes.items():
        seen_elec_sids.add(sid)
        sname = (meta_by_sid.get(sid) or {}).get("name") or sid
        broken_meter_samples.append({
            "entity_id": sid,
            "entity_name": sname,
            "biz_hour": "全天序列检查",
            "raw_text": "累计电表底出现锯齿倒走或突变跳表",
            "clean_text": "屏蔽当小时电耗（留空不计入榜单和日报）",
            "note": msg,
        })
    for tk in elec_jump_tickets:
        sid = str(tk.get("entity_id") or "")
        if sid not in seen_elec_sids:
            seen_elec_sids.add(sid)
            broken_meter_samples.append(_ticket_sample(tk, "电表异常，屏蔽当小时电耗（留空）"))

    # 按站建立记录索引（确保 L0 源头缺失与 L2 坏表拦截严格互斥、不重不漏）
    rows_by_sid: Dict[str, List[Dict[str, Any]]] = {}
    for r in st_rows:
        rows_by_sid.setdefault(r["station_id"], []).append(r)

    no_record_sids: set[str] = set()
    if st_rows:
        for st in stations_meta:
            sid = st["station_id"]
            srows = rows_by_sid.get(sid, [])
            if not srows:
                no_record_sids.add(sid)
                empty_or_offline_sids.add(sid)
                empty_samples.append({
                    "entity_id": sid,
                    "entity_name": st["name"],
                    "biz_hour": "全时段无记录",
                    "raw_text": "源站未传回任何记录",
                    "clean_text": "未放行，留空",
                    "note": "该站在所选时段内没有入库记录",
                })
            elif sid not in present_sids:
                no_record_sids.add(sid)

    missing_heat_samples: List[Dict[str, Any]] = []
    missing_heat_sids: set[str] = set()
    heat_pure_int_sids: set[str] = set()
    heat_gain_samples: List[Dict[str, Any]] = []
    missing_elec_samples: List[Dict[str, Any]] = []
    missing_elec_sids: set[str] = set()
    missing_water_samples: List[Dict[str, Any]] = []
    missing_water_all_sids: set[str] = set()
    missing_water_drop_sids: set[str] = set()
    water_rescued_sids: set[str] = set()
    water_gain_samples: List[Dict[str, Any]] = []
    missing_tp_samples: List[Dict[str, Any]] = []
    missing_tp_sids: set[str] = set()

    for st in stations_meta:
        sid = st["station_id"]
        sname = st["name"]
        srows = rows_by_sid.get(sid, [])
        if not srows or sid in no_record_sids:
            continue
        if is_strict and sid in empty_or_offline_sids:
            continue

        # 热量源头判断：无有效累计热表读数 -> 全放入 L0 拦截，有瞬时热量者由后续 G 层补全
        h_diff_hrs = sum(1 for r in srows if r.get("hour_heat_source") == "METER_DIFF" and _f(r.get("hour_heat_gj")) is not None)
        h_int_hrs = sum(1 for r in srows if r.get("hour_heat_source") in ("INTEGRAL_15M", "INTEGRAL_5M", "FALLBACK_INTEGRAL_15M") and _f(r.get("hour_heat_gj")) is not None)
        h_pure_int_hrs = sum(1 for r in srows if r.get("hour_heat_source") in ("INTEGRAL_15M", "INTEGRAL_5M") and _f(r.get("hour_heat_gj")) is not None)
        h_sum_all = sum((_f(r.get("hour_heat_gj")) or 0.0) for r in srows if _f(r.get("hour_heat_gj")) is not None)
        is_online_zero_day = (hour is None and sid in zero_heat_days and h_sum_all <= 0.01)

        if is_strict:
            any_empty_heat_hr = any(
                (_f(r.get("hour_heat_gj")) is None and _f(r.get("tot_j")) is None)
                or (str(r.get("hour_heat_source") or "") in ("", "NONE", "SOURCE_EMPTY") and _f(r.get("hour_heat_gj")) is None)
                for r in srows
            )
            if any_empty_heat_hr or all(_f(r.get("hour_heat_gj")) is None and _f(r.get("tot_j")) is None for r in srows):
                missing_heat_sids.add(sid)
                missing_heat_samples.append({
                    "entity_id": sid,
                    "entity_name": sname,
                    "biz_hour": f"覆盖 {len(srows)} 小时",
                    "raw_text": "存在小时累计热表与瞬时热量均无有效读数",
                    "clean_text": "L0 严查拦截（该站曾有小时双缺）",
                    "note": "严查模式下，全天只要有任意小时热表/瞬时均空，即归入 L0 拦截",
                })
            elif h_pure_int_hrs > 0 and not is_online_zero_day:
                heat_pure_int_sids.add(sid)
                missing_heat_samples.append({
                    "entity_id": sid,
                    "entity_name": sname,
                    "biz_hour": f"覆盖 {len(srows)} 小时（{h_pure_int_hrs}h 缺累计热表）",
                    "raw_text": "部分或全部小时源站无有效累计热表",
                    "clean_text": f"L0 严查先行拦截（缺累计时段由 G 层瞬时热积分补回 {h_pure_int_hrs} 小时）",
                    "note": "严查模式下先计入 L0 缺表拦截，若所有缺表小时均有瞬时积分则在 G 层加回",
                })
                if all(_f(r.get("hour_heat_gj")) is not None for r in srows) and not (sid in zero_heat_days or any("HEAT_METER_ZERO" in _split_tags(r.get("fault_tag")) for r in srows)):
                    heat_gain_samples.append({
                        "entity_id": sid,
                        "entity_name": sname,
                        "biz_hour": f"补全 {h_pure_int_hrs} 小时",
                        "raw_text": "曾有小时缺累计热表（L0 已拦截）",
                        "clean_text": f"用瞬时热量积分救回（累计 {_fmt_val(h_sum_all, ' GJ')}）",
                        "note": "所缺小时均已由瞬时热量积分补齐，G 层重新加回 (+1)",
                    })
        else:
            if all(_f(r.get("hour_heat_gj")) is None and _f(r.get("tot_j")) is None for r in srows):
                missing_heat_sids.add(sid)
                missing_heat_samples.append({
                    "entity_id": sid,
                    "entity_name": sname,
                    "biz_hour": f"覆盖 {len(srows)} 小时",
                    "raw_text": "累计热表与瞬时热量全程无有效读数",
                    "clean_text": "L0 拦截未放行（彻底双缺）",
                    "note": "源站未上传热表表底且无法积分补齐，不计入有效供热站数",
                })
            elif not is_online_zero_day and h_diff_hrs == 0 and h_int_hrs > 0:
                # 本质上源站缺有效累计热表（表底不走或缺失），L0 先拦截，再在 G 增益层用瞬时热量积分加回
                heat_pure_int_sids.add(sid)
                missing_heat_samples.append({
                    "entity_id": sid,
                    "entity_name": sname,
                    "biz_hour": f"覆盖 {len(srows)} 小时",
                    "raw_text": "源站无有效累计热表（表底缺失或停走）",
                    "clean_text": f"L0 先拦掉无表底站（将由 G 层瞬时热积分补回 {h_int_hrs} 小时）",
                    "note": "缺累计热表但具备瞬时热量，后续由 G 层算法增益恢复",
                })
                heat_gain_samples.append({
                    "entity_id": sid,
                    "entity_name": sname,
                    "biz_hour": f"全时段 {h_int_hrs} 小时",
                    "raw_text": "缺累计热表（L0 曾拦截）",
                    "clean_text": f"用瞬时热量 15 分钟积分救回（累计 {_fmt_val(h_sum_all, ' GJ')}）",
                    "note": "无累计表底差可用时，按瞬时热量积分作为增益补全（整天净增 +1 站）",
                })

        # 电表源头缺失（排除 L2 跳表站）
        if sid not in seen_elec_sids:
            f253_vals = [_f(r.get("tot_elec_f253")) for r in srows if _f(r.get("tot_elec_f253")) is not None]
            e_val_hrs = sum(1 for r in srows if _f(r.get("hour_elec_kwh")) is not None)
            e_sum = sum((_f(r.get("hour_elec_kwh")) or 0.0) for r in srows if _f(r.get("hour_elec_kwh")) is not None)
            any_elec_missing_hr = is_strict and any(_f(r.get("hour_elec_kwh")) is None for r in srows)
            if not (e_val_hrs > 0 and e_sum > 0.0) or any_elec_missing_hr:
                missing_elec_sids.add(sid)
                if any_elec_missing_hr and (e_val_hrs > 0 and e_sum > 0.0):
                    raw_e_txt = f"全天仅 {e_val_hrs}/{len(srows)} 小时有有效电耗"
                    note_e = "严查模式下，全天存在未出电耗的小时，计入 L0 缺表拦截"
                elif not f253_vals:
                    raw_e_txt = "源站未上传电表（f253 全程为空）"
                    note_e = "现场未接入电表或未上传字段，且无瞬时电功率可补算"
                elif max(f253_vals) == 0.0 and min(f253_vals) == 0.0:
                    raw_e_txt = "电表读数始终为 0.0"
                    note_e = "源站电表恒零不走字，未计入有效电耗"
                elif f253_vals[0] >= 9.9e8:
                    raw_e_txt = "电表读数 10 亿占位哨兵值"
                    note_e = "源站电表数值溢出占位，无法算出电耗"
                else:
                    raw_e_txt = f"电表表底冻结不走字（{_fmt_num_simple(f253_vals[0])}）"
                    note_e = "电表读数一动不动，差值恒为 0"
                missing_elec_samples.append({
                    "entity_id": sid,
                    "entity_name": sname,
                    "biz_hour": f"覆盖 {len(srows)} 小时",
                    "raw_text": raw_e_txt,
                    "clean_text": "无有效电耗（L0 拦截留空）",
                    "note": note_e,
                })

        # 补水表源头缺失（所有无有效累计水表 f254 都在 L0 全部拦截，具备瞬时 f209 者在 G 层增益救回）
        if sid not in seen_water_sids:
            w_diff_hrs = sum(1 for r in srows if r.get("hour_water_source") == "METER_DIFF" and _f(r.get("hour_water_t")) is not None)
            w_int_hrs = sum(1 for r in srows if r.get("hour_water_source") in ("INTEGRAL_15M", "INTEGRAL_5M", "FALLBACK_INTEGRAL_15M") and _f(r.get("hour_water_t")) is not None)
            w_sum_all = sum((_f(r.get("hour_water_t")) or 0.0) for r in srows if _f(r.get("hour_water_t")) is not None)
            if is_strict:
                any_w_none = any(_f(r.get("hour_water_t")) is None for r in srows)
                any_w_int = any(str(r.get("hour_water_source") or "") in ("INTEGRAL_15M", "INTEGRAL_5M") for r in srows)
                if any_w_none:
                    missing_water_all_sids.add(sid)
                    missing_water_drop_sids.add(sid)
                    missing_water_samples.append({
                        "entity_id": sid,
                        "entity_name": sname,
                        "biz_hour": f"覆盖 {len(srows)} 小时",
                        "raw_text": "存在小时累计水表与瞬时补水均无有效值",
                        "clean_text": "L0 严查拦截（存在小时双缺）",
                        "note": "严查模式下，全天只要有任意小时补水缺失且无瞬时流量，G 层亦无法补全",
                    })
                elif any_w_int:
                    missing_water_all_sids.add(sid)
                    water_rescued_sids.add(sid)
                    water_gain_samples.append({
                        "entity_id": sid,
                        "entity_name": sname,
                        "biz_hour": f"补全 {w_int_hrs} 小时",
                        "raw_text": "部分小时缺累计水表 f254（L0 已拦截）",
                        "clean_text": f"用瞬时补水 f209 积分救回（累计 {_fmt_val(w_sum_all, ' t')}）",
                        "note": "缺累计水表时段均已由瞬时补水流量补齐，G 层重新加回 (+1)",
                    })
                    missing_water_samples.append({
                        "entity_id": sid,
                        "entity_name": sname,
                        "biz_hour": f"覆盖 {len(srows)} 小时",
                        "raw_text": "部分或全部小时无有效累计水表 f254",
                        "clean_text": f"L0 严查先拦截（将由 G 层瞬时补水补回 {w_int_hrs} 小时）",
                        "note": "严查模式下缺表底小时先在 L0 拦截，具备瞬时补水者由 G 层加回",
                    })
            elif w_diff_hrs == 0:
                missing_water_all_sids.add(sid)
                if w_int_hrs > 0:
                    water_rescued_sids.add(sid)
                    raw_w_txt = "源站无有效累计水表 f254"
                    clean_w_txt = f"L0 先拦掉无表底站（将由 G 层瞬时补水补回 {w_int_hrs} 小时）"
                    note_w = "累计水表缺失或停走，具备瞬时补水流量可供 G 层补全"
                    water_gain_samples.append({
                        "entity_id": sid,
                        "entity_name": sname,
                        "biz_hour": f"补全 {w_int_hrs} 小时",
                        "raw_text": "无有效累计水表 f254（L0 已拦截）",
                        "clean_text": f"用瞬时补水 f209 积分救回（累计 {_fmt_val(w_sum_all, ' t')}）",
                        "note": "源站缺累计水表，通过瞬时补水流量积分补齐使该站恢复可用",
                    })
                else:
                    missing_water_drop_sids.add(sid)
                    raw_w_txt = "累计水表与瞬时补水均无有效值"
                    clean_w_txt = "彻底双缺，留空未放行"
                    note_w = "源站既无累计表底也无瞬时补水，G 层也无法补救"
                missing_water_samples.append({
                    "entity_id": sid,
                    "entity_name": sname,
                    "biz_hour": f"覆盖 {len(srows)} 小时",
                    "raw_text": raw_w_txt,
                    "clean_text": clean_w_txt,
                    "note": note_w,
                })

        # 温压工况源头无原始读数（严查模式下任意小时双空即拦）
        tp_missing_cond = (
            any(
                _f(r.get("e3_raw")) is None and _f(r.get("e4_raw")) is None
                and _f(r.get("e3_clean")) is None and _f(r.get("e4_clean")) is None
                for r in srows
            )
            if is_strict
            else all(
                _f(r.get("e3_raw")) is None and _f(r.get("e4_raw")) is None
                and _f(r.get("e3_clean")) is None and _f(r.get("e4_clean")) is None
                for r in srows
            )
        )
        if tp_missing_cond:
            missing_tp_sids.add(sid)
            missing_tp_samples.append({
                "entity_id": sid,
                "entity_name": sname,
                "biz_hour": f"覆盖 {len(srows)} 小时",
                "raw_text": "存在小时供/回温原始读数全空" if is_strict else "源站未上传一网供/回温原始读数",
                "clean_text": "无有效温压工况（L0 拦截留空）",
                "note": "严查模式下曾出现温度传感器全程未传回的时段" if is_strict else "源站全程缺少温度传感器读数，无法参与工况分析",
            })

    # L0 在严查模式下要把任意小时曾空传的站也纳入入口统一基座（不重不漏）
    l0_drop_sids = (no_record_sids | empty_or_offline_sids) if is_strict else no_record_sids

    # L2 在线挂零站样本（排除 L0 已拦站）
    l2_zero_heat_sids: set[str] = set()
    l2_zero_heat_samples: List[Dict[str, Any]] = []
    if hour is None and not is_strict:
        for sid, msg in zero_heat_days.items():
            if sid in l0_drop_sids or sid in missing_heat_sids or sid in heat_pure_int_sids:
                continue
            srows = rows_by_sid.get(sid, [])
            total_h = sum((_f(r.get("hour_heat_gj")) or 0.0) for r in srows)
            if total_h <= 0.01:
                l2_zero_heat_sids.add(sid)
        existing_zh = [x for x in zero_heat_samples if x["entity_id"] in l2_zero_heat_sids]
        seen_zh = {x["entity_id"] for x in existing_zh}
        l2_zero_heat_samples.extend(existing_zh)
        for sid in sorted(l2_zero_heat_sids - seen_zh):
            sname = (meta_by_sid.get(sid) or {}).get("name") or sid
            l2_zero_heat_samples.append({
                "entity_id": sid,
                "entity_name": sname,
                "biz_hour": "全天综合判定",
                "raw_text": "全天在线有流量/温差，但累计耗热量 <= 0.01 GJ",
                "clean_text": "判定热表挂零，L2 剔除并不再由 G 层补全",
                "note": zero_heat_days.get(sid) or "热表全天未走字",
            })
    elif is_strict:
        for item in zero_heat_samples:
            sid = item["entity_id"]
            if sid not in l0_drop_sids and sid not in missing_heat_sids and sid not in heat_pure_int_sids:
                l2_zero_heat_sids.add(sid)
                l2_zero_heat_samples.append(item)
        for sid, msg in zero_heat_days.items():
            if sid not in l0_drop_sids and sid not in missing_heat_sids and sid not in heat_pure_int_sids and sid not in l2_zero_heat_sids:
                l2_zero_heat_sids.add(sid)
                sname = (meta_by_sid.get(sid) or {}).get("name") or sid
                l2_zero_heat_samples.append({
                    "entity_id": sid,
                    "entity_name": sname,
                    "biz_hour": "全天综合判定",
                    "raw_text": "全天在线有流量/温差，但累计耗热量 <= 0.01 GJ",
                    "clean_text": "判定热表挂零，L2 剔除并不再由 G 层补全",
                    "note": msg or "热表全天未走字",
                })
    else:
        for item in zero_heat_samples:
            sid = item["entity_id"]
            if sid not in no_record_sids and sid not in missing_heat_sids and sid not in heat_pure_int_sids:
                l2_zero_heat_sids.add(sid)
                l2_zero_heat_samples.append(item)

    if not fallback_heat_samples and heat_jump_ticket_map:
        fallback_heat_samples = [
            _ticket_sample(t, "表底异常，自动降级为瞬时热量积分或留空")
            for t in heat_jump_ticket_map.values()
        ]

    # 把局部跳变降级补齐的站也加入 G 层热量积分清单
    seen_heat_gain_sids = {x["entity_id"] for x in heat_gain_samples}
    heat_partial_fb_sids: set[str] = set()
    for item in fallback_heat_samples:
        sid = item["entity_id"]
        if sid not in l0_drop_sids and sid not in missing_heat_sids and sid not in l2_zero_heat_sids:
            if sid not in heat_pure_int_sids:
                heat_partial_fb_sids.add(sid)
            if sid not in seen_heat_gain_sids:
                seen_heat_gain_sids.add(sid)
                heat_gain_samples.append({
                    **item,
                    "note": "局部小时热表跳变被 L2 隔离后，在 G 层用瞬时热量积分填补该小时缺口",
                })
    if is_strict:
        for sid, srows in rows_by_sid.items():
            if sid in l0_drop_sids or sid in missing_heat_sids or sid in heat_pure_int_sids or sid in l2_zero_heat_sids:
                continue
            if any(str(r.get("hour_heat_source") or "") == "FALLBACK_INTEGRAL_15M" or _f(r.get("hour_heat_gj")) is None for r in srows):
                heat_partial_fb_sids.add(sid)

    scaled_sids = {x["entity_id"] for x in scale_samples}
    l2_elec_drop_sids = {sid for sid in seen_elec_sids if sid not in l0_drop_sids and sid not in missing_elec_sids}
    l2_water_broken_sids = {sid for sid in seen_water_sids if sid not in l0_drop_sids and sid not in missing_water_all_sids}
    if is_strict:
        for sid, srows in rows_by_sid.items():
            if sid in l0_drop_sids or sid in missing_water_all_sids:
                continue
            if any(str(r.get("hour_water_source") or "") == "FALLBACK_INTEGRAL_15M" for r in srows):
                l2_water_broken_sids.add(sid)
    l2_water_rescue_sids = {
        sid for sid in l2_water_broken_sids
        if (
            all(_f(r.get("hour_water_t")) is not None for r in rows_by_sid.get(sid, []))
            if is_strict
            else any(_f(r.get("hour_water_t")) is not None for r in rows_by_sid.get(sid, []))
        )
    }
    for sid in l2_water_rescue_sids:
        if sid not in {x["entity_id"] for x in water_gain_samples}:
            sname = (meta_by_sid.get(sid) or {}).get("name") or sid
            w_sum = sum((_f(r.get("hour_water_t")) or 0.0) for r in rows_by_sid.get(sid, []))
            water_gain_samples.append({
                "entity_id": sid,
                "entity_name": sname,
                "biz_hour": "全天降级救回",
                "raw_text": "水表锯齿跳变（L2 已屏蔽）",
                "clean_text": f"改用瞬时补水流量积分补全（累计 {_fmt_val(w_sum, ' t')}）",
                "note": "累计水表异常后通过瞬时流量补全恢复可用",
            })

    # 温压被 6h 顶替救回集合
    if is_strict:
        l2_tp_all_fail_sids = {
            sid for sid, srows in rows_by_sid.items()
            if sid not in l0_drop_sids and sid not in missing_tp_sids
            and any(_f(r.get("e3_clean")) is None and _f(r.get("e4_clean")) is None for r in srows)
        }
        l2_tp_only_hold_sids = (
            ({x["entity_id"] for x in sensor_hold_samples} & set(meta_by_sid))
            - l0_drop_sids - missing_tp_sids - l2_tp_all_fail_sids
        )
        l2_tp_partial_hold_sids: set[str] = set()
    else:
        l2_tp_all_fail_sids = {
            sid for sid, srows in rows_by_sid.items()
            if sid not in no_record_sids and sid not in missing_tp_sids
            and all(_f(r.get("e3_clean")) is None and _f(r.get("e4_clean")) is None for r in srows)
        }
        l2_tp_only_hold_sids = {
            sid for sid, srows in rows_by_sid.items()
            if sid not in no_record_sids and sid not in missing_tp_sids and sid not in l2_tp_all_fail_sids
            and all(
                (str(r.get("value_source") or "") in ("MASKED_PREV_HOLD", "INTERP_TEMP_OFFLINE") or "SENSOR_OUT_OF_RANGE" in _split_tags(r.get("fault_tag")) or "TEMP_INVERSION" in _split_tags(r.get("fault_tag")))
                for r in srows
            )
            and any(_f(r.get("e3_clean")) is not None or _f(r.get("e4_clean")) is not None for r in srows)
        }
        l2_tp_partial_hold_sids = (
            {x["entity_id"] for x in sensor_hold_samples} - no_record_sids - missing_tp_sids - l2_tp_all_fail_sids - l2_tp_only_hold_sids
        )

    heat_pure_int_rescued = (
        {
            sid for sid in heat_pure_int_sids
            if rows_by_sid.get(sid) and all(_f(r.get("hour_heat_gj")) is not None for r in rows_by_sid[sid])
        }
        if is_strict
        else heat_pure_int_sids
    )
    heat_partial_fb_rescued = (
        {
            sid for sid in heat_partial_fb_sids
            if rows_by_sid.get(sid) and all(_f(r.get("hour_heat_gj")) is not None for r in rows_by_sid[sid])
        }
        if is_strict
        else set()
    )

    total_stations = len(stations_meta)
    metric_specs = [
        {"key": "heat", "label": "热量", "unit": "站", "total": total_stations},
        {"key": "elec", "label": "耗电量", "unit": "站", "total": total_stations},
        {"key": "water", "label": "补水量", "unit": "站", "total": total_stations},
        {"key": "tp", "label": "温压工况", "unit": "站", "total": total_stations},
    ]

    l0_deduct = {
        "heat": len(l0_drop_sids | missing_heat_sids | heat_pure_int_sids),
        "elec": len(l0_drop_sids | missing_elec_sids),
        "water": len(l0_drop_sids | missing_water_all_sids),
        "tp": len(l0_drop_sids | missing_tp_sids),
    }
    l2_deduct = {
        "heat": len(l2_zero_heat_sids | heat_partial_fb_sids) if is_strict else len(l2_zero_heat_sids),
        "elec": len(l2_elec_drop_sids),
        "water": len(l2_water_broken_sids),
        "tp": len(l2_tp_all_fail_sids | l2_tp_only_hold_sids),
    }
    g_gain = {
        "heat": len(heat_pure_int_rescued | heat_partial_fb_rescued) if is_strict else len(heat_pure_int_sids),
        "elec": 0,
        "water": len(water_rescued_sids | l2_water_rescue_sids),
        "tp": len(l2_tp_only_hold_sids),
    }

    r_heat_final = max(0, total_stations - l0_deduct["heat"] - l2_deduct["heat"] + g_gain["heat"])
    r_elec_final = max(0, total_stations - l0_deduct["elec"] - l2_deduct["elec"] + g_gain["elec"])
    r_water_final = max(0, total_stations - l0_deduct["water"] - l2_deduct["water"] + g_gain["water"])
    r_tp_final = max(0, total_stations - l0_deduct["tp"] - l2_deduct["tp"] + g_gain["tp"])
    heat_rescued_only_sids = heat_pure_int_sids | heat_partial_fb_sids

    st_source_records: List[Dict[str, Any]] = []
    st_result_records: List[Dict[str, Any]] = []
    st_traces: Dict[str, List[Dict[str, Any]]] = {"heat": [], "elec": [], "water": [], "tp": []}
    for st in stations_meta:
        sid = st["station_id"]
        sname = st["name"]
        srows = rows_by_sid.get(sid, [])
        area_val = _f(st.get("covered_area"))
        area_note = f"供热面积 {_fmt_num_simple(area_val)} ㎡" if area_val is not None else "供热面积待补（暂按 10 万㎡ 估算跳变上限）"
        if not srows or sid in l0_drop_sids:
            is_partial_empty = bool(srows) and sid in empty_or_offline_sids and sid not in no_record_sids
            st_source_records.append({
                "entity_id": sid,
                "entity_name": sname,
                "biz_hour": f"接入 {len(srows)} 小时" if is_partial_empty else "0 小时",
                "raw_text": "存在小时源站未返回历史记录" if is_partial_empty else "源站未返回历史记录",
                "clean_text": "进入 L0 源头拦截",
                "note": area_note,
            })
            st_result_records.append({
                "entity_id": sid,
                "entity_name": sname,
                "biz_hour": f"覆盖 {len(srows)} 小时" if is_partial_empty else "0 小时",
                "raw_text": "部分小时源站空传" if is_partial_empty else "无原始传回",
                "clean_text": "严查模式下未出数（L0 已拦截）" if is_partial_empty else "四项指标均未出数（L0 已拦截）",
                "note": "严查模式下存在源站空传小时即拦截" if is_partial_empty else "源站无记录，绝不造数",
            })
            for k_m in ("heat", "elec", "water", "tp"):
                has_any = bool(st_rows)
                st_traces[k_m].append({
                    "entity_id": sid,
                    "entity_name": sname,
                    "biz_hour": f"覆盖 {len(srows)} 小时" if is_partial_empty else "0 小时",
                    "layers": {
                        "source": (1, True, "部分小时空传" if is_partial_empty else ("源站未传回" if has_any else "时段内尚未采集"), "存在空传" if is_partial_empty else "无原始数据", "源站有空传小时" if is_partial_empty else "全时段无记录"),
                        "intercept": (0 if has_any else 1, not has_any, "存在小时未传回" if is_partial_empty else ("未传回历史记录" if has_any else "无历史记录"), "L0 拦截留空" if has_any else "待采集", "严查模式：任一小时空传即拦截" if is_partial_empty else ("整站无上报，不予放行" if has_any else "时段未采集")),
                        "filter1": (2 if has_any else 1, not has_any, "L0 已拦截" if has_any else "-", "维持留空" if has_any else "-", "-"),
                        "filter2": (2 if has_any else 1, not has_any, "L0 已拦截" if has_any else "-", "维持留空" if has_any else "-", "-"),
                        "gain": (2 if has_any else 1, not has_any, "L0 已拦截" if has_any else "-", "无法补全(+0)" if has_any else "-", "源站存在空传小时，无法整天增益"),
                        "result": (2 if has_any else 1, not has_any, "未出数", "留空（L0 已拦截）" if has_any else "待采集", "曾空传拦截" if is_partial_empty else ("整站缺数" if has_any else "-")),
                    },
                })
            continue

        raw_h_vals = [_f(r.get("hour_heat_raw_gj")) for r in srows if _f(r.get("hour_heat_raw_gj")) is not None]
        clean_h_vals = [_f(r.get("hour_heat_gj")) for r in srows if _f(r.get("hour_heat_gj")) is not None]
        clean_e_vals = [_f(r.get("hour_elec_kwh")) for r in srows if _f(r.get("hour_elec_kwh")) is not None]
        clean_w_vals = [_f(r.get("hour_water_t")) for r in srows if _f(r.get("hour_water_t")) is not None]
        raw_h_sum = sum(raw_h_vals) if raw_h_vals else None
        clean_h_sum = sum(clean_h_vals) if clean_h_vals else None
        clean_e_sum = sum(clean_e_vals) if clean_e_vals else None
        clean_w_sum = sum(clean_w_vals) if clean_w_vals else None
        latest_r = srows[-1]
        raw_tp_txt = f"{_fmt_val(latest_r.get('e3_raw'), '℃')}/{_fmt_val(latest_r.get('e4_raw'), '℃')}"
        clean_tp_txt = f"{_fmt_val(latest_r.get('e3_clean'), '℃')}/{_fmt_val(latest_r.get('e4_clean'), '℃')}"

        f253_cnt = sum(1 for r in srows if _f(r.get("tot_elec_f253")) is not None)
        f254_cnt = sum(1 for r in srows if _f(r.get("tot_water_f254")) is not None)
        st_source_records.append({
            "entity_id": sid,
            "entity_name": sname,
            "biz_hour": f"接入 {len(srows)} 小时",
            "raw_text": (
                f"原表底差 {_fmt_val(raw_h_sum, ' GJ')} · "
                f"电表 {f253_cnt}h · 水表 {f254_cnt}h · 供/回 {raw_tp_txt}"
            ),
            "clean_text": "已接入待检测",
            "note": area_note,
        })

        # 热量逐层轨迹
        bh_cov = f"覆盖 {len(srows)} 小时"
        h_raw_str = _fmt_val(raw_h_sum, " GJ")
        h_clean_str = _fmt_val(clean_h_sum, " GJ")
        if sid in missing_heat_sids:
            h_layers = {
                "source": (1, True, f"接入 {len(srows)}h（热表为空）", f"累计原值 {h_raw_str}", area_note),
                "intercept": (0, False, "累计与瞬时热表全空", "L0 拦截留空", "双缺无热表读数"),
                "filter1": (2, False, "L0 已拦截", "维持留空", "-"),
                "filter2": (2, False, "L0 已拦截", "维持留空", "-"),
                "gain": (2, False, "L0 已拦截（无瞬时热）", "无法补全(+0)", "缺累计且缺瞬时热量"),
                "result": (2, False, h_raw_str, "未出数（L0 拦截）", "双缺未出数"),
            }
        elif sid in heat_pure_int_sids:
            is_h_int_ok = sid in heat_pure_int_rescued
            h_layers = {
                "source": (1, True, f"接入 {len(srows)}h（缺累计热表）", "原始累计表底空", area_note),
                "intercept": (0, False, "无有效累计热表", "L0 先行拦截", "缺乏累计表底，暂不放行"),
                "filter1": (2, False, "L0 已拦截", "暂未放行", "交 G 层瞬时积分补全"),
                "filter2": (2, False, "L0 已拦截", "暂未放行", "交 G 层瞬时积分补全"),
                "gain": (
                    (0, True, "L0 已拦截（无累计表）", f"G 层补全：{h_clean_str}", "改用瞬时热量积分救回 (+1)")
                    if is_h_int_ok
                    else (2, False, "L0 已拦截（缺表底且部分小时无瞬时热）", "无法全部救回(+0)", "存在未补齐小时")
                ),
                "result": (
                    (0, True, h_raw_str, f"瞬时积分补全 {h_clean_str}", "由 G 层瞬时热量积分出数")
                    if is_h_int_ok
                    else (2, False, h_raw_str, "未完整出数（L0 拦截）", "部分缺表小时无瞬时热量")
                ),
            }
        elif sid in l2_zero_heat_sids:
            h_layers = {
                "source": (1, True, f"接入 {len(srows)}h", f"原始热 {h_raw_str}", area_note),
                "intercept": (1, True, f"原始热 {h_raw_str}", "通过 L0（有热表记录）", "站点在线有传回"),
                "filter1": (1, True, h_raw_str, "通过 L1（无需换算）", "单位为标准 GJ"),
                "filter2": (0, False, "在线有流量/温差，热量<=0.01", "L2 剔除：热表挂零不计入", "运行站热表挂零"),
                "gain": (2, False, "L2 已剔除（挂零坏表）", "维持不计入(+0)", "挂零坏表严禁造数"),
                "result": (2, False, h_raw_str, "挂零不计入(L2剔)", "热表挂零告警"),
            }
        else:
            is_sc = sid in scaled_sids
            is_fb = sid in heat_partial_fb_sids
            is_fb_ok = (not is_strict) or (sid in heat_partial_fb_rescued)
            h_l1 = (
                (0, True, f"原表底 {h_raw_str}", f"倍率折算为 {h_clean_str}", f"系数 ×{STATION_METER_SCALE_FACTORS.get(sname, ('?',))[0]}")
                if is_sc
                else (1, True, h_raw_str, "通过 L1（标准 GJ）", "单位无误")
            )
            h_l2 = (
                (0, False if is_strict else True, "局部小时累计表底跳变", "L2 隔离跳变（交 G 层补全）" if is_strict else "已隔离跳变小时，正常段暂计", "跳变小时交 G 层补齐")
                if is_fb
                else (1, True, h_clean_str if is_sc else h_raw_str, f"通过 L2：{h_clean_str}", "表底差正常")
            )
            h_g = (
                (
                    (0, True, "L2 已屏蔽跳变小时", f"G 层补齐跳变段 → {h_clean_str}", "所有跳变小时均用瞬时热积分救回 (+1)" if is_strict else "局部小时用瞬时热积分填补")
                    if is_fb_ok
                    else (2, False, "L2 已屏蔽跳变小时", "无法全部补齐(+0)", "存在未恢复小时")
                )
                if is_fb
                else (1, True, h_clean_str, f"保持放行 {h_clean_str}", "无需瞬时补全")
            )
            h_layers = {
                "source": (1, True, f"接入 {len(srows)}h", f"原表底差 {h_raw_str}", area_note),
                "intercept": (1, True, h_raw_str, "通过 L0", "累计热表正常接入"),
                "filter1": h_l1,
                "filter2": h_l2,
                "gain": h_g,
                "result": (
                    (0 if (is_strict and is_fb) else 1, is_fb_ok, h_raw_str, h_clean_str if is_fb_ok else "未完整出数(L2剔)", "；".join(x for x in ["倍率折算" if is_sc else "", "局部瞬时补全" if is_fb else ""] if x) or "累计热表直出")
                ),
            }
        st_traces["heat"].append({"entity_id": sid, "entity_name": sname, "biz_hour": bh_cov, "layers": h_layers})

        # 耗电量逐层轨迹
        e_clean_str = _fmt_val(clean_e_sum, " kWh")
        if sid in missing_elec_sids:
            e_layers = {
                "source": (1, True, f"电表 {f253_cnt}h", "无有效增字（缺/0/冻结/哨兵）", area_note),
                "intercept": (0, False, "电表未上传或表底死数", "L0 拦截留空", "入口拦截无电耗"),
                "filter1": (2, False, "L0 已拦截", "维持留空", "-"),
                "filter2": (2, False, "L0 已拦截", "维持留空", "-"),
                "gain": (2, False, "L0 已拦截", "无法补全(+0)", "源站无瞬时电功率字段"),
                "result": (2, False, "-", "未出数（L0 拦截）", "缺电表/死表"),
            }
        elif sid in l2_elec_drop_sids:
            e_layers = {
                "source": (1, True, f"电表 {f253_cnt}h", "累计电表底有传回", area_note),
                "intercept": (1, True, f"电表 {f253_cnt}h", "通过 L0", "存在 f253 传回"),
                "filter1": (1, True, f"电表 {f253_cnt}h", "通过 L1", "无口径换算"),
                "filter2": (0, False, "电表底锯齿倒走/超限跳表", "L2 屏蔽留空", "剔除异常电耗防止假数"),
                "gain": (2, False, "L2 已屏蔽跳表", "无法补全(+0)", "源站无瞬时电功率字段"),
                "result": (2, False, "-", "跳表屏蔽(L2剔)", "电表跳变已隔离"),
            }
        else:
            e_layers = {
                "source": (1, True, f"电表 {f253_cnt}h", f"累计电耗正常", area_note),
                "intercept": (1, True, f"电表 {f253_cnt}h", "通过 L0", "有效表底正常"),
                "filter1": (1, True, e_clean_str, "通过 L1", "标准 kWh"),
                "filter2": (1, True, e_clean_str, f"通过 L2：{e_clean_str}", "无锯齿跳变"),
                "gain": (1, True, e_clean_str, f"保持出数 {e_clean_str}", "正常走字直出"),
                "result": (1, True, f"电表 {f253_cnt}h", e_clean_str, "累计电表直出"),
            }
        st_traces["elec"].append({"entity_id": sid, "entity_name": sname, "biz_hour": bh_cov, "layers": e_layers})

        # 补水量逐层轨迹
        w_clean_str = _fmt_val(clean_w_sum, " t")
        if sid in missing_water_drop_sids:
            w_layers = {
                "source": (1, True, f"水表 {f254_cnt}h", "无累计 f254 且无瞬时 f209", area_note),
                "intercept": (0, False, "无有效累计水表 f254", "L0 拦截留空", "累计数缺失"),
                "filter1": (2, False, "L0 已拦截", "维持留空", "-"),
                "filter2": (2, False, "L0 已拦截", "维持留空", "-"),
                "gain": (2, False, "L0 已拦截且无瞬时补水", "无法补全(+0)", "彻底双缺维持留空"),
                "result": (2, False, "-", "双缺未放行(L0拦)", "双缺未出数"),
            }
        elif sid in water_rescued_sids:
            w_layers = {
                "source": (1, True, f"水表 {f254_cnt}h（无累计差）", "无累计水表，有瞬时流量", area_note),
                "intercept": (0, False, "无有效累计水表 f254", "L0 先行拦截", "交 G 层瞬时流量积分补全"),
                "filter1": (2, False, "L0 已拦截", "暂未放行", "等待 G 层增益"),
                "filter2": (2, False, "L0 已拦截", "暂未放行", "等待 G 层增益"),
                "gain": (0, True, "L0 已拦（缺 f254）", f"G 层补全：{w_clean_str}", "用瞬时补水 f209 积分救回 (+1)"),
                "result": (0, True, "无 f254", f"瞬时积分补全 {w_clean_str}", "瞬时补水流量补全"),
            }
        elif sid in l2_water_broken_sids:
            if sid in l2_water_rescue_sids:
                w_layers = {
                    "source": (1, True, f"水表 {f254_cnt}h", "累计水表底有传回", area_note),
                    "intercept": (1, True, f"水表 {f254_cnt}h", "通过 L0", "存在 f254"),
                    "filter1": (1, True, f"水表 {f254_cnt}h", "通过 L1", "-"),
                    "filter2": (0, False, "累计水表锯齿倒走/跳表", "L2 屏蔽坏表底", "交 G 层瞬时流量补算"),
                    "gain": (0, True, "L2 已屏蔽坏水表", f"G 层补全：{w_clean_str}", "改用瞬时补水流量救回 (+1)"),
                    "result": (0, True, "f254 跳表", f"降级积分 {w_clean_str}", "跳表后瞬时流量救回"),
                }
            else:
                w_layers = {
                    "source": (1, True, f"水表 {f254_cnt}h", "累计水表底有传回", area_note),
                    "intercept": (1, True, f"水表 {f254_cnt}h", "通过 L0", "-"),
                    "filter1": (1, True, f"水表 {f254_cnt}h", "通过 L1", "-"),
                    "filter2": (0, False, "累计水表跳变/倒走", "L2 屏蔽留空", "瞬时流量亦无效"),
                    "gain": (2, False, "L2 已屏蔽且无有效瞬时", "无法补全(+0)", "维持留空"),
                    "result": (2, False, "-", "跳表留空(L2剔)", "水表跳变未出数"),
                }
        else:
            w_layers = {
                "source": (1, True, f"水表 {f254_cnt}h", "累计水表正常", area_note),
                "intercept": (1, True, f"水表 {f254_cnt}h", "通过 L0", "f254 表底差有效"),
                "filter1": (1, True, w_clean_str, "通过 L1", "标准吨(t)"),
                "filter2": (1, True, w_clean_str, f"通过 L2：{w_clean_str}", "无跳变异常"),
                "gain": (1, True, w_clean_str, f"保持出数 {w_clean_str}", "累计水表直出"),
                "result": (1, True, f"水表 {f254_cnt}h", w_clean_str, "累计水表直出"),
            }
        st_traces["water"].append({"entity_id": sid, "entity_name": sname, "biz_hour": bh_cov, "layers": w_layers})

        # 温压工况逐层轨迹
        if sid in missing_tp_sids:
            tp_layers = {
                "source": (1, True, f"接入 {len(srows)}h", "源站供/回温全空", area_note),
                "intercept": (0, False, "供/回温原始读数全空", "L0 拦截留空", "入口无传感信号"),
                "filter1": (2, False, "L0 已拦截", "维持留空", "-"),
                "filter2": (2, False, "L0 已拦截", "维持留空", "-"),
                "gain": (2, False, "L0 已拦截", "无法补全(+0)", "全程无初始正常基准"),
                "result": (2, False, "空", "未出数（L0 拦截）", "温压源头缺失"),
            }
        elif sid in l2_tp_all_fail_sids:
            tp_layers = {
                "source": (1, True, f"接入 {len(srows)}h", f"原温 {raw_tp_txt}", area_note),
                "intercept": (1, True, raw_tp_txt, "通过 L0", "有原始传感器上传"),
                "filter1": (1, True, raw_tp_txt, "通过 L1", "-"),
                "filter2": (0, False, f"全时段超限/倒挂/断线", "L2 屏蔽留空", "连续坏超 6h 留空"),
                "gain": (2, False, "L2 屏蔽且前6h无正常值", "无法补全(+0)", "超限留空不造数"),
                "result": (2, False, raw_tp_txt, "未出数（L2 剔除）", "持续越限无法顶替"),
            }
        elif sid in l2_tp_only_hold_sids:
            tp_layers = {
                "source": (1, True, f"接入 {len(srows)}h", f"原温 {raw_tp_txt}", area_note),
                "intercept": (1, True, raw_tp_txt, "通过 L0", "有原始读数"),
                "filter1": (1, True, raw_tp_txt, "通过 L1", "-"),
                "filter2": (0, False, f"原值超限/掉线({raw_tp_txt})", "L2 先屏蔽坏值", "交 G 层前6h顶替"),
                "gain": (0, True, "L2 已屏蔽全时段坏点", f"G 层前6h顶替 → {clean_tp_txt}", "全时段依靠 6h 前值顶替救回 (+1)"),
                "result": (0, True, raw_tp_txt, clean_tp_txt, "前 6 小时顶替出数"),
            }
        elif sid in l2_tp_partial_hold_sids:
            tp_layers = {
                "source": (1, True, f"接入 {len(srows)}h", f"原温 {raw_tp_txt}", area_note),
                "intercept": (1, True, raw_tp_txt, "通过 L0", "-"),
                "filter1": (1, True, raw_tp_txt, "通过 L1", "-"),
                "filter2": (0, True, "部分小时超限/倒挂/掉线", f"已屏蔽坏小时并保留正常段", "坏小时交 G 层顶替"),
                "gain": (0, True, "L2 已屏蔽局部坏点", f"G 层局部前6h顶替 → {clean_tp_txt}", "顶替保住曲线连续性"),
                "result": (1, True, raw_tp_txt, clean_tp_txt, "含局部小时 6h 顶替"),
            }
        else:
            tp_layers = {
                "source": (1, True, f"接入 {len(srows)}h", f"原温 {raw_tp_txt}", area_note),
                "intercept": (1, True, raw_tp_txt, "通过 L0", "有温度上传"),
                "filter1": (1, True, raw_tp_txt, "通过 L1", "-"),
                "filter2": (1, True, raw_tp_txt, f"通过 L2：{clean_tp_txt}", "量程与温差正常"),
                "gain": (1, True, clean_tp_txt, f"保持出数 {clean_tp_txt}", "实测直出"),
                "result": (1, True, raw_tp_txt, clean_tp_txt, "温压工况实测直出"),
            }
        st_traces["tp"].append({"entity_id": sid, "entity_name": sname, "biz_hour": bh_cov, "layers": tp_layers})

        # 结果层总表出数
        heat_out = (
            "未传热表(L0拦)"
            if sid in missing_heat_sids
            else (
                "挂零不计入(L2剔)"
                if sid in l2_zero_heat_sids
                else _fmt_val(clean_h_sum, " GJ")
            )
        )
        elec_out = (
            "未上传/死表(L0拦)"
            if sid in missing_elec_sids
            else ("跳表屏蔽(L2剔)" if sid in l2_elec_drop_sids else _fmt_val(clean_e_sum, " kWh"))
        )
        water_out = (
            "双缺未放行(L0拦)"
            if sid in missing_water_drop_sids
            else (
                "跳表留空(L2剔)"
                if (sid in l2_water_broken_sids and sid not in l2_water_rescue_sids)
                else _fmt_val(clean_w_sum, " t")
            )
        )
        tags_summary = []
        if sid in scaled_sids:
            tags_summary.append("热表倍率已折算")
        if sid in heat_rescued_only_sids:
            tags_summary.append("热量瞬时积分补全")
        if sid in water_rescued_sids or sid in l2_water_rescue_sids:
            tags_summary.append("补水瞬时流量补全")
        if sid in (l2_tp_only_hold_sids | l2_tp_partial_hold_sids):
            tags_summary.append("温压前6h顶替")
        if sid in missing_tp_sids or sid in l2_tp_all_fail_sids:
            tags_summary.append("温压缺数未出")
        st_result_records.append({
            "entity_id": sid,
            "entity_name": sname,
            "biz_hour": f"覆盖 {len(srows)} 小时",
            "raw_text": f"清洗前热 {_fmt_val(raw_h_sum, ' GJ')} · 原温 {raw_tp_txt}",
            "clean_text": f"热 {heat_out} · 电 {elec_out} · 水 {water_out} · 温 {clean_tp_txt}",
            "note": "；".join(tags_summary) if tags_summary else "全部指标按表底差与实测值直接出数",
        })

    st_metric_inspectors = _build_metric_stage_inspectors(
        "st",
        metric_specs,
        st_traces,
        [
            ("source", "S", "数据源层", "从源站拉回台账 242 座换热站各维度原始读数时的入口快照。"),
            ("intercept", "L0", "拦截层", "经过 L0 拦截掉所有无有效累计表底、死表与全程未传回站后的剩余状态。"),
            ("filter1", "L1", "过滤层", "经过 L1 对非标准 GJ 热表单位按倍率折算纠偏后的各站结果。"),
            ("filter2", "L2", "过滤层", "经过 L2 剔除在线挂零、屏蔽锯齿跳表和传感器超限坏点后的各站结果。"),
            ("gain", "G", "增益层", "经过 G 层用瞬时热量、瞬时补水流量与前 6 小时正常值顶替补全恢复后的各站结果。"),
            ("result", "R", "结果层", "六层流水线全流程处理结束后，正式进入报表与驾驶舱的最终可信出数状态。"),
        ],
    )

    stages = _build_funnel_stages(
        metric_specs,
        [
            {
                "stage_id": "source",
                "step_no": "S",
                "role": "source",
                "role_label": "数据源层",
                "title": "源站原始数据接入",
                "subtitle": f"台账应采 {total_stations} 座换热站",
                "accent": "slate",
                "entity_badge": f"共 {total_stations} 座（入库 {len(present_sids)} 座）",
                "metric_inspectors": st_metric_inspectors["source"],
                "stage_inspector": _make_stage_inspector(
                    "st_source_all",
                    "接入原始明细",
                    f"源站接入原始快照（{total_stations} 座）",
                    "数据源层 S",
                    "从源站每整点拉取台账内全部 242 座换热站的累计热表、电表、水表及一网温压，在此进入后续拦截与清洗链路。",
                    "所有接入记录与未传回记录全部留档可查。",
                    st_source_records,
                ),
                "rules": [],
            },
            {
                "stage_id": "intercept",
                "step_no": "L0",
                "role": "intercept",
                "role_label": "拦截层",
                "title": "源头缺失与无表底拦截",
                "subtitle": "缺累计表底 / 未传 / 死数全拦",
                "accent": "red",
                "entity_badge": "入口缺表与死数拦截",
                "deduct_map": l0_deduct,
                "metric_inspectors": st_metric_inspectors["intercept"],
                "rules": [
                    _make_rule(
                        "st_source_empty",
                        "源站整小时无任何传回",
                        "现场或源站通讯",
                        "按当前「路线 B」设定，系统每小时整点后向源站拉取一次换热站历史表底与一网运行数据。全时段无记录或空壳的站直接拦截。",
                        "全部指标留空拦截，绝不凭空估算造数。",
                        empty_samples,
                    ),
                    _make_rule(
                        "st_missing_heat_source",
                        "无有效累计热表或全空",
                        "源站缺热表或未传",
                        "源站未传有效累计热表（停走/缺失）或热/瞬时均空，在本层统一先行拦截；具备瞬时热量的站点交由后续 G 层增益救回。",
                        f"L0 拦截全部无累计热表站（{len(missing_heat_sids | heat_pure_int_sids)} 座），其中 {len(heat_pure_int_sids)} 座在 G 层补全、{len(missing_heat_sids)} 座双缺留空。",
                        missing_heat_samples,
                    ),
                    _make_rule(
                        "st_missing_elec_source",
                        "累计电表无有效读数(未接入/恒0/冻结)",
                        "源站未传或死数",
                        "源站接口没有瞬时电功率字段，若电表未接入、读数恒为 0.0、冻结不走字或报 10 亿占位值，无法算出电量（不含 L2 跳表屏蔽站）。",
                        "直接拦截不放行进入电耗统计与排行，以免拉低或污染电单耗。",
                        missing_elec_samples,
                    ),
                    _make_rule(
                        "st_missing_water_cum",
                        "累计补水表无有效读数(f254 缺/停走)",
                        "源站缺水表或死数",
                        "累计补水表 f254 缺失或不走字时，本层按无累计表底全数拦截（减去 147 站，仅放行表底差正常站）；具备瞬时补水流量者交由后续 G 层加回。",
                        f"全部无累计水表站（{len(missing_water_all_sids)} 座）在 L0 先行拦截，其中 {len(water_rescued_sids)} 座将由 G 层瞬时积分补全。",
                        missing_water_samples,
                    ),
                    _make_rule(
                        "st_missing_tp_source",
                        "温压传感器全程无原始读数",
                        "源站未传回",
                        "源站接口全程未上传一网供水温度和回水温度原始读数，属于源头缺失点位。",
                        "直接在入口拦截留空，不参与温压工况分析。",
                        missing_tp_samples,
                    ),
                ],
            },
            {
                "stage_id": "filter1",
                "step_no": "L1",
                "role": "filter",
                "role_label": "过滤层",
                "title": "口径纠偏与标准统一",
                "subtitle": f"倍率换算（{missing_area_count} 站面积待补）",
                "accent": "blue",
                "entity_badge": f"口径纠偏 {len(scaled_sids)} 座",
                "rescue_map": {"heat": (len(scaled_sids), "换算")} if scaled_sids else {},
                "metric_inspectors": st_metric_inspectors["filter1"],
                "rules": [
                    _make_rule(
                        "st_meter_scale",
                        "计量表计单位/倍率错误",
                        "原系统表底刻度不统一",
                        f"有 4 座站的表底读数单位不是标准 GJ（{', '.join(f'{k}(×{v[0]})' for k, v in STATION_METER_SCALE_FACTORS.items())}）。程序对比瞬时热量确认差一个数量级后乘对应折算系数。",
                        "原值留档可查，换算为标准 GJ 后全数放行至下一层。",
                        scale_samples,
                    ),
                ],
            },
            {
                "stage_id": "filter2",
                "step_no": "L2",
                "role": "filter",
                "role_label": "过滤层",
                "title": "坏表剔除与坏值屏蔽",
                "subtitle": "只做坏表隔离，不管补数",
                "accent": "blue",
                "entity_badge": "挂零/跳表/越限清洗",
                "deduct_map": l2_deduct,
                "metric_inspectors": st_metric_inspectors["filter2"],
                "rules": [
                    _make_rule(
                        "st_zero_heat",
                        "运行站热表挂零/冻结",
                        "现场热量表",
                        "站点在线且能看到流量（>0.5 t/h）、明显供回温差或瞬时热量，但算出的小时耗热量为 0 或累计表底全天不动，判定为「热表挂零」。",
                        "不造假数并标红告警，从有效供热站数中剔除，G 层也不得补数。",
                        l2_zero_heat_samples,
                    ),
                    _make_rule(
                        "st_meter_jump_fallback",
                        "累计热表跳变/倒走隔离",
                        "现场累计热表",
                        "如果整点表底差出现负数（清零/倒走）、超过面积物理极限（125 W/㎡，未录面积暂按 10 万㎡ 估算）的 1.5 倍、或比瞬时热量积分大 4 倍以上，丢弃坏表底。",
                        "本层先剥离跳变坏表底并留作证据，交由下一层 G 用瞬时热量积分填补。",
                        fallback_heat_samples,
                    ),
                    _make_rule(
                        "st_broken_water_elec",
                        "补水表/电表跳变或锯齿倒走",
                        "现场水表/电表",
                        "检查全天整点序列，若累计补水表或电表出现 2 次以上「先涨后跌」锯齿乱码或单小时超合理上限 1.5 倍，判定表计失真并隔离。",
                        "水/电跳变坏表一律在本层屏蔽剔除（水表若具备瞬时流量则在 G 层救回；电表无瞬时功率只能保持扣减）。",
                        broken_meter_samples,
                    ),
                    _make_rule(
                        "st_sensor_prev_hold",
                        "温压超限、供回倒挂或短时掉线屏蔽",
                        "现场传感器故障",
                        "识别一网水温 <=0℃（断路）或 >150℃、压力 <0 或 >2.5 MPa、带流量时供温 <= 回温倒挂及短时掉线，先把坏值屏蔽掉。",
                        "坏点原始快照单独留存，有条件者交由 G 层前 6 小时顶替（连续坏超 6h 留空）。",
                        sensor_hold_samples,
                    ),
                ],
            },
            {
                "stage_id": "gain",
                "step_no": "G",
                "role": "gain",
                "role_label": "增益层",
                "title": "瞬时积分与前值顶替增益",
                "subtitle": "对L0/L2已拦站点算法补全加回(+)",
                "accent": "teal",
                "entity_badge": f"热 +{g_gain['heat']} · 水 +{g_gain['water']} · 电 +0",
                "gain_map": g_gain,
                "metric_inspectors": st_metric_inspectors["gain"],
                "rescue_map": (
                    {}
                    if is_strict
                    else {
                        **({"heat": (len(heat_partial_fb_sids), "局部补")} if heat_partial_fb_sids else {}),
                        **({"tp": (len(l2_tp_partial_hold_sids), "局部顶替")} if l2_tp_partial_hold_sids else {}),
                    }
                ),
                "rules": [
                    _make_rule(
                        "st_gain_heat_integral",
                        "缺/坏热表改用瞬时热量积分补全",
                        "15分钟梯形面积积分 (+)",
                        f"对 L0 因缺累计热表被拦的站（{len(heat_pure_int_sids)} 座）以及 L2 因跳表隔离局部小时的站（{len(heat_partial_fb_sids)} 座），采用瞬时热量 f222 积分自动补全出数。",
                        f"热量可用站净增加 +{len(heat_pure_int_sids)} 座（另保住 {len(heat_partial_fb_sids)} 座跳变小时不缺数）。",
                        heat_gain_samples,
                    ),
                    _make_rule(
                        "st_gain_water_integral",
                        "缺/坏水表改用瞬时补水流量积分补全",
                        "瞬时补水 f209 积分 (+)",
                        "对 L0 无有效累计水表 f254 的 147 站及 L2 跳表站，调用瞬时补水流量 f209 积分补算小时补水量。",
                        f"补水可用站净救回 +{g_gain['water']} 座（仅剩双缺 {len(missing_water_drop_sids)} 站无法补救）。",
                        water_gain_samples,
                    ),
                    _make_rule(
                        "st_gain_prev_hold",
                        "温压坏值/短时掉线前 6 小时顶替保底",
                        "前值顶替算法",
                        "对 L2 被屏蔽的温压传感器断路极值、倒挂或短时掉线小时，自动向前查找 6 小时内最后正常读数复制顶替。",
                        "保住温压工况曲线连续性（连续坏超 6 小时仍维持留空，不强行造数）。",
                        sensor_hold_samples,
                    ),
                    _make_rule(
                        "st_gain_elec_none",
                        "累计电表缺失无法用算法补全",
                        "源站缺瞬时电功率字段",
                        "与热表、水表不同，源站接口未提供瞬时电功率字段，因此 L0 缺表和 L2 跳表的电耗无法通过积分补回。",
                        "耗电量在本层增益为 +0，如实保持有效出数（避免编造虚假电耗）。",
                        [],
                    ),
                ],
            },
            {
                "stage_id": "result",
                "step_no": "R",
                "role": "result",
                "role_label": "结果层",
                "title": "清洗后最终出数",
                "subtitle": "正式入表可信指标",
                "accent": "emerald",
                "entity_badge": f"热 {r_heat_final} · 电 {r_elec_final} · 水 {r_water_final}",
                "metric_inspectors": st_metric_inspectors["result"],
                "stage_inspector": _make_stage_inspector(
                    "st_result_all",
                    "最终出数台账",
                    f"清洗后最终出数明细（热 {r_heat_final} · 电 {r_elec_final} · 水 {r_water_final} · 温压 {r_tp_final}）",
                    "结果层 R",
                    "汇总经过 L0 源头拦截、L1 口径纠偏与 L2 坏表/挂零/顶替清洗后的 242 座站最终出数结果，展示每座站最终采用值及口径状态。",
                    "有效出数指标直接送入驾驶舱与正式日报，挂零与缺表站继续标红留痕或留空。",
                    st_result_records,
                ),
                "rules": [],
            },
        ],
    )

    return {
        "entity_key": "station",
        "title": "换热站（242 座）",
        "time_scope_label": (
            f"{target_d.isoformat()} {hour:02d}:00 单小时数据"
            if hour is not None
            else (
                f"{target_d.isoformat()} 全天严查（任一小时出错即计）"
                if is_strict
                else f"{target_d.isoformat()} 全天（已结束整点汇总）"
            )
        ),
        "retention_banner": (
            f"当前有 {missing_area_count} 座站尚未录入供热面积，跳变判定极限暂按 10 万㎡（67.5 GJ/h）估算；可在「8类主体台账」中补录。"
            if missing_area_count > 0
            else None
        ),
        "summary": {
            "total_expected": total_stations,
            "total_present": len(present_sids),
            "raw_heat_total_gj": _round(raw_heat_total, 2) if has_raw_heat else None,
            "clean_heat_total_gj": _round(clean_heat_total, 2) if has_clean_heat else None,
            "heat_diff_gj": _round(clean_heat_total - raw_heat_total, 2) if (has_raw_heat and has_clean_heat) else None,
            "ticket_count": len(st_tickets),
        },
        "stages": stages,
    }


def _build_merchant_pipeline(
    target_d: date,
    hour: Optional[int],
    merchants_meta: List[Dict[str, Any]],
    mc_rows: List[Dict[str, Any]],
    tickets: List[Dict[str, Any]],
    mc_daily_rows: Optional[List[Dict[str, Any]]] = None,
    day_mode: str = "net",
) -> Dict[str, Any]:
    """构建商业用户（464户 + 测试户）清洗流水线。"""
    is_strict = hour is None and day_mode == "strict"
    mc_tickets = [t for t in tickets if t.get("entity_type") == "MERCHANT"]
    steam_mids = {m["merchant_id"] for m in merchants_meta if str(m.get("rdry") or "").strip() == "蒸汽"}

    unreg_samples: List[Dict[str, Any]] = []
    steam_scale_samples: List[Dict[str, Any]] = []
    sensor_hold_samples: List[Dict[str, Any]] = []
    missing_mc_samples: List[Dict[str, Any]] = []
    seen_missing_mids: set[str] = set()

    raw_heat_ref = 0.0
    clean_heat_total = 0.0
    has_raw = False
    has_clean = False
    reg_present: set[str] = set()
    reg_online: set[str] = set()
    offline_names: set[str] = set()

    for r in mc_rows:
        bh_txt = _fmt_hour(r.get("biz_hour"))
        sname = r.get("source_name") or r.get("merchant_id") or "未命名商户"
        tags = _split_tags(r.get("fault_tag"))
        val_src = str(r.get("value_source") or "")
        is_reg = bool(r.get("is_registered"))
        mid = r.get("merchant_id")

        h_raw_inst = _f(r.get("heat_raw"))
        h_clean_hr = _f(r.get("hour_heat_gj"))

        if not is_reg:
            unreg_samples.append({
                "entity_id": sname,
                "entity_name": sname,
                "biz_hour": bh_txt,
                "raw_text": f"瞬时热 {_fmt_val(h_raw_inst, ' GJ/h')}, 流量 {_fmt_val(r.get('flow_raw'), ' t/h')}",
                "clean_text": "已剔除，不计入正式报表",
                "note": "源站多传回来的未入正式 464 户台账的测试商户",
            })
            continue

        if mid:
            reg_present.add(mid)
            if r.get("online"):
                reg_online.add(mid)
            else:
                offline_names.add(sname)

        if h_raw_inst is not None:
            raw_heat_ref += h_raw_inst
            has_raw = True
        if h_clean_hr is not None:
            clean_heat_total += h_clean_hr
            has_clean = True

        if val_src == "SOURCE_EMPTY" or (val_src == "OFFLINE_PERMANENT" and _f(r.get("heat_clean")) is None and h_clean_hr is None):
            key_m = str(mid or sname)
            if key_m not in seen_missing_mids:
                seen_missing_mids.add(key_m)
                missing_mc_samples.append({
                    "entity_id": key_m,
                    "entity_name": sname,
                    "biz_hour": bh_txt,
                    "raw_text": "源站本小时空传" if val_src == "SOURCE_EMPTY" else "长期通讯离线且前 6 小时无有效值",
                    "clean_text": "本小时留空（未放行进入汇总）",
                    "note": "源站空传或信号离线且无法自动顶替，留空不造数",
                })

        if mid in steam_mids and ((_f(r.get("flow_raw")) or 0) > 0 or (_f(r.get("heat_raw")) or 0) > 0):
            steam_scale_samples.append({
                "entity_id": mid,
                "entity_name": sname,
                "biz_hour": bh_txt,
                "raw_text": f"原流量 {_fmt_val(r.get('flow_raw'), ' kg/h')}, 原热量 {_fmt_val(r.get('heat_raw'), ' MJ/h')}, 回温 {_fmt_val(r.get('temp_ret_raw'), '℃')}",
                "clean_text": f"折算流量 {_fmt_val(r.get('flow_clean'), ' t/h')}, 折算热量 {_fmt_val(r.get('heat_clean'), ' GJ/h')}",
                "note": "蒸汽商户源站传的是千克和兆焦（放大了 1000 倍），已自动 ÷1000 并屏蔽 -200℃ 假回温",
            })

        has_sensor_fault = "SENSOR_OUT_OF_RANGE" in tags or "TEMP_INVERSION" in tags
        has_prev_hold = val_src in ("MASKED_PREV_HOLD", "INTERP_TEMP_OFFLINE")
        if has_sensor_fault or has_prev_hold:
            sensor_hold_samples.append({
                "entity_id": mid or sname,
                "entity_name": sname,
                "biz_hour": bh_txt,
                "raw_text": (
                    f"供/回温 {_fmt_val(r.get('temp_sup_raw'))}/{_fmt_val(r.get('temp_ret_raw'), '℃')}, 瞬热 {_fmt_val(h_raw_inst, ' GJ/h')}"
                    if has_sensor_fault
                    else "通讯掉线或传感器断路"
                ),
                "clean_text": (
                    f"已屏蔽并用前 6 小时正常值顶替（瞬热 {_fmt_val(r.get('heat_clean'), ' GJ/h')}）"
                    if has_prev_hold
                    else f"清洗后 供/回 {_fmt_val(r.get('temp_sup_clean'))}/{_fmt_val(r.get('temp_ret_clean'), '℃')}, 瞬热 {_fmt_val(r.get('heat_clean'), ' GJ/h')}"
                ),
                "note": "屏蔽 -200℃ 断路热乱码、超 500 GJ/h 极值、供<=回倒挂或短时掉线，并尝试用前 6 小时正常读数顶替",
            })

    if mc_rows:
        for m in merchants_meta:
            mid = m["merchant_id"]
            if mid not in reg_present and mid not in seen_missing_mids:
                seen_missing_mids.add(mid)
                missing_mc_samples.append({
                    "entity_id": mid,
                    "entity_name": m["name"],
                    "biz_hour": "全时段无记录",
                    "raw_text": "源站 /get_sh_data/ 未返回该商户",
                    "clean_text": "未采到，留空未放行",
                    "note": "台账中存在但源站接口未返回此户数据",
                })

    meta_mids = {m["merchant_id"] for m in merchants_meta}
    rows_by_mid: Dict[str, List[Dict[str, Any]]] = {}
    for r in mc_rows:
        if r.get("is_registered") and r.get("merchant_id"):
            rows_by_mid.setdefault(r["merchant_id"], []).append(r)

    l0_missing_mids: set[str] = set()
    if mc_rows:
        for mid in meta_mids:
            mrows = rows_by_mid.get(mid, [])
            if not mrows:
                l0_missing_mids.add(mid)
            elif is_strict and any(
                r.get("value_source") == "SOURCE_EMPTY"
                or (
                    r.get("value_source") == "OFFLINE_PERMANENT"
                    and _f(r.get("heat_clean")) is None
                    and _f(r.get("hour_heat_gj")) is None
                )
                for r in mrows
            ):
                l0_missing_mids.add(mid)
            elif (not is_strict) and all(
                r.get("value_source") == "OFFLINE_PERMANENT"
                and _f(r.get("heat_clean")) is None
                and _f(r.get("hour_heat_gj")) is None
                for r in mrows
            ):
                l0_missing_mids.add(mid)

    steam_scaled_mids = {x["entity_id"] for x in steam_scale_samples} & meta_mids
    unreg_names = {x["entity_id"] for x in unreg_samples}

    l2_drop_heat_mids: set[str] = set()
    l2_drop_tp_mids: set[str] = set()
    l2_hold_only_heat_mids: set[str] = set()
    l2_hold_only_tp_mids: set[str] = set()
    for mid, mrows in rows_by_mid.items():
        if mid in l0_missing_mids:
            continue
        if is_strict:
            any_heat_bad = any(
                "SENSOR_OUT_OF_RANGE" in _split_tags(r.get("fault_tag"))
                or "TEMP_INVERSION" in _split_tags(r.get("fault_tag"))
                or str(r.get("value_source") or "") in ("MASKED_PREV_HOLD", "INTERP_TEMP_OFFLINE")
                or (_f(r.get("hour_heat_gj")) is None and _f(r.get("heat_clean")) is None)
                for r in mrows
            )
            if any_heat_bad:
                if all(_f(r.get("hour_heat_gj")) is not None or _f(r.get("heat_clean")) is not None for r in mrows):
                    l2_hold_only_heat_mids.add(mid)
                else:
                    l2_drop_heat_mids.add(mid)
            any_tp_bad = any(
                "SENSOR_OUT_OF_RANGE" in _split_tags(r.get("fault_tag"))
                or "TEMP_INVERSION" in _split_tags(r.get("fault_tag"))
                or str(r.get("value_source") or "") in ("MASKED_PREV_HOLD", "INTERP_TEMP_OFFLINE")
                or (_f(r.get("temp_sup_clean")) is None and _f(r.get("temp_ret_clean")) is None)
                for r in mrows
            )
            if any_tp_bad:
                if all(_f(r.get("temp_sup_clean")) is not None or _f(r.get("temp_ret_clean")) is not None for r in mrows):
                    l2_hold_only_tp_mids.add(mid)
                else:
                    l2_drop_tp_mids.add(mid)
        else:
            if all(_f(r.get("hour_heat_gj")) is None and _f(r.get("heat_clean")) is None for r in mrows):
                l2_drop_heat_mids.add(mid)
            elif all(str(r.get("value_source") or "") in ("MASKED_PREV_HOLD", "INTERP_TEMP_OFFLINE") for r in mrows):
                l2_hold_only_heat_mids.add(mid)
            if all(_f(r.get("temp_sup_clean")) is None and _f(r.get("temp_ret_clean")) is None for r in mrows):
                l2_drop_tp_mids.add(mid)
            elif all(str(r.get("value_source") or "") in ("MASKED_PREV_HOLD", "INTERP_TEMP_OFFLINE") for r in mrows):
                l2_hold_only_tp_mids.add(mid)

    l2_rescue_mids = ({x["entity_id"] for x in sensor_hold_samples} & meta_mids) - l0_missing_mids - l2_drop_heat_mids
    mc_partial_hold_mids = set() if is_strict else (l2_rescue_mids - l2_hold_only_heat_mids)

    # 商业用户次日 08:30 日结表底异常核查（fact_merchant_daily）
    daily_anomaly_samples: List[Dict[str, Any]] = []
    if mc_daily_rows:
        daily_by_mid = {d_r["merchant_id"]: d_r for d_r in mc_daily_rows if d_r.get("merchant_id")}
        for m in merchants_meta:
            mid = m["merchant_id"]
            d_rec = daily_by_mid.get(mid)
            if d_rec is None:
                daily_anomaly_samples.append({
                    "entity_id": mid,
                    "entity_name": m["name"],
                    "biz_hour": f"{target_d.isoformat()} 日结",
                    "raw_text": "商业日报接口未返回该户日结表底",
                    "clean_text": "隔离缺口，改用当日 15 分钟小时积分合计",
                    "note": "源站次日 08:30 商业日报缺失记录",
                })
            elif _f(d_rec.get("daily_consumption")) is None:
                pl = d_rec.get("raw_payload") if isinstance(d_rec.get("raw_payload"), dict) else {}
                tc, tp = _f(pl.get("tot_curr")), _f(pl.get("tot_prev"))
                if tc is not None and tp is not None and tc < tp:
                    raw_d = f"日结表底倒走（止 {_fmt_num_simple(tc)} < 起 {_fmt_num_simple(tp)}）"
                    note_d = "商业日结表底止码小于起码，已回退隔离"
                else:
                    raw_d = "日结起止表底缺失"
                    note_d = "起止表底字段不全，无法算出日耗"
                daily_anomaly_samples.append({
                    "entity_id": mid,
                    "entity_name": m["name"],
                    "biz_hour": f"{target_d.isoformat()} 日结",
                    "raw_text": raw_d,
                    "clean_text": "丢弃坏日结，改以小时积分合计为准",
                    "note": note_d,
                })

    total_expected = len(merchants_meta)
    metric_specs = [
        {"key": "heat", "label": "热量", "unit": "户", "total": total_expected},
        {"key": "tp", "label": "温度工况", "unit": "户", "total": total_expected},
    ]

    l2_mc_deduct_heat = len(l2_drop_heat_mids | l2_hold_only_heat_mids)
    l2_mc_deduct_tp = len(l2_drop_tp_mids | l2_hold_only_tp_mids)
    g_mc_gain_heat = len(l2_hold_only_heat_mids)
    g_mc_gain_tp = len(l2_hold_only_tp_mids)

    r_heat_final = max(0, total_expected - len(l0_missing_mids) - l2_mc_deduct_heat + g_mc_gain_heat)
    r_tp_final = max(0, total_expected - len(l0_missing_mids) - l2_mc_deduct_tp + g_mc_gain_tp)

    mc_source_records: List[Dict[str, Any]] = []
    mc_result_records: List[Dict[str, Any]] = []
    mc_traces: Dict[str, List[Dict[str, Any]]] = {"heat": [], "tp": []}
    for m in merchants_meta:
        mid = m["merchant_id"]
        mname = m["name"]
        mrows = rows_by_mid.get(mid, [])
        rdry_lbl = str(m.get("rdry") or "水暖")
        if not mrows:
            has_any_mc = bool(mc_rows)
            mc_source_records.append({
                "entity_id": mid,
                "entity_name": mname,
                "biz_hour": "0 小时",
                "raw_text": "源站接口未返回该商户记录",
                "clean_text": "进入 L0 拦截",
                "note": f"介质：{rdry_lbl}",
            })
            mc_result_records.append({
                "entity_id": mid,
                "entity_name": mname,
                "biz_hour": "0 小时",
                "raw_text": "源站未传回",
                "clean_text": "热量/工况均未出数（L0 已拦截）",
                "note": f"介质：{rdry_lbl}",
            })
            for k_m in ("heat", "tp"):
                mc_traces[k_m].append({
                    "entity_id": mid,
                    "entity_name": mname,
                    "biz_hour": "0 小时",
                    "layers": {
                        "source": (1, True, "未传回" if has_any_mc else "待采集", "无记录", f"介质：{rdry_lbl}"),
                        "intercept": (0 if has_any_mc else 1, not has_any_mc, "源站未返回" if has_any_mc else "无记录", "L0 拦截留空" if has_any_mc else "待采集", "入口缺数拦截"),
                        "filter1": (2 if has_any_mc else 1, not has_any_mc, "L0 已拦截" if has_any_mc else "-", "维持留空" if has_any_mc else "-", "-"),
                        "filter2": (2 if has_any_mc else 1, not has_any_mc, "L0 已拦截" if has_any_mc else "-", "维持留空" if has_any_mc else "-", "-"),
                        "gain": (2 if has_any_mc else 1, not has_any_mc, "L0 已拦截" if has_any_mc else "-", "无法补全(+0)" if has_any_mc else "-", "全时段无记录"),
                        "result": (2 if has_any_mc else 1, not has_any_mc, "未传回", "未出数（L0 拦截）" if has_any_mc else "待采集", f"介质：{rdry_lbl}"),
                    },
                })
            continue

        latest_m = mrows[-1]
        raw_h_vals = [_f(r.get("heat_raw")) for r in mrows if _f(r.get("heat_raw")) is not None]
        clean_hr_vals = [_f(r.get("hour_heat_gj")) for r in mrows if _f(r.get("hour_heat_gj")) is not None]
        raw_inst_latest = _f(latest_m.get("heat_raw"))
        clean_inst_latest = _f(latest_m.get("heat_clean"))
        raw_tp = f"{_fmt_val(latest_m.get('temp_sup_raw'), '℃')}/{_fmt_val(latest_m.get('temp_ret_raw'), '℃')}"
        clean_tp = f"{_fmt_val(latest_m.get('temp_sup_clean'), '℃')}/{_fmt_val(latest_m.get('temp_ret_clean'), '℃')}"
        mc_source_records.append({
            "entity_id": mid,
            "entity_name": mname,
            "biz_hour": f"接入 {len(mrows)} 小时",
            "raw_text": f"原瞬热 {_fmt_val(raw_inst_latest, ' GJ/h')} · 原温 {raw_tp}",
            "clean_text": "已接入待清洗" if mid not in l0_missing_mids else "长期离线无有效值（L0 拦截）",
            "note": f"介质：{rdry_lbl}",
        })

        bh_cov = f"覆盖 {len(mrows)} 小时"
        is_steam = mid in steam_scaled_mids
        heat_sum_str = f"累计 {_fmt_val(sum(clean_hr_vals) if clean_hr_vals else None, ' GJ')}"
        # 热量逐层
        if mid in l0_missing_mids:
            h_mc_layers = {
                "source": (1, True, f"接入 {len(mrows)}h", "长期离线无读数", f"介质：{rdry_lbl}"),
                "intercept": (0, False, "长期通讯离线且前 6h 无正常值", "L0 拦截留空", "入口阻断不造数"),
                "filter1": (2, False, "L0 已拦截", "维持留空", "-"),
                "filter2": (2, False, "L0 已拦截", "维持留空", "-"),
                "gain": (2, False, "L0 已拦截", "无法补全(+0)", "前 6h 无有效基准"),
                "result": (2, False, "-", "未出数（L0 拦截）", "长期离线"),
            }
        elif mid in l2_drop_heat_mids:
            h_mc_layers = {
                "source": (1, True, f"原瞬热 {_fmt_val(raw_inst_latest, ' GJ/h')}", "已接入", f"介质：{rdry_lbl}"),
                "intercept": (1, True, bh_cov, "通过 L0", "-"),
                "filter1": (0 if is_steam else 1, True, f"原瞬热 {_fmt_val(raw_inst_latest)}", f"通过 L1" + ("（÷1000）" if is_steam else ""), "蒸汽单位换算" if is_steam else "标准单位"),
                "filter2": (0, False, f"探头极值/离线超6h", "L2 屏蔽留空", "连续异常无可用热量"),
                "gain": (2, False, "L2 已屏蔽且无前值", "无法补全(+0)", "-"),
                "result": (2, False, "-", "未出数（L2 剔除）", "传感器持续故障"),
            }
        elif mid in l2_hold_only_heat_mids:
            h_mc_layers = {
                "source": (1, True, f"原瞬热 {_fmt_val(raw_inst_latest, ' GJ/h')}", "已接入", f"介质：{rdry_lbl}"),
                "intercept": (1, True, bh_cov, "通过 L0", "-"),
                "filter1": (0 if is_steam else 1, True, f"原瞬热 {_fmt_val(raw_inst_latest)}", "通过 L1", "-"),
                "filter2": (0, False, "探头坏值/短时离线", "L2 先屏蔽坏点", "交 G 层前 6h 顶替"),
                "gain": (0, True, "L2 已屏蔽", f"G 层顶替补全 → {heat_sum_str}", "前 6h 正常值顶替救回 (+1)"),
                "result": (0, True, f"原瞬热 {_fmt_val(raw_inst_latest)}", heat_sum_str, "前 6h 顶替出数"),
            }
        else:
            is_ph = mid in mc_partial_hold_mids
            h_mc_layers = {
                "source": (1, True, f"原瞬热 {_fmt_val(raw_inst_latest, ' GJ/h')}", "已接入", f"介质：{rdry_lbl}"),
                "intercept": (1, True, bh_cov, "通过 L0", "-"),
                "filter1": (0 if is_steam else 1, True, f"原 {_fmt_val(raw_inst_latest, ' MJ/h')}" if is_steam else bh_cov, f"蒸汽÷1000 → {_fmt_val(clean_inst_latest, ' GJ/h')}" if is_steam else "通过 L1", "蒸汽单位纠偏" if is_steam else "水暖标准 GJ"),
                "filter2": (0 if is_ph else 1, True, "部分小时超限/掉线" if is_ph else heat_sum_str, f"屏蔽坏小时（保留正常段）" if is_ph else f"通过 L2：{heat_sum_str}", "坏小时交 G 顶替" if is_ph else "正常"),
                "gain": (0 if is_ph else 1, True, "部分小时坏点" if is_ph else heat_sum_str, f"局部 6h 顶替 → {heat_sum_str}" if is_ph else f"保持放行 {heat_sum_str}", "局部顶替保连续性" if is_ph else "实测直出"),
                "result": (1, True, f"原瞬热 {_fmt_val(raw_inst_latest)}", f"{heat_sum_str}（最新瞬热 {_fmt_val(clean_inst_latest, ' GJ/h')}）", "实测直出" if not (is_steam or is_ph) else "；".join(x for x in ["蒸汽÷1000" if is_steam else "", "局部6h顶替" if is_ph else ""] if x)),
            }
        mc_traces["heat"].append({"entity_id": mid, "entity_name": mname, "biz_hour": bh_cov, "layers": h_mc_layers})

        # 温度工况逐层
        if mid in l0_missing_mids:
            tp_mc_layers = {
                "source": (1, True, f"接入 {len(mrows)}h", "长期离线", f"介质：{rdry_lbl}"),
                "intercept": (0, False, "长期离线无读数", "L0 拦截留空", "-"),
                "filter1": (2, False, "L0 已拦截", "维持留空", "-"),
                "filter2": (2, False, "L0 已拦截", "维持留空", "-"),
                "gain": (2, False, "L0 已拦截", "无法补全(+0)", "-"),
                "result": (2, False, "-", "未出数（L0 拦截）", "-"),
            }
        elif mid in l2_drop_tp_mids:
            tp_mc_layers = {
                "source": (1, True, f"原温 {raw_tp}", "已接入", f"介质：{rdry_lbl}"),
                "intercept": (1, True, raw_tp, "通过 L0", "-"),
                "filter1": (0 if is_steam else 1, True, raw_tp, "已抹除 -200℃ 假回温" if is_steam else "通过 L1", "-"),
                "filter2": (0, False, f"供/回温断路或倒挂({raw_tp})", "L2 屏蔽留空", "无有效温压"),
                "gain": (2, False, "L2 已屏蔽", "无法补全(+0)", "-"),
                "result": (2, False, raw_tp, "未出数（L2 剔除）", "探头故障留空"),
            }
        elif mid in l2_hold_only_tp_mids:
            tp_mc_layers = {
                "source": (1, True, f"原温 {raw_tp}", "已接入", f"介质：{rdry_lbl}"),
                "intercept": (1, True, raw_tp, "通过 L0", "-"),
                "filter1": (1, True, raw_tp, "通过 L1", "-"),
                "filter2": (0, False, f"断路/倒挂/离线({raw_tp})", "L2 先屏蔽坏值", "交 G 层顶替"),
                "gain": (0, True, "L2 已屏蔽", f"G 层前6h顶替 → {clean_tp}", "前 6h 顶替救回 (+1)"),
                "result": (0, True, raw_tp, clean_tp, "前 6h 顶替出数"),
            }
        else:
            is_ph_tp = mid in mc_partial_hold_mids
            tp_mc_layers = {
                "source": (1, True, f"原温 {raw_tp}", "已接入", f"介质：{rdry_lbl}"),
                "intercept": (1, True, raw_tp, "通过 L0", "-"),
                "filter1": (0 if is_steam else 1, True, raw_tp, f"蒸汽抹假回温 → {clean_tp}" if is_steam else "通过 L1", "蒸汽假回温处理" if is_steam else "-"),
                "filter2": (0 if is_ph_tp else 1, True, f"部分小时异常" if is_ph_tp else raw_tp, f"屏蔽坏小时" if is_ph_tp else f"通过 L2：{clean_tp}", "-"),
                "gain": (0 if is_ph_tp else 1, True, "局部坏小时" if is_ph_tp else clean_tp, f"局部 6h 顶替 → {clean_tp}" if is_ph_tp else f"保持放行 {clean_tp}", "-"),
                "result": (1, True, raw_tp, clean_tp, "实测直出"),
            }
        mc_traces["tp"].append({"entity_id": mid, "entity_name": mname, "biz_hour": bh_cov, "layers": tp_mc_layers})

        notes_m = []
        if mid in steam_scaled_mids:
            notes_m.append("蒸汽单位÷1000换算")
        if mid in l2_rescue_mids:
            notes_m.append("坏值已前6h顶替")
        if mid in l0_missing_mids:
            heat_res_txt = "未出数（L0 拦截）"
        elif mid in l2_drop_heat_mids:
            heat_res_txt = "未出数（L2 剔除）"
        else:
            heat_sum_txt = _fmt_val(sum(clean_hr_vals) if clean_hr_vals else None, " GJ")
            heat_res_txt = f"累计 {heat_sum_txt}（最新瞬热 {_fmt_val(clean_inst_latest, ' GJ/h')}）"
        mc_result_records.append({
            "entity_id": mid,
            "entity_name": mname,
            "biz_hour": f"覆盖 {len(mrows)} 小时",
            "raw_text": f"最近原始 {_fmt_val(raw_h_vals[-1] if raw_h_vals else None)} · 温 {raw_tp}",
            "clean_text": f"{heat_res_txt} · 温 {clean_tp}",
            "note": "；".join(notes_m) if notes_m else "实测直出",
        })

    mc_metric_inspectors = _build_metric_stage_inspectors(
        "mc",
        metric_specs,
        mc_traces,
        [
            ("source", "S", "数据源层", "商业用户 464 户正式台账原始接入快照。"),
            ("intercept", "L0", "拦截层", "经过 L0 拦截未返回及长期离线无有效值商户后的剩余结果。"),
            ("filter1", "L1", "过滤层", "经过 L1 测试户剥离与蒸汽商户 ÷1000 单位纠偏后的结果。"),
            ("filter2", "L2", "过滤层", "经过 L2 屏蔽传感器断路/倒挂及日结倒走回退后的结果。"),
            ("gain", "G", "增益层", "经过 G 层前 6 小时正常值顶替恢复后的可用结果。"),
            ("result", "R", "结果层", "六层流水线处理完毕后最终进入正式报表的可用商业用户结果。"),
        ],
    )

    stages = _build_funnel_stages(
        metric_specs,
        [
            {
                "stage_id": "source",
                "step_no": "S",
                "role": "source",
                "role_label": "数据源层",
                "title": "源站商业户接入",
                "subtitle": f"正式台账 {total_expected} 户（另含测试 {len(unreg_names)} 户）",
                "accent": "slate",
                "entity_badge": f"台账 {total_expected} 户（入库 {len(reg_present)} 户）",
                "metric_inspectors": mc_metric_inspectors["source"],
                "stage_inspector": _make_stage_inspector(
                    "mc_source_all",
                    "接入原始明细",
                    f"商业用户源站接入快照（台账 {total_expected} 户）",
                    "数据源层 S",
                    "展示 464 户正式台账商业用户在源站接口的原始传回情况，含水暖/蒸汽原始读数与未传回商户。",
                    "所有正式台账户在此进入清洗链路（测试户将在 L1 剥离）。",
                    mc_source_records,
                ),
                "rules": [],
            },
            {
                "stage_id": "intercept",
                "step_no": "L0",
                "role": "intercept",
                "role_label": "拦截层",
                "title": "缺数与长期离线拦截",
                "subtitle": "未采到或无有效值不放行",
                "accent": "red",
                "entity_badge": f"拦截 {len(l0_missing_mids)} 户" if l0_missing_mids else "无缺数拦截",
                "deduct_map": {"heat": len(l0_missing_mids), "tp": len(l0_missing_mids)},
                "metric_inspectors": mc_metric_inspectors["intercept"],
                "rules": [
                    _make_rule(
                        "mc_source_missing_or_offline",
                        "未采到或长期离线无有效值",
                        "源站缺失或长期离线",
                        "台账 464 户中，源站接口未返回记录，或者信号一直离线且前 6 小时也找不到正常读数可顶替的商业用户。",
                        "直接阻断不放行，留空不计入小时耗热汇总，绝不凭空造数。",
                        missing_mc_samples,
                    ),
                ],
            },
            {
                "stage_id": "filter1",
                "step_no": "L1",
                "role": "filter",
                "role_label": "过滤层",
                "title": "测试户剥离与单位换算",
                "subtitle": "准入过滤与蒸汽单位纠偏",
                "accent": "blue",
                "entity_badge": f"剔除测试 {len(unreg_names)} · 换算 {len(steam_scaled_mids)}",
                "rescue_map": {"heat": (len(steam_scaled_mids), "换算"), "tp": (len(steam_scaled_mids), "纠偏")} if steam_scaled_mids else {},
                "metric_inspectors": mc_metric_inspectors["filter1"],
                "rules": [
                    _make_rule(
                        "mc_unregistered",
                        "未入台账测试商户",
                        "源站多传了测试户",
                        "源站商业用户接口里混进了不在 464 户正式台账里的测试商户。",
                        "正式小时报表和累计耗热统计里全部排除掉，只在「异常数据监测」里留条提醒。",
                        unreg_samples,
                    ),
                    _make_rule(
                        "mc_steam_scale",
                        "蒸汽商户计量单位放大(1000倍)",
                        "源站单位未折算",
                        "供热介质是「蒸汽」的商业户，原系统传过来的是 kg/h 和 MJ/h（比标准单位放大了 1000 倍），而且回水温度常常报 -200℃。",
                        "系统自动把蒸汽户的流量和热量除以 1000 换算成 t/h 和 GJ/h，并把 <=-10℃ 的假回温抹掉。",
                        steam_scale_samples,
                    ),
                ],
            },
            {
                "stage_id": "filter2",
                "step_no": "L2",
                "role": "filter",
                "role_label": "过滤层",
                "title": "传感器与日结坏值屏蔽",
                "subtitle": "屏蔽探头极值/倒挂及坏日结",
                "accent": "blue",
                "entity_badge": f"小时异常 {len({x['entity_id'] for x in sensor_hold_samples})} · 日结 {len(daily_anomaly_samples)}",
                "deduct_map": {"heat": l2_mc_deduct_heat, "tp": l2_mc_deduct_tp},
                "metric_inspectors": mc_metric_inspectors["filter2"],
                "rules": [
                    _make_rule(
                        "mc_sensor_prev_hold",
                        "断路极值、供回倒挂或短时掉线屏蔽",
                        "现场传感器 / 通讯",
                        "水暖商户温度探头断路（如 -200℃）会导致原系统瞬时热量爆表；本层屏蔽供温 >150℃（蒸汽 >600℃）、压力 >2.5 MPa、瞬时热 >500 GJ/h、供<=回倒挂以及短时掉线坏值。",
                        "坏点全部屏蔽隔离，有前序正常值者交由 G 层前 6 小时顶替，找不到则留空。",
                        sensor_hold_samples,
                    ),
                    _make_rule(
                        "mc_daily_meter_anomaly",
                        "次日日结表底缺失或倒走回退",
                        "源站商业日报轨",
                        "核对次日 08:30 商业日报表底是否缺传或止码小于起码（表底倒走）；本日若尚未到次日采集时间则保持待机。",
                        "异常日结一律隔离回退，改用当日 15 分钟小时积分合计保证数据连续性。",
                        daily_anomaly_samples,
                    ),
                ],
            },
            {
                "stage_id": "gain",
                "step_no": "G",
                "role": "gain",
                "role_label": "增益层",
                "title": "前 6 小时正常值顶替增益",
                "subtitle": "对 L2 短时屏蔽时段算法补全(+)",
                "accent": "teal",
                "entity_badge": f"救回 +{g_mc_gain_heat} 户 · 局部顶替 {len(mc_partial_hold_mids)} 户",
                "gain_map": {"heat": g_mc_gain_heat, "tp": g_mc_gain_tp},
                "metric_inspectors": mc_metric_inspectors["gain"],
                "rescue_map": {} if is_strict else ({"heat": (len(mc_partial_hold_mids), "局部顶替"), "tp": (len(mc_partial_hold_mids), "局部顶替")} if mc_partial_hold_mids else {}),
                "rules": [
                    _make_rule(
                        "mc_gain_prev_hold",
                        "短时掉线与坏点前 6 小时顶替救回",
                        "前值顶替算法 (+)",
                        "针对 L2 屏蔽掉的短时掉线及断路极值时段，从前 6 小时内最后一次正常读数复制顶替，使整点面积分不受坏点拉偏。",
                        f"保住 {len(l2_rescue_mids)} 户商业用户曲线连续出数（其中全时段依赖顶替净增回 +{g_mc_gain_heat} 户）。",
                        sensor_hold_samples,
                    ),
                ],
            },
            {
                "stage_id": "result",
                "step_no": "R",
                "role": "result",
                "role_label": "结果层",
                "title": "清洗后最终出数",
                "subtitle": "整点面积分算小时耗热",
                "accent": "emerald",
                "entity_badge": f"热量 {r_heat_final} 户 · 温压 {r_tp_final} 户",
                "metric_inspectors": mc_metric_inspectors["result"],
                "stage_inspector": _make_stage_inspector(
                    "mc_result_all",
                    "最终出数台账",
                    f"商业用户最终出数明细（热量 {r_heat_final} 户 · 温压 {r_tp_final} 户）",
                    "结果层 R",
                    "呈现正式 464 户商业用户经过测试户剥离、蒸汽单位折算及坏值顶替后的最终耗热量与供回温出数结果。",
                    "合格出数计入商业汇总与排行。",
                    mc_result_records,
                ),
                "rules": [],
            },
        ],
    )

    return {
        "entity_key": "merchant",
        "title": "商业用户（464 户）",
        "time_scope_label": (
            f"{target_d.isoformat()} {hour:02d}:00 单小时数据"
            if hour is not None
            else (
                f"{target_d.isoformat()} 全天严查（任一小时出错即计）"
                if is_strict
                else f"{target_d.isoformat()} 全天（已结束小时积分累计）"
            )
        ),
        "summary": {
            "total_expected": total_expected,
            "total_present": len(reg_present),
            "raw_heat_total_gj": _round(raw_heat_ref, 2) if has_raw else None,
            "clean_heat_total_gj": _round(clean_heat_total, 2) if has_clean else None,
            "heat_diff_gj": _round(clean_heat_total - raw_heat_ref, 2) if (has_raw and has_clean) else None,
            "ticket_count": len(mc_tickets),
        },
        "stages": stages,
    }


def _build_upstream_pipeline(
    target_d: date,
    hour: Optional[int],
    up_meta: List[Dict[str, Any]],
    up_rows: List[Dict[str, Any]],
    tickets: List[Dict[str, Any]],
    day_mode: str = "net",
) -> Dict[str, Any]:
    """构建热源/首站/网口上游点位清洗流水线。"""
    is_strict = hour is None and day_mode == "strict"
    up_tickets = [t for t in tickets if t.get("entity_type") == "UPSTREAM"]

    cum_isolated_samples: List[Dict[str, Any]] = []
    overflow_samples: List[Dict[str, Any]] = []
    sensor_hold_samples: List[Dict[str, Any]] = []
    comm_lag_samples: List[Dict[str, Any]] = []
    missing_up_samples: List[Dict[str, Any]] = []
    seen_missing_up: set[str] = set()

    raw_heat_total = 0.0
    clean_heat_total = 0.0
    has_raw = False
    has_clean = False
    present_keys: set[Tuple[str, str]] = set()
    up_has_valid_heat: set[Tuple[str, str]] = set()
    up_excluded_keys: set[Tuple[str, str]] = set()

    for r in up_rows:
        key = (str(r.get("data_zone") or ""), str(r.get("source_name") or ""))
        present_keys.add(key)
        dname = r.get("display_name") or r.get("source_name") or ""
        bh_txt = _fmt_hour(r.get("biz_hour"))
        tags = _split_tags(r.get("fault_tag"))
        val_src = str(r.get("value_source") or "")

        hr_raw = _f(r.get("hour_heat_raw_gj"))
        hr_clean = _f(r.get("hour_heat_gj"))
        if hr_raw is not None:
            raw_heat_total += hr_raw
            has_raw = True
        if hr_clean is not None:
            clean_heat_total += hr_clean
            has_clean = True
        if (
            _f(r.get("heat_clean")) is not None
            or hr_clean is not None
            or _f(r.get("temp_clean")) is not None
            or _f(r.get("pressure_clean")) is not None
            or _f(r.get("flow_clean")) is not None
        ):
            up_has_valid_heat.add(key)

        is_cum = "累计" in str(dname)
        if is_cum and _f(r.get("heat_raw")) is not None:
            up_excluded_keys.add(key)
            cum_isolated_samples.append({
                "entity_id": f"{key[0]}:{key[1]}",
                "entity_name": dname,
                "biz_hour": bh_txt,
                "raw_text": f"原累计读数 {_fmt_val(r.get('heat_raw'), ' GJ')}",
                "clean_text": "已隔离（不按瞬时热量积分）",
                "note": "点位名称带「累计」，属于总表底读数而非每小时速率，不能直接积分",
            })

        has_sensor_fault = "SENSOR_OUT_OF_RANGE" in tags
        has_prev_hold = val_src == "MASKED_PREV_HOLD"
        if has_sensor_fault or has_prev_hold:
            up_excluded_keys.add(key)
            diffs = []
            for fld, lbl, u in (("temp", "温度", "℃"), ("pressure", "压力", "MPa"), ("flow", "流量", "t/h"), ("heat", "瞬热", "GJ/h")):
                rv, cv = r.get(f"{fld}_raw"), r.get(f"{fld}_clean")
                if _num_differs(rv, cv):
                    diffs.append(f"{lbl} {_fmt_val(rv, u)} → {_fmt_val(cv, u)}")
            sensor_hold_samples.append({
                "entity_id": f"{key[0]}:{key[1]}",
                "entity_name": dname,
                "biz_hour": bh_txt,
                "raw_text": "；".join(diffs) if diffs else f"原温 {_fmt_val(r.get('temp_raw'), '℃')}, 原热 {_fmt_val(r.get('heat_raw'), ' GJ/h')}",
                "clean_text": (
                    f"已屏蔽并用前 6 小时正常值顶替（温 {_fmt_val(r.get('temp_clean'), '℃')}, 瞬热 {_fmt_val(r.get('heat_clean'), ' GJ/h')}）"
                    if has_prev_hold
                    else _humanize_source(val_src)
                ),
                "note": f"蒸汽温度>=600℃、热水温度>150℃、压力越限或瞬热>{UPSTREAM_MAX_HEAT_GJH:.0f} GJ/h；屏蔽后用前 6 小时最后正常读数顶替",
            })

        if "COMM_OFFLINE" in tags:
            comm_lag_samples.append({
                "entity_id": f"{key[0]}:{key[1]}",
                "entity_name": dname,
                "biz_hour": bh_txt,
                "raw_text": f"源站最后更新时间 {_fmt_hour(r.get('source_time'))}",
                "clean_text": "保留读数并标注通讯滞后",
                "note": "源站传来的时间比当前采集时间落后了 2 小时以上",
            })

    if up_rows:
        for p in up_meta:
            k = (str(p.get("data_zone") or ""), str(p.get("source_name") or ""))
            eid = f"{k[0]}:{k[1]}"
            if k not in present_keys and eid not in seen_missing_up:
                seen_missing_up.add(eid)
                missing_up_samples.append({
                    "entity_id": eid,
                    "entity_name": p.get("name") or p.get("source_name") or eid,
                    "biz_hour": "全时段无记录",
                    "raw_text": "源站 /gk_get_data/ 未返回此测点",
                    "clean_text": "未采到，留空未放行",
                    "note": "台账中已登记但源站接口未传回",
                })
            elif k in present_keys and k not in up_has_valid_heat and k not in up_excluded_keys and eid not in seen_missing_up:
                seen_missing_up.add(eid)
                missing_up_samples.append({
                    "entity_id": eid,
                    "entity_name": p.get("name") or p.get("source_name") or eid,
                    "biz_hour": "全时段无有效值",
                    "raw_text": "源站返回温/热全为空",
                    "clean_text": "无有效值，留空未放行",
                    "note": "源站返回空值，不参与汇总",
                })

    for tk in up_tickets:
        if "NUMERIC(" in str(tk.get("rule_desc") or "") or "1000000000" in str(tk.get("raw_value_text") or ""):
            overflow_samples.append(_ticket_sample(tk, "入库前已自动置空，防止整批保存失败"))

    rows_by_up_key: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for r in up_rows:
        k = (str(r.get("data_zone") or ""), str(r.get("source_name") or ""))
        rows_by_up_key.setdefault(k, []).append(r)

    meta_up_keys = {(str(p.get("data_zone") or ""), str(p.get("source_name") or "")) for p in up_meta}
    cum_isolate_keys = {
        k for k, urows in rows_by_up_key.items()
        if k in meta_up_keys and any("累计" in str(r.get("display_name") or r.get("source_name") or "") and _f(r.get("heat_raw")) is not None for r in urows)
    }

    l0_missing_up_keys: set[Tuple[str, str]] = set()
    if up_rows:
        for k in meta_up_keys:
            urows = rows_by_up_key.get(k, [])
            if k not in present_keys:
                l0_missing_up_keys.add(k)
            elif is_strict and k not in cum_isolate_keys:
                any_empty_hr = any(
                    str(r.get("value_source") or "") == "SOURCE_EMPTY"
                    or (
                        _f(r.get("heat_clean")) is None
                        and _f(r.get("hour_heat_gj")) is None
                        and _f(r.get("temp_clean")) is None
                        and _f(r.get("pressure_clean")) is None
                        and _f(r.get("flow_clean")) is None
                        and "SENSOR_OUT_OF_RANGE" not in _split_tags(r.get("fault_tag"))
                        and str(r.get("value_source") or "") != "MASKED_PREV_HOLD"
                    )
                    for r in urows
                )
                if any_empty_hr:
                    l0_missing_up_keys.add(k)
            elif k not in up_has_valid_heat and k not in up_excluded_keys and k not in cum_isolate_keys:
                l0_missing_up_keys.add(k)

    l2_drop_up_keys: set[Tuple[str, str]] = set()
    l2_hold_only_up_keys: set[Tuple[str, str]] = set()
    for k, urows in rows_by_up_key.items():
        if k not in meta_up_keys or k in l0_missing_up_keys:
            continue
        if is_strict:
            if k in cum_isolate_keys:
                continue
            any_bad_up = any(
                "SENSOR_OUT_OF_RANGE" in _split_tags(r.get("fault_tag"))
                or str(r.get("value_source") or "") == "MASKED_PREV_HOLD"
                or (
                    _f(r.get("heat_clean")) is None
                    and _f(r.get("hour_heat_gj")) is None
                    and _f(r.get("temp_clean")) is None
                    and _f(r.get("pressure_clean")) is None
                    and _f(r.get("flow_clean")) is None
                )
                for r in urows
            )
            if any_bad_up:
                all_rescued_up = all(
                    _f(r.get("heat_clean")) is not None
                    or _f(r.get("hour_heat_gj")) is not None
                    or _f(r.get("temp_clean")) is not None
                    or _f(r.get("pressure_clean")) is not None
                    or _f(r.get("flow_clean")) is not None
                    for r in urows
                )
                if all_rescued_up:
                    l2_hold_only_up_keys.add(k)
                else:
                    l2_drop_up_keys.add(k)
        else:
            if all(
                _f(r.get("heat_clean")) is None
                and _f(r.get("hour_heat_gj")) is None
                and _f(r.get("temp_clean")) is None
                and _f(r.get("pressure_clean")) is None
                and _f(r.get("flow_clean")) is None
                for r in urows
            ):
                l2_drop_up_keys.add(k)
            elif k not in cum_isolate_keys and all(str(r.get("value_source") or "") == "MASKED_PREV_HOLD" for r in urows):
                l2_hold_only_up_keys.add(k)

    l2_rescue_up_eids = {x["entity_id"] for x in sensor_hold_samples}
    l2_rescue_up_keys = {
        tuple(eid.split(":", 1))
        for eid in l2_rescue_up_eids
        if tuple(eid.split(":", 1)) in meta_up_keys
        and tuple(eid.split(":", 1)) not in l0_missing_up_keys
        and tuple(eid.split(":", 1)) not in l2_drop_up_keys
    }
    up_partial_hold_cnt = 0 if is_strict else len(l2_rescue_up_keys - l2_hold_only_up_keys)

    total_expected = len(up_meta)
    metric_specs = [
        {"key": "points", "label": "有效测点", "unit": "点", "total": total_expected},
    ]
    l2_up_deduct = len(l2_drop_up_keys | l2_hold_only_up_keys)
    g_up_gain = len(l2_hold_only_up_keys)
    r_up_final = max(0, total_expected - len(l0_missing_up_keys) - len(cum_isolate_keys) - l2_up_deduct + g_up_gain)

    up_source_records: List[Dict[str, Any]] = []
    up_result_records: List[Dict[str, Any]] = []
    up_traces: Dict[str, List[Dict[str, Any]]] = {"points": []}
    up_lag_keys = {x["entity_id"] for x in comm_lag_samples}
    up_hold_keys = {x["entity_id"] for x in sensor_hold_samples}
    up_partial_hold_keys = l2_rescue_up_keys - l2_hold_only_up_keys
    for p in up_meta:
        k = (str(p.get("data_zone") or ""), str(p.get("source_name") or ""))
        eid = f"{k[0]}:{k[1]}"
        pname = p.get("name") or p.get("source_name") or eid
        urows = rows_by_up_key.get(k, [])
        if not urows:
            has_any_up = bool(up_rows)
            up_source_records.append({
                "entity_id": eid,
                "entity_name": pname,
                "biz_hour": "0 小时",
                "raw_text": "源站接口未返回此测点",
                "clean_text": "进入 L0 拦截",
                "note": f"分区：{k[0] or '-'}",
            })
            up_result_records.append({
                "entity_id": eid,
                "entity_name": pname,
                "biz_hour": "0 小时",
                "raw_text": "源站未传回",
                "clean_text": "无有效值（L0 已拦截）",
                "note": "未参与上游汇总",
            })
            up_traces["points"].append({
                "entity_id": eid,
                "entity_name": pname,
                "biz_hour": "0 小时",
                "layers": {
                    "source": (1, True, "未传回" if has_any_up else "待采集", "无记录", f"分区：{k[0] or '-'}"),
                    "intercept": (0 if has_any_up else 1, not has_any_up, "源站未返回" if has_any_up else "无记录", "L0 拦截留空" if has_any_up else "待采集", "入口缺数拦截"),
                    "filter1": (2 if has_any_up else 1, not has_any_up, "L0 已拦截" if has_any_up else "-", "维持留空" if has_any_up else "-", "-"),
                    "filter2": (2 if has_any_up else 1, not has_any_up, "L0 已拦截" if has_any_up else "-", "维持留空" if has_any_up else "-", "-"),
                    "gain": (2 if has_any_up else 1, not has_any_up, "L0 已拦截" if has_any_up else "-", "无法补全(+0)" if has_any_up else "-", "-"),
                    "result": (2 if has_any_up else 1, not has_any_up, "未传回", "无有效值（L0 拦截）" if has_any_up else "待采集", "-"),
                },
            })
            continue
        lu = urows[-1]
        raw_parts = []
        clean_parts = []
        for fld, lbl, u in (("temp", "温", "℃"), ("pressure", "压", "MPa"), ("flow", "流", "t/h"), ("heat", "热", "GJ/h")):
            if _f(lu.get(f"{fld}_raw")) is not None:
                raw_parts.append(f"{lbl}{_fmt_val(lu.get(f'{fld}_raw'), u)}")
            if _f(lu.get(f"{fld}_clean")) is not None:
                clean_parts.append(f"{lbl}{_fmt_val(lu.get(f'{fld}_clean'), u)}")
        raw_p_txt = " · ".join(raw_parts) if raw_parts else "源站返回全为空值"
        clean_p_txt = " · ".join(clean_parts) or "已放行"
        up_source_records.append({
            "entity_id": eid,
            "entity_name": pname,
            "biz_hour": f"接入 {len(urows)} 小时",
            "raw_text": raw_p_txt,
            "clean_text": "进入 L0 拦截" if k in l0_missing_up_keys else "已接入待清洗",
            "note": f"分区：{k[0] or '-'}",
        })
        up_notes = []
        if k in cum_isolate_keys:
            up_notes.append("L1累计点位已隔离")
        if eid in up_hold_keys:
            up_notes.append("超限已前6h顶替")
        if eid in up_lag_keys:
            up_notes.append("通讯滞后>2h告警")
        up_result_records.append({
            "entity_id": eid,
            "entity_name": pname,
            "biz_hour": f"覆盖 {len(urows)} 小时",
            "raw_text": " · ".join(raw_parts) if raw_parts else "原始空值",
            "clean_text": (
                "累计点位已剥离积分(L1)"
                if k in cum_isolate_keys
                else ("无有效值" if (k in l0_missing_up_keys or k in l2_drop_up_keys) else clean_p_txt)
            ),
            "note": "；".join(up_notes) if up_notes else "实测直出",
        })

        bh_cov = f"覆盖 {len(urows)} 小时"
        if k in l0_missing_up_keys:
            up_layers = {
                "source": (1, True, f"接入 {len(urows)}h", raw_p_txt, f"分区：{k[0] or '-'}"),
                "intercept": (0, False, "所有参数全空", "L0 拦截留空", "入口无有效数值"),
                "filter1": (2, False, "L0 已拦截", "维持留空", "-"),
                "filter2": (2, False, "L0 已拦截", "维持留空", "-"),
                "gain": (2, False, "L0 已拦截", "无法补全(+0)", "-"),
                "result": (2, False, raw_p_txt, "无有效值（L0 拦截）", "-"),
            }
        elif k in cum_isolate_keys:
            up_layers = {
                "source": (1, True, f"接入 {len(urows)}h", raw_p_txt, f"分区：{k[0] or '-'}"),
                "intercept": (1, True, raw_p_txt, "通过 L0", "-"),
                "filter1": (0, False, "点位带「累计」字样", "L1 隔离置空（不作瞬时积分）", "累计点剥离"),
                "filter2": (2, False, "L1 已隔离", "维持不积分", "-"),
                "gain": (2, False, "L1 已隔离累计表底", "保持隔离(+0)", "-"),
                "result": (2, False, raw_p_txt, "累计点位已剥离积分(L1)", "总表底非瞬时点"),
            }
        elif k in l2_drop_up_keys:
            up_layers = {
                "source": (1, True, f"接入 {len(urows)}h", raw_p_txt, f"分区：{k[0] or '-'}"),
                "intercept": (1, True, raw_p_txt, "通过 L0", "-"),
                "filter1": (1, True, raw_p_txt, "通过 L1", "-"),
                "filter2": (0, False, "持续越限且无前值", "L2 屏蔽留空", "无法顶替"),
                "gain": (2, False, "L2 已屏蔽", "无法补全(+0)", "-"),
                "result": (2, False, raw_p_txt, "无有效值（L2 剔除）", "-"),
            }
        elif k in l2_hold_only_up_keys:
            up_layers = {
                "source": (1, True, f"接入 {len(urows)}h", raw_p_txt, f"分区：{k[0] or '-'}"),
                "intercept": (1, True, raw_p_txt, "通过 L0", "-"),
                "filter1": (1, True, raw_p_txt, "通过 L1", "-"),
                "filter2": (0, False, f"全时段越限({raw_p_txt})", "L2 先屏蔽超限读数", "交 G 层前6h顶替"),
                "gain": (0, True, "L2 已屏蔽", f"G 层前6h顶替 → {clean_p_txt}", "全靠 6h 顶替救回 (+1)"),
                "result": (0, True, raw_p_txt, clean_p_txt, "前 6h 顶替出数"),
            }
        else:
            is_ph_up = k in up_partial_hold_keys
            is_lag = eid in up_lag_keys
            up_layers = {
                "source": (1, True, f"接入 {len(urows)}h", raw_p_txt, f"分区：{k[0] or '-'}"),
                "intercept": (1, True, raw_p_txt, "通过 L0", "-"),
                "filter1": (1, True, raw_p_txt, "通过 L1", "-"),
                "filter2": (0 if (is_ph_up or is_lag) else 1, True, raw_p_txt, ("局部越限已屏蔽（保留正常段）" if is_ph_up else f"通过 L2：{clean_p_txt}") + (" [滞后]" if is_lag else ""), "滞后>2h告警" if is_lag else "-"),
                "gain": (0 if is_ph_up else 1, True, "部分小时越限" if is_ph_up else clean_p_txt, f"局部 6h 顶替 → {clean_p_txt}" if is_ph_up else f"保持放行 {clean_p_txt}", "-"),
                "result": (1, True, raw_p_txt, clean_p_txt, "；".join(up_notes) if up_notes else "实测直出"),
            }
        up_traces["points"].append({"entity_id": eid, "entity_name": pname, "biz_hour": bh_cov, "layers": up_layers})

    up_metric_inspectors = _build_metric_stage_inspectors(
        "up",
        metric_specs,
        up_traces,
        [
            ("source", "S", "数据源层", "热源 / 首站 / 网口 82 个登记测点原始读数接入快照。"),
            ("intercept", "L0", "拦截层", "经过 L0 拦截未传回及全空测点后的剩余可用状态。"),
            ("filter1", "L1", "过滤层", "经过 L1 隔离「累计」表底误混测点及寄存器溢出极值后的状态。"),
            ("filter2", "L2", "过滤层", "经过 L2 汽/水越限屏蔽与通讯滞后检查后的各测点状态。"),
            ("gain", "G", "增益层", "经过 G 层前 6 小时正常值顶替恢复后的上游测点可用状态。"),
            ("result", "R", "结果层", "全流程清洗完成后正式入表计算的 82 个上游测点状态。"),
        ],
    )

    stages = _build_funnel_stages(
        metric_specs,
        [
            {
                "stage_id": "source",
                "step_no": "S",
                "role": "source",
                "role_label": "数据源层",
                "title": "上游源站测点接入",
                "subtitle": f"台账应采 {total_expected} 个热源/首站测点",
                "accent": "slate",
                "entity_badge": f"共 {total_expected} 点（入库 {len(present_keys & meta_up_keys)} 点）",
                "metric_inspectors": up_metric_inspectors["source"],
                "stage_inspector": _make_stage_inspector(
                    "up_source_all",
                    "接入原始明细",
                    f"上游测点源站接入快照（{total_expected} 点）",
                    "数据源层 S",
                    "展示 82 个台账热源/首站/网口测点的源站原始传回数值与缺失点位。",
                    "进入后续缺失拦截、累计隔离与量程校验。",
                    up_source_records,
                ),
                "rules": [],
            },
            {
                "stage_id": "intercept",
                "step_no": "L0",
                "role": "intercept",
                "role_label": "拦截层",
                "title": "缺数与未上报拦截",
                "subtitle": "源站未传回或参数全空",
                "accent": "red",
                "entity_badge": f"拦截 {len(l0_missing_up_keys)} 点" if l0_missing_up_keys else "无缺数拦截",
                "deduct_map": {"points": len(l0_missing_up_keys)},
                "metric_inspectors": up_metric_inspectors["intercept"],
                "rules": [
                    _make_rule(
                        "up_source_missing",
                        "台账测点未采到或全为空",
                        "源站未传回",
                        "上游台账中已登记的热源/首站/网口点位，如果源站接口根本没返回，或者传回的温度/压力/流量/热量全为空值，将被拦截在正式统计之外。",
                        "留空不造数，确保上游热量账目真实可靠。",
                        missing_up_samples,
                    ),
                ],
            },
            {
                "stage_id": "filter1",
                "step_no": "L1",
                "role": "filter",
                "role_label": "过滤层",
                "title": "累计点位隔离与溢出保护",
                "subtitle": "防止算错与数据库回滚",
                "accent": "blue",
                "entity_badge": f"隔离累计 {len({x['entity_id'] for x in cum_isolated_samples})} · 溢出 {len({x['entity_id'] for x in overflow_samples})}",
                "deduct_map": {"points": len(cum_isolate_keys)},
                "metric_inspectors": up_metric_inspectors["filter1"],
                "rules": [
                    _make_rule(
                        "up_cum_isolate",
                        "「累计」表底误当瞬时测点",
                        "原系统点位混杂",
                        "上游接口里混有一些名字带「累计」的测点，它们其实是总表底而不是每小时的瞬时负荷。",
                        "原值照样留存备查，但把瞬时热量清洗值置空剥离，绝不把它拿去按小时积分。",
                        cum_isolated_samples,
                    ),
                    _make_rule(
                        "up_numeric_overflow",
                        "±10 亿级寄存器溢出极值",
                        "现场设备/PLC 乱码",
                        "部分泵频或高温水测点偶尔会报出 ±1000000000.0 这种超出数据库承受范围的天文数字，一旦直接存库会导致整轮 5 分钟采集全部失败回滚。",
                        "存库前自动识别并把这种天文极值置空，同时在异常记录里留下一条证据。",
                        overflow_samples,
                    ),
                ],
            },
            {
                "stage_id": "filter2",
                "step_no": "L2",
                "role": "filter",
                "role_label": "过滤层",
                "title": "汽/水越限屏蔽与通讯检查",
                "subtitle": "量程校验与通讯滞后告警",
                "accent": "blue",
                "entity_badge": f"越限 {len({x['entity_id'] for x in sensor_hold_samples})} · 滞后 {len({x['entity_id'] for x in comm_lag_samples})}",
                "deduct_map": {"points": l2_up_deduct},
                "metric_inspectors": up_metric_inspectors["filter2"],
                "rules": [
                    _make_rule(
                        "up_sensor_prev_hold",
                        "汽/水测点温压或热量超限屏蔽",
                        "现场传感器故障",
                        f"自动按蒸汽（温度>=600℃、压力>15MPa）与热水（温度>150℃、压力>2.5MPa）双量程判定，并拦截超过 {UPSTREAM_MAX_HEAT_GJH:.0f} GJ/h 的瞬时热量。",
                        "先屏蔽掉超限读数防止污染小时面积分，有条件者交由 G 层前 6 小时顶替恢复。",
                        sensor_hold_samples,
                    ),
                    _make_rule(
                        "up_comm_lag",
                        "源站数据通讯滞后 (>2小时)",
                        "现场通讯停滞",
                        "把采集时刻和源站返回的数据时间戳做对比，如果落后超过 2 小时，说明那边的数一直没刷新。",
                        "照实保留读数并标注通讯滞后告警。",
                        comm_lag_samples,
                    ),
                ],
            },
            {
                "stage_id": "gain",
                "step_no": "G",
                "role": "gain",
                "role_label": "增益层",
                "title": "前 6 小时正常值顶替增益",
                "subtitle": "屏蔽后用前值恢复连续性(+)",
                "accent": "teal",
                "entity_badge": f"救回 +{g_up_gain} 点 · 局部顶替 {up_partial_hold_cnt} 点",
                "gain_map": {"points": g_up_gain},
                "metric_inspectors": up_metric_inspectors["gain"],
                "rescue_map": {} if is_strict else ({"points": (up_partial_hold_cnt, "局部顶替")} if up_partial_hold_cnt else {}),
                "rules": [
                    _make_rule(
                        "up_gain_prev_hold",
                        "超限测点前 6 小时正常值顶替恢复",
                        "前值顶替算法 (+)",
                        "对 L2 被量程规则屏蔽掉的汽/水测点，从前 6 小时内最后一次正常值复制顶替。",
                        f"维持上游负荷与温压曲线连续出数（全时段靠顶替恢复 +{g_up_gain} 点，局部顶替保底 {up_partial_hold_cnt} 点）。",
                        sensor_hold_samples,
                    ),
                ],
            },
            {
                "stage_id": "result",
                "step_no": "R",
                "role": "result",
                "role_label": "结果层",
                "title": "清洗后最终出数",
                "subtitle": "整点面积分算小时供热",
                "accent": "emerald",
                "entity_badge": f"有效测点 {r_up_final} 点",
                "metric_inspectors": up_metric_inspectors["result"],
                "stage_inspector": _make_stage_inspector(
                    "up_result_all",
                    "最终出数台账",
                    f"上游测点最终出数明细（有效 {r_up_final} 点）",
                    "结果层 R",
                    "展示 82 个上游测点经过缺数拦截、累计隔离及汽/水越限清洗后的最新有效数值。",
                    "合格点位进入全网热源负荷计算与走势展示。",
                    up_result_records,
                ),
                "rules": [],
            },
        ],
    )

    return {
        "entity_key": "upstream",
        "title": "热源 / 首站 / 网口（上游测点）",
        "time_scope_label": (
            f"{target_d.isoformat()} {hour:02d}:00 单小时数据"
            if hour is not None
            else (
                f"{target_d.isoformat()} 全天严查（任一小时出错即计）"
                if is_strict
                else f"{target_d.isoformat()} 全天汇总"
            )
        ),
        "summary": {
            "total_expected": total_expected,
            "total_present": len(present_keys),
            "raw_heat_total_gj": _round(raw_heat_total, 2) if has_raw else None,
            "clean_heat_total_gj": _round(clean_heat_total, 2) if has_clean else None,
            "heat_diff_gj": _round(clean_heat_total - raw_heat_total, 2) if (has_raw and has_clean) else None,
            "ticket_count": len(up_tickets),
        },
        "stages": stages,
    }


def _build_temp_pipeline(
    target_d: date,
    hour: Optional[int],
    temp_meta: List[Dict[str, Any]],
    temp_rows: List[Dict[str, Any]],
    tickets: List[Dict[str, Any]],
    retention_pruned: bool,
    day_mode: str = "net",
) -> Dict[str, Any]:
    """构建居民室温（2097户 + 未入账3户）清洗流水线（兼容 48 小时滚动清理限制）。"""
    is_strict = hour is None and day_mode == "strict"
    td_tickets = [t for t in tickets if t.get("entity_type") == "TEMP_DEVICE"]

    unreg_samples: List[Dict[str, Any]] = []
    offline_7d_samples: List[Dict[str, Any]] = []
    range_samples: List[Dict[str, Any]] = []
    missing_td_samples: List[Dict[str, Any]] = []

    valid_temps: List[float] = []
    raw_temps: List[float] = []
    latest_bh_txt = ""
    present_td_ids: set[str] = set()
    snapshot_rows: List[Dict[str, Any]] = []
    observed_td_hours_cnt = 0

    if temp_rows:
        latest_bh = max(r["biz_hour"] for r in temp_rows)
        latest_bh_txt = _fmt_hour(latest_bh)
        snapshot_rows = [r for r in temp_rows if r["biz_hour"] == latest_bh]

        for r in snapshot_rows:
            t_raw = _f(r.get("temp_raw"))
            t_clean = _f(r.get("temp_clean"))
            if t_raw is not None:
                raw_temps.append(t_raw)
            if r.get("is_online_valid") and t_clean is not None:
                valid_temps.append(t_clean)

        if is_strict:
            reg_ids_by_hr: Dict[Any, set[str]] = {}
            seen_unreg: set[str] = set()
            seen_off: set[str] = set()
            seen_rng: set[str] = set()
            for r in temp_rows:
                bh_r = r.get("biz_hour")
                bh_str = _fmt_hour(bh_r)
                did = r.get("temp_device_id") or ""
                if r.get("is_registered"):
                    reg_ids_by_hr.setdefault(bh_r, set()).add(did)
                else:
                    if did not in seen_unreg:
                        seen_unreg.add(did)
                        unreg_samples.append({
                            "entity_id": did,
                            "entity_name": f"{r.get('station_name_raw') or '未知站'}-{r.get('village_name') or did}",
                            "biz_hour": bh_str,
                            "raw_text": f"原始室温 {_fmt_val(_f(r.get('temp_raw')), '℃')}",
                            "clean_text": "已剔除，不计入正式均温",
                            "note": "源站新挂出来但尚未纳入 2,097 户正式台账的测温终端",
                        })
                    continue
                dname = f"{r.get('station_name_raw') or '未知站'}-{r.get('village_name') or did}"
                tags = _split_tags(r.get("fault_tag"))
                t_raw = _f(r.get("temp_raw"))
                if "COMM_OFFLINE" in tags and did not in seen_off:
                    seen_off.add(did)
                    offline_7d_samples.append({
                        "entity_id": did,
                        "entity_name": dname,
                        "biz_hour": bh_str,
                        "raw_text": f"最后上传 {r.get('upload_time') or '空'}",
                        "clean_text": "从平均室温与达标率中剔除",
                        "note": "超过 7 天没上传过新数据（长期僵尸掉线户）",
                    })
                elif ("SENSOR_OUT_OF_RANGE" in tags or not r.get("is_online_valid")) and "COMM_OFFLINE" not in tags and did not in seen_rng:
                    seen_rng.add(did)
                    range_samples.append({
                        "entity_id": did,
                        "entity_name": dname,
                        "biz_hour": bh_str,
                        "raw_text": f"原始室温 {_fmt_val(t_raw, '℃')}",
                        "clean_text": "已剔除，不参与均温计算",
                        "note": "室温 <=5℃、>40℃ 或为空，明显不是正常供暖期室温",
                    })
            observed_td_hours = sorted(reg_ids_by_hr.keys())
            observed_td_hours_cnt = len(observed_td_hours)
            all_hr_present = set.intersection(*(reg_ids_by_hr[bh] for bh in observed_td_hours)) if observed_td_hours else set()
            present_td_ids = all_hr_present
            for td in temp_meta:
                did = td["temp_device_id"]
                if did not in present_td_ids:
                    st_n = td.get("station_name") or "未知站"
                    dev_n = td.get("name") or did
                    missing_td_samples.append({
                        "entity_id": did,
                        "entity_name": f"{st_n}-{dev_n}",
                        "biz_hour": f"全天严查（共 {observed_td_hours_cnt} 整点）",
                        "raw_text": "全天至少有 1 个整点未传回该终端",
                        "clean_text": "L0 严查拦截，不参与全天均温达标",
                        "note": "严查模式下，当天保留的任意整点缺回即归入 L0 拦截",
                    })
        else:
            for r in snapshot_rows:
                did = r.get("temp_device_id") or ""
                present_td_ids.add(did)
                dname = f"{r.get('station_name_raw') or '未知站'}-{r.get('village_name') or did}"
                tags = _split_tags(r.get("fault_tag"))
                t_raw = _f(r.get("temp_raw"))

                if not r.get("is_registered"):
                    unreg_samples.append({
                        "entity_id": did,
                        "entity_name": dname,
                        "biz_hour": latest_bh_txt,
                        "raw_text": f"原始室温 {_fmt_val(t_raw, '℃')}",
                        "clean_text": "已剔除，不计入正式均温",
                        "note": "源站新挂出来但尚未纳入 2,097 户正式台账的测温终端",
                    })
                if "COMM_OFFLINE" in tags:
                    offline_7d_samples.append({
                        "entity_id": did,
                        "entity_name": dname,
                        "biz_hour": latest_bh_txt,
                        "raw_text": f"最后上传 {r.get('upload_time') or '空'}",
                        "clean_text": "从平均室温与达标率中剔除",
                        "note": "超过 7 天没上传过新数据（长期僵尸掉线户）",
                    })
                if "SENSOR_OUT_OF_RANGE" in tags:
                    range_samples.append({
                        "entity_id": did,
                        "entity_name": dname,
                        "biz_hour": latest_bh_txt,
                        "raw_text": f"原始室温 {_fmt_val(t_raw, '℃')}",
                        "clean_text": "已剔除，不参与均温计算",
                        "note": "室温 <=5℃、>40℃ 或为空，明显不是正常供暖期室温",
                    })

            for td in temp_meta:
                did = td["temp_device_id"]
                if did not in present_td_ids:
                    st_n = td.get("station_name") or "未知站"
                    dev_n = td.get("name") or did
                    missing_td_samples.append({
                        "entity_id": did,
                        "entity_name": f"{st_n}-{dev_n}",
                        "biz_hour": latest_bh_txt,
                        "raw_text": "源站本小时未传回该终端",
                        "clean_text": "未采到，不参与均温统计",
                        "note": "正式台账 2,097 户内有登记但当前接口未返回",
                    })
    else:
        for tk in td_tickets:
            fc = str(tk.get("fault_code") or "")
            if fc == "SOFTWARE_DEFECT":
                unreg_samples.append(_ticket_sample(tk, "已剔除（未入正式台账）"))
            elif fc == "COMM_OFFLINE":
                offline_7d_samples.append(_ticket_sample(tk, "已剔除（超过 7 天未上传）"))
            elif fc == "SENSOR_OUT_OF_RANGE":
                range_samples.append(_ticket_sample(tk, "已剔除（超限无效室温）"))

    total_expected = len(temp_meta)
    total_present = len({r.get("temp_device_id") for r in temp_rows if r.get("is_registered")}) if temp_rows else 0
    raw_avg = _round(sum(raw_temps) / len(raw_temps), 2) if raw_temps else None
    clean_avg = _round(sum(valid_temps) / len(valid_temps), 2) if valid_temps else None

    retention_banner = (
        f"所选日期的居民室温逐小时明细已按「只留近 48 小时」策略自动清理；下方为您展示永久留存的剔除拦截记录（共 {len(td_tickets)} 条）。"
        if (retention_pruned and not temp_rows)
        else (
            f"当前取该日最新保留的整点数据（{latest_bh_txt}）展示；居民室温明细在库保留 48 小时。"
            if latest_bh_txt
            else "所选时段暂无居民室温采集记录（请检查采集设置中的登录 Cookie 是否有效）。"
        )
    )

    meta_td_ids = {td["temp_device_id"] for td in temp_meta}
    unreg_td_ids = {x["entity_id"] for x in unreg_samples}
    l0_missing_dids = ({x["entity_id"] for x in missing_td_samples} & meta_td_ids) if temp_rows else set()
    l0_missing_td_cnt = len(l0_missing_dids)
    l2_offline_dids = ({x["entity_id"] for x in offline_7d_samples} & meta_td_ids) - l0_missing_dids
    l2_range_dids = ({x["entity_id"] for x in range_samples} & meta_td_ids) - l0_missing_dids - l2_offline_dids
    l2_invalid_td_cnt = len(l2_offline_dids | l2_range_dids) if temp_rows else 0

    metric_specs = [
        {"key": "temp", "label": "有效室温", "unit": "户", "total": total_expected},
    ]
    r_td_final = (
        max(0, total_expected - l0_missing_td_cnt - l2_invalid_td_cnt)
        if (is_strict or not temp_rows)
        else len(valid_temps)
    )

    snap_by_did = {r.get("temp_device_id"): r for r in snapshot_rows if r.get("is_registered") and r.get("temp_device_id")}
    td_source_records: List[Dict[str, Any]] = []
    td_result_records: List[Dict[str, Any]] = []
    td_traces: Dict[str, List[Dict[str, Any]]] = {"temp": []}
    for td in temp_meta:
        did = td["temp_device_id"]
        dname = f"{td.get('station_name') or '未知站'}-{td.get('name') or did}"
        if not temp_rows:
            td_source_records.append({
                "entity_id": did,
                "entity_name": dname,
                "biz_hour": "已过 48h 清理期",
                "raw_text": "逐小时明细已按 48 小时策略清理",
                "clean_text": "台账在册终端",
                "note": "超过 48 小时仅留存永久剔除工单，不保留原始室温逐条缓存",
            })
            td_result_records.append({
                "entity_id": did,
                "entity_name": dname,
                "biz_hour": "已过 48h 清理期",
                "raw_text": "-",
                "clean_text": "请切至近 48 小时日期查看单户最终室温",
                "note": "历史日期可通过下方 L1/L2 规则查看留存工单",
            })
            td_traces["temp"].append({
                "entity_id": did,
                "entity_name": dname,
                "biz_hour": "已过 48h 清理期",
                "layers": {
                    "source": (1, True, "台账在册", "近 48h 明细外", "超过 48h 策略清理"),
                    "intercept": (1, True, "-", "未核查(已清理)", "-"),
                    "filter1": (1, True, "-", "未核查(已清理)", "-"),
                    "filter2": (1, True, "-", "未核查(已清理)", "-"),
                    "result": (1, True, "-", "请切至近 48 小时日期", "严禁前值顶替与算法插值"),
                },
            })
            continue
        sr = snap_by_did.get(did)
        if sr is None or (is_strict and did in l0_missing_dids):
            td_source_records.append({
                "entity_id": did,
                "entity_name": dname,
                "biz_hour": latest_bh_txt or "最新整点",
                "raw_text": "源站本整点未传回该终端",
                "clean_text": "进入 L0 未上报拦截",
                "note": "不参与本小时全网均温计算",
            })
            td_result_records.append({
                "entity_id": did,
                "entity_name": dname,
                "biz_hour": latest_bh_txt or "最新整点",
                "raw_text": "未上报",
                "clean_text": "未出数（L0 已拦截）",
                "note": "不造假也不用前值顶替",
            })
            td_traces["temp"].append({
                "entity_id": did,
                "entity_name": dname,
                "biz_hour": latest_bh_txt or "最新整点",
                "layers": {
                    "source": (1, True, "源站未传回", "无原始室温", "入口缺失"),
                    "intercept": (0, False, "未传回记录", "L0 拦截未放行", "接口未返回此户"),
                    "filter1": (2, False, "L0 已拦截", "维持留空", "-"),
                    "filter2": (2, False, "L0 已拦截", "维持留空", "-"),
                    "result": (2, False, "未上报", "未出数（L0 已拦截，严禁顶替）", "室温绝不顶替造数"),
                },
            })
            continue
        t_raw = _f(sr.get("temp_raw"))
        t_clean = _f(sr.get("temp_clean"))
        raw_t_str = f"原始室温 {_fmt_val(t_raw, '℃')}"
        td_source_records.append({
            "entity_id": did,
            "entity_name": dname,
            "biz_hour": latest_bh_txt,
            "raw_text": raw_t_str,
            "clean_text": "已接入待过滤",
            "note": f"最后上传 {sr.get('upload_time') or '-'}",
        })
        if did in l2_offline_dids:
            res_txt = "已剔除（L2 掉线 > 7 天）"
            res_note = f"最后上传 {sr.get('upload_time') or '-'}"
            td_layers = {
                "source": (1, True, raw_t_str, "已接入", res_note),
                "intercept": (1, True, raw_t_str, "通过 L0", "-"),
                "filter1": (1, True, raw_t_str, "通过 L1（在册台账）", "-"),
                "filter2": (0, False, res_note, "L2 剔除（>7天未更新僵尸户）", "防旧数拉偏均温"),
                "result": (2, False, raw_t_str, res_txt, f"{res_note}（严禁前值顶替）"),
            }
        elif did in l2_range_dids:
            res_txt = f"已剔除（L2 越限 {_fmt_val(t_raw, '℃')}）"
            res_note = "超出 5℃~40℃ 合理区间或为空"
            td_layers = {
                "source": (1, True, raw_t_str, "已接入", f"最后上传 {sr.get('upload_time') or '-'}"),
                "intercept": (1, True, raw_t_str, "通过 L0", "-"),
                "filter1": (1, True, raw_t_str, "通过 L1（在册台账）", "-"),
                "filter2": (0, False, raw_t_str, res_txt, res_note),
                "result": (2, False, raw_t_str, res_txt, f"{res_note}（严禁插值）"),
            }
        else:
            res_txt = f"有效室温 {_fmt_val(t_clean, '℃')}"
            res_note = "计入全网平均室温与达标率"
            td_layers = {
                "source": (1, True, raw_t_str, "已接入", f"最后上传 {sr.get('upload_time') or '-'}"),
                "intercept": (1, True, raw_t_str, "通过 L0", "-"),
                "filter1": (1, True, raw_t_str, "通过 L1（在册台账）", "-"),
                "filter2": (1, True, raw_t_str, f"通过 L2：{res_txt}", "5℃~40℃ 在线正常"),
                "result": (1, True, f"原值 {_fmt_val(t_raw, '℃')}", res_txt, res_note),
            }
        td_traces["temp"].append({"entity_id": did, "entity_name": dname, "biz_hour": latest_bh_txt, "layers": td_layers})
        td_result_records.append({
            "entity_id": did,
            "entity_name": dname,
            "biz_hour": latest_bh_txt,
            "raw_text": f"原值 {_fmt_val(t_raw, '℃')}",
            "clean_text": res_txt,
            "note": res_note,
        })

    td_metric_inspectors = _build_metric_stage_inspectors(
        "td",
        metric_specs,
        td_traces,
        [
            ("source", "S", "数据源层", "居民室温 2,097 户正式台账终端接入快照（超 500 条预览前 500 户）。"),
            ("intercept", "L0", "拦截层", "经过 L0 拦截当前整点未上报测温终端后的剩余户结果。"),
            ("filter1", "L1", "过滤层", "经过 L1 剥离未入台账终端后，台账内 2,097 户状态。"),
            ("filter2", "L2", "过滤层", "经过 L2 剔除超 7 天未更新僵尸户及超限无效室温后的结果。"),
            ("result", "R", "结果层", "最终计入全网平均室温与达标率的居民测温终端明细（严禁前值顶替与插值，超 500 条预览前 500 户）。"),
        ],
    )

    stages = _build_funnel_stages(
        metric_specs,
        [
            {
                "stage_id": "source",
                "step_no": "S",
                "role": "source",
                "role_label": "数据源层",
                "title": "测温终端原始接入",
                "subtitle": f"正式台账 {total_expected} 户（保留近 48h）",
                "accent": "slate",
                "entity_badge": f"台账 {total_expected} 户（实采 {total_present} 户）" if temp_rows else f"台账 {total_expected} 户（已过 48h）",
                "metric_inspectors": td_metric_inspectors["source"],
                "stage_inspector": _make_stage_inspector(
                    "td_source_all",
                    "接入明细预览",
                    f"居民室温终端接入快照（台账 {total_expected} 户）",
                    "数据源层 S",
                    "按最新整点展示 2,097 户正式台账测温终端的源站上传温度与未上报状态（超 500 条预览前 500 户）。",
                    "未入台账终端在 L1 剥离，僵尸户与越限户在 L2 剔除。",
                    td_source_records,
                ),
                "rules": [],
            },
            {
                "stage_id": "intercept",
                "step_no": "L0",
                "role": "intercept",
                "role_label": "拦截层",
                "title": "未上报终端拦截",
                "subtitle": "接口未传回直接阻断",
                "accent": "red",
                "entity_badge": f"未上报 {l0_missing_td_cnt} 户" if temp_rows else "明细已清理",
                "deduct_map": {"temp": l0_missing_td_cnt},
                "metric_inspectors": td_metric_inspectors["intercept"],
                "rules": [
                    _make_rule(
                        "td_source_missing",
                        "台账测温户未上报",
                        "源站未传回",
                        "正式 2,097 户台账中有登记，但在当前保留的最新整点采集中源站未返回该户记录（过 48h 清理期后无法核对明细）。",
                        "自然未参与均温计算，绝不用前值顶替。",
                        missing_td_samples,
                    ),
                ],
            },
            {
                "stage_id": "filter1",
                "step_no": "L1",
                "role": "filter",
                "role_label": "过滤层",
                "title": "未入台账终端过滤",
                "subtitle": "统一正式统计名单",
                "accent": "blue",
                "entity_badge": f"剥离未入账 {len(unreg_td_ids)} 户",
                "metric_inspectors": td_metric_inspectors["filter1"],
                "rules": [
                    _make_rule(
                        "td_unregistered",
                        "未入台账新增终端",
                        "源站与台账不一致",
                        "源站有时会多传几户尚未收录进 2,097 户正式台账的新终端（或测试终端）。",
                        "不计入正式报表的平均室温与达标率，只在异常监测里留一条核实提醒。",
                        unreg_samples,
                    ),
                ],
            },
            {
                "stage_id": "filter2",
                "step_no": "L2",
                "role": "filter",
                "role_label": "过滤层",
                "title": "僵尸户与超限室温剔除",
                "subtitle": "剔除死数与坏探头",
                "accent": "blue",
                "entity_badge": f"掉线 {len({x['entity_id'] for x in offline_7d_samples})} · 越限 {len({x['entity_id'] for x in range_samples})}",
                "deduct_map": {"temp": l2_invalid_td_cnt},
                "metric_inspectors": td_metric_inspectors["filter2"],
                "rules": [
                    _make_rule(
                        "td_offline_7d",
                        "超 7 天未上传僵尸终端",
                        "现场终端离线",
                        "对比采集时间和测温盒最后一次上传时间，超过 7 天没更新就判为僵尸掉线户。",
                        "严禁长期冻死不动的旧读数混进正式平均室温与达标率。",
                        offline_7d_samples,
                    ),
                    _make_rule(
                        "td_temp_range",
                        "室温越限 (<=5℃ / >40℃ / 空)",
                        "现场测温盒故障",
                        "剔除明显不符合冬季室内供暖常识的坏表读数（<=5℃、>40℃ 或为空）。",
                        "直接从有效样本中移除，防止把全网均温拉偏。",
                        range_samples,
                    ),
                ],
            },
            {
                "stage_id": "result",
                "step_no": "R",
                "role": "result",
                "role_label": "结果层",
                "title": "清洗后最终出数",
                "subtitle": f"均温 {clean_avg} ℃" if clean_avg is not None else "有效达标样本",
                "accent": "emerald",
                "entity_badge": f"有效 {r_td_final} 户" if temp_rows else "见近 48h",
                "metric_inspectors": td_metric_inspectors["result"],
                "stage_inspector": _make_stage_inspector(
                    "td_result_all",
                    "最终样本预览",
                    f"居民室温最终有效样本（有效 {r_td_final} 户）",
                    "结果层 R",
                    "汇总经过 L0 未上报拦截、L1 未入账过滤及 L2 掉线/越限剔除后的居民室温最终可用状态（严禁前值顶替与算法插值，超 500 条预览前 500 户）。",
                    f"当前有效均温：{clean_avg} ℃。" if clean_avg is not None else "仅近 48 小时保留逐户结果明细。",
                    td_result_records,
                ),
                "rules": [],
            },
        ],
    )

    return {
        "entity_key": "temp_device",
        "title": "居民室温（2,097 户）",
        "time_scope_label": (
            f"{target_d.isoformat()} 全天严查（{observed_td_hours_cnt} 整点全过）"
            if (is_strict and observed_td_hours_cnt > 0)
            else (f"{latest_bh_txt} 整点数据" if latest_bh_txt else f"{target_d.isoformat()}（明细仅留 48h）")
        ),
        "retention_banner": retention_banner,
        "summary": {
            "total_expected": total_expected,
            "total_present": total_present,
            "raw_avg_temp": raw_avg,
            "clean_avg_temp": clean_avg,
            "valid_count": len(valid_temps),
            "ticket_count": len(td_tickets),
        },
        "stages": stages,
    }


def get_cleaning_pipeline_overview(
    target_date_str: Optional[str] = None,
    hour: Optional[int] = None,
    day_mode: str = "net",
) -> Dict[str, Any]:
    """汇总选定日期（或单小时）四大主体的数据清洗流水线、规则清单与命中对照样本。"""
    ensure_smart_heating_fact_tables()
    eff_day_mode = "hour" if hour is not None else ("strict" if day_mode == "strict" else "net")
    now_e8 = datetime.now(EAST_8)
    target_d = date.fromisoformat(target_date_str) if target_date_str else now_e8.date()

    if hour is not None:
        win_start = datetime(target_d.year, target_d.month, target_d.day, int(hour), 0, 0, tzinfo=EAST_8)
        win_end = win_start + timedelta(hours=1)
    else:
        win_start = datetime(target_d.year, target_d.month, target_d.day, 0, 0, 0, tzinfo=EAST_8)
        win_end = win_start + timedelta(days=1)

    with engine.connect() as conn:
        stations_meta = [
            dict(r._mapping)
            for r in conn.execute(
                text(
                    "SELECT station_id, name, covered_area, rdfz, center_id "
                    "FROM smart_heating_platform.dict_heating_station ORDER BY name"
                )
            ).fetchall()
        ]
        merchants_meta = [
            dict(r._mapping)
            for r in conn.execute(
                text("SELECT merchant_id, name, rdfz, rdry FROM smart_heating_platform.dict_merchant ORDER BY name")
            ).fetchall()
        ]
        up_meta = [
            dict(r._mapping)
            for r in conn.execute(
                text("SELECT point_id, data_zone, source_name, name FROM smart_heating_platform.dict_upstream_point ORDER BY point_id")
            ).fetchall()
        ]
        temp_meta = [
            dict(r._mapping)
            for r in conn.execute(
                text(
                    "SELECT td.temp_device_id, td.name, td.station_id, "
                    "COALESCE(hs.name, td.station_name) AS station_name "
                    "FROM smart_heating_platform.dict_temp_device td "
                    "LEFT JOIN smart_heating_platform.dict_heating_station hs ON td.station_id = hs.station_id"
                )
            ).fetchall()
        ]

        st_rows = [
            dict(r._mapping)
            for r in conn.execute(
                text(
                    "SELECT biz_hour, station_id, online, "
                    "e1_raw, e1_clean, e3_raw, e3_clean, e4_raw, e4_clean, "
                    "e7_raw, e7_clean, e8_raw, e8_clean, e11_raw, e11_clean, e14_raw, e14_clean, "
                    "tot_j, tot_water_f254, tot_elec_f253, "
                    "hour_heat_raw_gj, hour_heat_gj, hour_heat_source, "
                    "hour_water_t, hour_water_source, hour_elec_kwh, hour_elec_source, value_source, fault_tag "
                    "FROM smart_heating_platform.fact_station_hourly "
                    "WHERE biz_hour >= :ws AND biz_hour < :we ORDER BY biz_hour ASC, station_id ASC"
                ),
                {"ws": win_start, "we": win_end},
            ).fetchall()
        ]

        mc_rows = [
            dict(r._mapping)
            for r in conn.execute(
                text(
                    "SELECT biz_hour, merchant_id, source_name, is_registered, sample_count, online, "
                    "flow_raw, flow_clean, temp_sup_raw, temp_sup_clean, temp_ret_raw, temp_ret_clean, "
                    "heat_raw, heat_clean, hour_heat_gj, value_source, fault_tag "
                    "FROM smart_heating_platform.fact_merchant_hourly "
                    "WHERE biz_hour >= :ws AND biz_hour < :we ORDER BY biz_hour ASC, source_name ASC"
                ),
                {"ws": win_start, "we": win_end},
            ).fetchall()
        ]

        mc_daily_rows = [
            dict(r._mapping)
            for r in conn.execute(
                text(
                    "SELECT merchant_id, daily_consumption, raw_payload "
                    "FROM smart_heating_platform.fact_merchant_daily "
                    "WHERE biz_date = :d"
                ),
                {"d": target_d},
            ).fetchall()
        ]

        up_rows = [
            dict(r._mapping)
            for r in conn.execute(
                text(
                    "SELECT biz_hour, data_zone, source_name, display_name, sample_count, source_time, "
                    "temp_raw, temp_clean, pressure_raw, pressure_clean, flow_raw, flow_clean, "
                    "heat_raw, heat_clean, hour_heat_raw_gj, hour_heat_gj, value_source, fault_tag "
                    "FROM smart_heating_platform.fact_upstream_hourly "
                    "WHERE biz_hour >= :ws AND biz_hour < :we ORDER BY biz_hour ASC, data_zone ASC, source_name ASC"
                ),
                {"ws": win_start, "we": win_end},
            ).fetchall()
        ]

        temp_rows = [
            dict(r._mapping)
            for r in conn.execute(
                text(
                    "SELECT biz_hour, temp_device_id, station_id, is_registered, village_name, "
                    "station_name_raw, temp_raw, temp_clean, upload_time, is_online_valid, fault_tag "
                    "FROM smart_heating_platform.fact_temp_hourly "
                    "WHERE biz_hour >= :ws AND biz_hour < :we"
                ),
                {"ws": win_start, "we": win_end},
            ).fetchall()
        ]

        tickets = [
            dict(r._mapping)
            for r in conn.execute(
                text(
                    "SELECT ticket_id, biz_hour, entity_type, entity_id, entity_name, fault_code, "
                    "owner_party, raw_value_text, clean_strategy, rule_desc, status "
                    "FROM smart_heating_platform.fact_fault_ticket "
                    "WHERE biz_hour >= :ws AND biz_hour < :we ORDER BY biz_hour DESC, ticket_id DESC"
                ),
                {"ws": win_start, "we": win_end},
            ).fetchall()
        ]

    retention_pruned = (now_e8 - win_end).total_seconds() > 48 * 3600

    return {
        "date": target_d.isoformat(),
        "hour": hour,
        "day_mode": eff_day_mode,
        "entities": {
            "station": _build_station_pipeline(target_d, hour, stations_meta, st_rows, tickets, day_mode=eff_day_mode),
            "merchant": _build_merchant_pipeline(target_d, hour, merchants_meta, mc_rows, tickets, mc_daily_rows, day_mode=eff_day_mode),
            "upstream": _build_upstream_pipeline(target_d, hour, up_meta, up_rows, tickets, day_mode=eff_day_mode),
            "temp_device": _build_temp_pipeline(target_d, hour, temp_meta, temp_rows, tickets, retention_pruned, day_mode=eff_day_mode),
        },
    }
