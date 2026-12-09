# -*- coding: utf-8 -*-
"""
供暖期指标竞赛 Excel 报表导出服务。

生成多工作表联动的 .xlsx 工作簿（统一配置 A4 横向适应打印、页边距、水平居中与页脚页码）：
1. 考评兑现汇总：参照《考评意见报告》正文兑现表（名次、单位、基数、指标结果、竞赛指标奖励金额[按5元倍数取整]、其他嘉奖、奖励合计）；
2. 指标得分矩阵：参照《考评意见报告》附图样式（灰底黑框、7家单位横向并列项目与分值，公式联动明细表）；
3. 计算过程明细：7家单位各项指标的计划值、实际完成值、达成率/排名、算式过程与数据来源（跨页打印重复标题行）；
4. 投诉率排名依据（独立子表）：5家供热单位服务投诉率横向排名依据；
5. 额外嘉奖明细（独立子表，按需生成）：各单位与部门额外嘉奖项目、审批状态、核定金额及大段申请理由；
6. 安全考核台账明细（独立子表，按需生成）：非停、安全文明生产及安全环保事故台账明细。
"""

from __future__ import annotations

import io
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

# 标准 7 家单位顺序与名称映射
STANDARD_UNIT_ORDER = [
    "BeiHai",
    "XiangHai",
    "GongRe",
    "JinZhou",
    "BeiFang",
    "JinPu",
    "ZhuangHe",
]

# 统一字体与边框样式
_FONT_FAMILY = "宋体"
_THIN_SIDE = Side(border_style="thin", color="000000")
_BORDER_ALL = Border(left=_THIN_SIDE, right=_THIN_SIDE, top=_THIN_SIDE, bottom=_THIN_SIDE)

_FILL_HEADER = PatternFill(start_color="D9D9D9", end_color="D9D9D9", fill_type="solid")
_FILL_SUBHEADER = PatternFill(start_color="EEF2F7", end_color="EEF2F7", fill_type="solid")
_FILL_SUBTOTAL = PatternFill(start_color="F5F7FA", end_color="F5F7FA", fill_type="solid")
_FILL_DISQUALIFIED = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
_FILL_HIGHLIGHT = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
_FILL_MANUAL = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")

_FONT_TITLE = Font(name=_FONT_FAMILY, size=14, bold=True, color="111827")
_FONT_SUBTITLE = Font(name=_FONT_FAMILY, size=10, italic=False, color="475569")
_FONT_TH = Font(name=_FONT_FAMILY, size=10, bold=True, color="000000")
_FONT_TD = Font(name=_FONT_FAMILY, size=10, color="111827")
_FONT_TD_BOLD = Font(name=_FONT_FAMILY, size=10, bold=True, color="111827")
_FONT_TD_MUTED = Font(name=_FONT_FAMILY, size=9, color="64748B")
_FONT_TD_RED = Font(name=_FONT_FAMILY, size=10, bold=True, color="B91C1C")
_FONT_TD_GREEN = Font(name=_FONT_FAMILY, size=10, bold=True, color="15803D")
_FONT_TD_MANUAL = Font(name=_FONT_FAMILY, size=10, bold=True, color="92400E")
_FONT_MANUAL_TAG = Font(name=_FONT_FAMILY, size=9, bold=True, color="B45309")
_FONT_BLACK_TITLE = Font(name=_FONT_FAMILY, size=14, bold=True, color="000000")
_FONT_BLACK = Font(name=_FONT_FAMILY, size=10, color="000000")
_FONT_BLACK_BOLD = Font(name=_FONT_FAMILY, size=10, bold=True, color="000000")

_ALIGN_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
_ALIGN_LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
_ALIGN_RIGHT = Alignment(horizontal="right", vertical="center", wrap_text=True)


def _to_num(val: Any) -> Optional[float]:
    """安全转换为浮点数；空值返回 None。"""
    if val is None or val == "":
        return None
    try:
        num = float(val)
        return None if num != num else num
    except (TypeError, ValueError):
        return None


def _resolve_extra_reward_status(item: Dict[str, Any]) -> str:
    """解析额外嘉奖审批状态：'pending'（待批准，默认）、'approved'（已批准）、'rejected'（未批准）。"""
    raw_status = str(item.get("approvalStatus") or item.get("approval_status") or "").strip().lower()
    if raw_status in ("pending", "待批准"):
        return "pending"
    if raw_status in ("approved", "已批准"):
        return "approved"
    if raw_status in ("rejected", "unapproved", "未批准"):
        return "rejected"
    raw_approved = item.get("approved")
    if raw_approved is False:
        return "rejected"
    if raw_approved is True:
        return "approved"
    return "pending"


def _is_extra_reward_approved(item: Dict[str, Any]) -> bool:
    """判断额外嘉奖条目是否计入总额（待批准与已批准均计入总额，仅未批准不计入）。"""
    return _resolve_extra_reward_status(item) != "rejected"


def _get_unit_extra_rewards(unit: Dict[str, Any]) -> Tuple[float, List[Dict[str, Any]]]:
    """提取单位的额外嘉奖明细与计入总额的合计金额（含待批准、已批准）。"""
    raw_items = unit.get("extraRewards")
    cleaned_items: List[Dict[str, Any]] = []
    total = 0.0
    has_dict_item = False
    if isinstance(raw_items, list):
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            has_dict_item = True
            title = str(item.get("title") or "").strip()
            reason = str(item.get("reason") or "").strip()
            remark = str(item.get("remark") or "").strip()
            amount = _to_num(item.get("amount"))
            approval_status = _resolve_extra_reward_status(item)
            counted = approval_status != "rejected"
            if not title and not reason and amount is None and not remark:
                continue
            amt_val = float(amount) if amount is not None else 0.0
            if counted:
                total += amt_val
            cleaned_items.append(
                {
                    "title": title or "专项嘉奖",
                    "reason": reason,
                    "amount": amt_val,
                    "remark": remark,
                    "approvalStatus": approval_status,
                    "approved": counted,
                }
            )
    if not has_dict_item:
        fallback_total = _to_num(unit.get("extraRewardTotal"))
        if fallback_total is not None:
            total = float(fallback_total)
    return total, cleaned_items


def _normalize_excel_money(val: float) -> Any:
    """整型金额返回 int，含小数金额保留两位小数。"""
    rounded = round(float(val), 2)
    return int(rounded) if rounded == int(rounded) else rounded


def _format_num_str(val: Optional[float], decimals: int = 2) -> str:
    """将数字格式化为带千分位的展示字符串。"""
    if val is None:
        return "-"
    return f"{val:,.{decimals}f}"


def _build_rate_and_process(
    ind: Dict[str, Any],
    complaint_rank_map: Dict[str, Tuple[int, int]],
    unit_code: str,
) -> Tuple[str, str]:
    """根据指标计算类型，生成达成率/排名文本与简明算式过程说明。"""
    calc_type = str(ind.get("calcType") or "")
    weight = _to_num(ind.get("weight")) or 0.0
    target = _to_num(ind.get("targetValue"))
    actual = _to_num(ind.get("actualValue"))
    score = _to_num(ind.get("score"))

    if calc_type == "complaint_rank":
        if actual is None or score is None:
            return "-", "投诉率暂未出数，不参与排名"
        rank_info = complaint_rank_map.get(unit_code)
        if rank_info:
            rank_num, total_cnt = rank_info
            base_s = _to_num(ind.get("baseRankScore"))
            if base_s is None:
                base_s = max(0.0, 20.0 - (rank_num - 1) * 2.0)
            is_red = bool(ind.get("_isRedListed"))
            is_black = bool(ind.get("_isBlackListed"))
            if is_red:
                return (
                    f"第 {rank_num} 名 (共{total_cnt}家)",
                    f"5家供热单位投诉率升序第{rank_num}名：基础分 {base_s:.2f}分 + 红榜奖励 5.00分 = {score:.2f}分",
                )
            if is_black:
                return (
                    f"第 {rank_num} 名 (共{total_cnt}家)",
                    f"5家供热单位投诉率升序第{rank_num}名 → 20 - ({rank_num}-1)×2 = {score:.2f}分（进入黑榜仅取消兑现资格，排名分仍计入总分）",
                )
            return (
                f"第 {rank_num} 名 (共{total_cnt}家)",
                f"5家供热单位投诉率升序第{rank_num}名 → 20 - ({rank_num}-1)×2 = {score:.2f}分",
            )
        return "-", f"横向排名得分 {score:.2f}分"

    if actual is None:
        return "-", "月报尚未出数，实际值留空（暂不计分）"

    if calc_type == "shutdown":
        times = max(0.0, actual)
        final_s = score if score is not None else max(0.0, weight - times * 5.0)
        return f"{int(times)} 次", f"基准0次，发生{int(times)}次：10 - {int(times)}×5 = {final_s:.2f}分"

    if calc_type == "civic":
        final_s = score if score is not None else max(0.0, min(weight, actual))
        return f"{actual:.1f} / 10", f"现场评定直接计入得分：{final_s:.2f}分"

    if target is None or target <= 0:
        return "-", "缺少计划基准值，暂不计分"

    if calc_type in ("energy_saving", "energy_saving_half"):
        rate = (1.0 + (target - actual) / target) * 100.0
        diff_pct = rate - 100.0
        step = 0.5 if calc_type == "energy_saving_half" else 1.0
        raw_score = weight + diff_pct * step
        cap = weight * 1.2
        final_s = score if score is not None else max(0.0, min(cap, raw_score))
        cap_note = f"（封顶{cap:.2f}）" if raw_score > cap else ("（不计负分）" if raw_score < 0 else "")
        return (
            f"{rate:.2f}%",
            f"完成率=1+({_format_num_str(target)}-{_format_num_str(actual)})/{_format_num_str(target)}={rate:.2f}%；"
            f"{weight:.0f}+({diff_pct:+.2f})×{step:g}={raw_score:.2f}{cap_note} → {final_s:.2f}分",
        )

    if calc_type == "consumption":
        rate = (1.0 + (target - actual) / target) * 100.0
        raw_score = (rate / 100.0) * weight
        cap = weight * 1.2
        final_s = score if score is not None else max(0.0, min(cap, raw_score))
        cap_note = f"（封顶{cap:.2f}）" if raw_score > cap else ("（不计负分）" if raw_score < 0 else "")
        return (
            f"{rate:.2f}%",
            f"完成率={rate:.2f}%；{weight:.0f}×{rate:.2f}%={raw_score:.2f}{cap_note} → {final_s:.2f}分",
        )

    if calc_type == "spot_price":
        rate = (actual / target) * 100.0
        diff_pct = rate - 100.0
        raw_score = weight + (diff_pct / 3.0)
        cap = weight * 1.2
        final_s = score if score is not None else max(0.0, min(cap, raw_score))
        cap_note = f"（封顶{cap:.2f}）" if raw_score > cap else ("（不计负分）" if raw_score < 0 else "")
        return (
            f"{rate:.2f}%",
            f"比值={actual:.2f}/{target:.2f}={rate:.2f}%；{weight:.0f}+({diff_pct:+.2f}÷3)={raw_score:.2f}{cap_note} → {final_s:.2f}分",
        )

    if calc_type == "efficiency":
        rate = (1.0 + (actual - target) / target) * 100.0
        diff_pct = rate - 100.0
        raw_score = weight + diff_pct * 2.0
        cap = weight * 1.1
        final_s = score if score is not None else max(0.0, min(cap, raw_score))
        cap_note = f"（封顶{cap:.2f}）" if raw_score > cap else ("（不计负分）" if raw_score < 0 else "")
        return (
            f"{rate:.2f}%",
            f"完成率=1+({actual:.2f}-{target:.2f})/{target:.2f}={rate:.2f}%；"
            f"{weight:.0f}+({diff_pct:+.2f})×2={raw_score:.2f}{cap_note} → {final_s:.2f}分",
        )

    if calc_type == "pipe_cutoff":
        rate_str = f"{actual:.2f}%"
        final_s = score if score is not None else (0.0 if actual < 95.0 else max(0.0, weight - max(0.0, target - actual)))
        if actual < 95.0:
            return rate_str, f"断管率 {actual:.2f}% < 95%，按规则直接得 0.00分"
        gap = max(0.0, target - actual)
        return rate_str, f"低于标准{gap:.2f}%：{weight:.0f} - {gap:.2f}×1 = {final_s:.2f}分"

    return "-", f"核算得分 {score:.2f}分" if score is not None else "-"


def _get_custom_extra_rewards(raw_items: Any) -> List[Dict[str, Any]]:
    """提取手动输入单位名称的额外嘉奖明细。"""
    if not isinstance(raw_items, list):
        return []
    items: List[Dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        unit_name = str(item.get("unitName") or item.get("unit_name") or "").strip()
        title = str(item.get("title") or "").strip()
        reason = str(item.get("reason") or "").strip()
        remark = str(item.get("remark") or "").strip()
        amt = _to_num(item.get("amount"))
        approval_status = _resolve_extra_reward_status(item)
        counted = approval_status != "rejected"
        if not unit_name and not title and not reason and amt is None:
            continue
        items.append({
            "unitName": unit_name or "其他单位",
            "title": title or "其他专项嘉奖",
            "reason": reason,
            "amount": float(amt) if amt is not None else 0.0,
            "remark": remark,
            "approvalStatus": approval_status,
            "approved": counted,
        })
    return items


def _estimate_wrapped_lines(text: str, col_char_capacity: int) -> int:
    """按全角字符占 2 宽度估算自动换行后的视觉行数，避免 Excel 大段文本被行高截断。"""
    if not text:
        return 1
    capacity = max(10, col_char_capacity)
    total_lines = 0
    for para in str(text).splitlines() or [""]:
        if not para:
            total_lines += 1
            continue
        visual_width = sum(2 if ord(ch) > 127 else 1 for ch in para)
        total_lines += max(1, (visual_width + capacity - 1) // capacity)
    return max(1, total_lines)


def _get_unit_safety_records(unit: Dict[str, Any]) -> List[Dict[str, str]]:
    """提取并规范化单位安全考核台账明细（非停 / 安全文明生产 / 一般及较大及以上事故）。"""
    raw = unit.get("safetyRecords")
    if not isinstance(raw, list):
        return []
    valid_cats = {"civic", "shutdown", "general_accident", "major_accident"}
    items: List[Dict[str, str]] = []
    for rec in raw:
        if not isinstance(rec, dict):
            continue
        cat = str(rec.get("category") or "civic").strip()
        if cat not in valid_cats:
            cat = "civic"
        desc = str(rec.get("description") or "").strip()
        items.append({"category": cat, "description": desc})
    return items


def _get_unit_by_code(units_data: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """按标准单位代码索引。"""
    unit_map: Dict[str, Dict[str, Any]] = {}
    for u in units_data:
        if isinstance(u, dict) and u.get("code"):
            unit_map[str(u["code"])] = u
    return unit_map


def _build_complaint_ranking(units_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """构建 5 家供热单位投诉率升序排名列表。"""
    rows: List[Dict[str, Any]] = []
    for unit in units_data:
        if not isinstance(unit, dict):
            continue
        inds = unit.get("indicators") or []
        c_ind = next((i for i in inds if isinstance(i, dict) and i.get("calcType") == "complaint_rank"), None)
        if not c_ind:
            continue
        val = _to_num(c_ind.get("actualValue"))
        raw_score = _to_num(c_ind.get("score"))
        explicit_base = _to_num(c_ind.get("baseRankScore"))
        is_black = bool(unit.get("isBlackListed"))
        is_red = bool(unit.get("isRedListed"))
        if explicit_base is not None:
            base_score = explicit_base
            final_score = raw_score if raw_score is not None else (base_score + (5.0 if is_red else 0.0))
        else:
            base_score = raw_score
            # 1) 进入黑榜时仍为排名基础分；2) 进入红榜时在排名基础分基础上 +5 分
            final_score = (base_score + 5.0) if (is_red and base_score is not None) else base_score
        rows.append({
            "code": str(unit.get("code") or ""),
            "name": str(unit.get("name") or ""),
            "complaintCount": _to_num(c_ind.get("complaintCount")),
            "heatingArea": _to_num(c_ind.get("heatingArea")),
            "actualValue": val,
            "isManualActual": bool(c_ind.get("isManualActual")),
            "baseScore": base_score,
            "isBlackListed": is_black,
            "isRedListed": is_red,
            "finalScore": final_score,
        })
    rows.sort(key=lambda r: (r["actualValue"] is None, r["actualValue"] if r["actualValue"] is not None else 999999.0))
    for idx, r in enumerate(rows, start=1):
        r["rank"] = idx
    return rows


def _style_range(ws: Any, min_col: int, min_row: int, max_col: int, max_row: int, **kwargs: Any) -> None:
    """批量给区域单元格设置样式。"""
    for row in ws.iter_rows(min_row=min_row, max_row=max_row, min_col=min_col, max_col=max_col):
        for cell in row:
            for attr, val in kwargs.items():
                if val is not None:
                    setattr(cell, attr, val)


def _configure_print_sheet(
    ws: Any,
    *,
    fit_to_height: int = 0,
    repeat_rows: Optional[str] = None,
    footer_title: str = "供暖期指标竞赛考评报表",
) -> None:
    """统一设置适合打印的 A4 横向页面属性：1 页宽自适应、紧凑页边距、水平居中、重复标题行与页码页脚。"""
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = fit_to_height
    ws.print_options.horizontalCentered = True
    ws.page_margins.left = 0.4
    ws.page_margins.right = 0.4
    ws.page_margins.top = 0.5
    ws.page_margins.bottom = 0.55
    ws.page_margins.header = 0.25
    ws.page_margins.footer = 0.25
    if repeat_rows:
        ws.print_title_rows = repeat_rows
    ws.oddFooter.left.text = footer_title
    ws.oddFooter.left.size = 9
    ws.oddFooter.right.text = "第 &P 页 / 共 &N 页"
    ws.oddFooter.right.size = 9


def _match_indicator(unit: Dict[str, Any], name_keywords: Tuple[str, ...]) -> Optional[Dict[str, Any]]:
    """按指标名称关键字匹配单位指标项。"""
    for ind in unit.get("indicators") or []:
        if not isinstance(ind, dict):
            continue
        ind_name = str(ind.get("name") or "")
        if any(kw in ind_name for kw in name_keywords):
            return ind
    return None


def _build_detail_sheet(
    wb: openpyxl.Workbook,
    month_label: str,
    status_note: str,
    units_data: List[Dict[str, Any]],
    complaint_rows: List[Dict[str, Any]],
    now_str: str,
    custom_extra_items: Optional[List[Dict[str, Any]]] = None,
    include_yoy_actual: bool = False,
) -> Tuple[Dict[Tuple[str, str], str], Dict[str, str]]:
    """
    构建 Sheet 3《计算过程明细》，返回：
    - indicator_coord_map: {(unit_code, item_key): "J5"} 用于 Sheet 2 链接
    - subtotal_coord_map: {unit_code: "J12"} 用于校验
    """
    ws = wb.create_sheet(title="计算过程明细")
    ws.views.sheetView[0].showGridLines = True

    col_offset = 1 if include_yoy_actual else 0
    total_cols = 11 + col_offset
    target_col = 5
    actual_col = 6
    yoy_col = 7 if include_yoy_actual else None
    unit_col = 7 + col_offset
    rate_col = 8 + col_offset
    proc_col = 9 + col_offset
    score_col = 10 + col_offset
    source_col = 11 + col_offset
    score_col_letter = get_column_letter(score_col)

    complaint_rank_map: Dict[str, Tuple[int, int]] = {
        r["code"]: (r["rank"], len(complaint_rows)) for r in complaint_rows
    }
    complaint_row_map: Dict[str, Dict[str, Any]] = {r["code"]: r for r in complaint_rows}

    # 标题
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=total_cols)
    ws["A1"] = f"{month_label} 供暖期指标竞赛各单位得分计算过程明细表"
    ws["A1"].font = _FONT_TITLE
    ws["A1"].alignment = _ALIGN_CENTER
    ws.row_dimensions[1].height = 28

    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=total_cols)
    ws["A2"] = f"状态说明：{status_note or '在线实时测算'}   |   导出时间：{now_str}"
    ws["A2"].font = _FONT_SUBTITLE
    ws["A2"].alignment = _ALIGN_CENTER
    ws.row_dimensions[2].height = 20

    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=total_cols)
    ws["A3"] = "着色说明：浅琥珀色底纹单元格表示该指标“实际完成值”经过人工填写或手动调整。"
    ws["A3"].font = _FONT_MANUAL_TAG
    ws["A3"].fill = _FILL_MANUAL
    ws["A3"].alignment = _ALIGN_CENTER
    ws.row_dimensions[3].height = 18

    headers = [
        "参评单位", "指标类别", "考核指标", "权重分",
        "计划值(标准)", "实际完成值",
        *(["同期完成值"] if include_yoy_actual else []),
        "计量单位", "达成率/排名",
        "得分计算过程（算式与规则说明）", "核算得分", "数据来源",
    ]
    ws.row_dimensions[4].height = 24
    for col_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=4, column=col_idx, value=h)
        cell.font = _FONT_TH
        cell.fill = _FILL_HEADER
        cell.border = _BORDER_ALL
        cell.alignment = _ALIGN_CENTER

    unit_map = _get_unit_by_code(units_data)
    indicator_coord_map: Dict[Tuple[str, str], str] = {}
    subtotal_coord_map: Dict[str, str] = {}

    cur_row = 5
    for unit_code in STANDARD_UNIT_ORDER:
        unit = unit_map.get(unit_code)
        if not unit:
            continue
        unit_name = str(unit.get("name") or unit_code)
        unit_start_row = cur_row

        safety_records = _get_unit_safety_records(unit)
        shutdown_records = [r for r in safety_records if r["category"] == "shutdown"]
        civic_records = [r for r in safety_records if r["category"] == "civic"]
        general_records = [r for r in safety_records if r["category"] == "general_accident"]
        major_records = [r for r in safety_records if r["category"] == "major_accident"]

        # 1) 运营指标
        op_inds = [
            i for i in (unit.get("indicators") or [])
            if isinstance(i, dict) and i.get("calcType") != "civic"
        ]
        for ind in op_inds:
            ind_name = str(ind.get("name") or "")
            weight = _to_num(ind.get("weight"))
            target = _to_num(ind.get("targetValue")) if ind.get("hasTarget") else (0.0 if ind.get("calcType") == "shutdown" else None)
            actual = _to_num(ind.get("actualValue"))
            yoy_actual = _to_num(ind.get("yoyActualValue")) if include_yoy_actual else None
            score = _to_num(ind.get("score"))
            ind_ctx = ind
            if ind.get("calcType") == "complaint_rank":
                cr_row = complaint_row_map.get(unit_code)
                if cr_row is not None and cr_row.get("finalScore") is not None:
                    score = float(cr_row["finalScore"])
                ind_ctx = {
                    **ind,
                    "score": score,
                    "baseRankScore": (cr_row.get("baseScore") if cr_row is not None else ind.get("baseRankScore")),
                    "_isRedListed": bool(unit.get("isRedListed")),
                    "_isBlackListed": bool(unit.get("isBlackListed")),
                }
            is_manual_target = bool(ind.get("isManualTarget"))
            is_manual_actual = bool(ind.get("isManualActual"))
            is_manual_score = bool(ind.get("isManualScore"))
            target_reason = str(ind.get("targetModifyReason") or "").strip()
            actual_reason = str(ind.get("actualModifyReason") or "").strip()
            score_reason = str(ind.get("scoreModifyReason") or "").strip()
            rate_str, proc_str = _build_rate_and_process(ind_ctx, complaint_rank_map, unit_code)
            if ind.get("calcType") == "shutdown" and shutdown_records:
                sd_notes = [r["description"] for r in shutdown_records if r["description"]]
                if sd_notes:
                    proc_str = f"{proc_str}（台账：{'；'.join(sd_notes)}）"
            if is_manual_score and score is not None:
                orig_f_score = _to_num(ind.get("formulaScore"))
                orig_txt = f"{orig_f_score:.2f}分" if orig_f_score is not None else "待出数"
                reason_suffix = f"；理由：{score_reason}" if score_reason else ""
                proc_str = f"人工直接锁定得分：{score:.2f}分（原公式得分：{orig_txt}{reason_suffix}）"
            else:
                reason_notes: List[str] = []
                if is_manual_target and target_reason:
                    reason_notes.append(f"计划修正：{target_reason}")
                if is_manual_actual and actual_reason:
                    reason_notes.append(f"完成值修正：{actual_reason}")
                if reason_notes:
                    proc_str = f"{proc_str}（{'；'.join(reason_notes)}）"
            source_text = str(ind.get("sourceLabel") or "")
            if (is_manual_actual or is_manual_target or is_manual_score) and "人工调整" not in source_text:
                source_text = f"{source_text}【人工调整】" if source_text else "人工调整"

            row_vals = [
                unit_name,
                "运营指标",
                ind_name,
                weight,
                target if target is not None else ("-" if ind.get("calcType") == "complaint_rank" else None),
                actual,
                *([yoy_actual if yoy_actual is not None else "-"] if include_yoy_actual else []),
                str(ind.get("unit") or ""),
                rate_str,
                proc_str,
                round(score, 2) if score is not None else None,
                source_text,
            ]
            line_cnt = max(
                1,
                _estimate_wrapped_lines(proc_str, 48),
                _estimate_wrapped_lines(source_text, 24),
            )
            ws.row_dimensions[cur_row].height = max(22, line_cnt * 15 + 6)
            for c_idx, val in enumerate(row_vals, start=1):
                cell = ws.cell(row=cur_row, column=c_idx, value=val)
                cell.font = _FONT_TD_BOLD if c_idx == score_col else (_FONT_TD_MUTED if c_idx == source_col else _FONT_TD)
                cell.border = _BORDER_ALL
                if (
                    (is_manual_target and c_idx == target_col)
                    or (is_manual_actual and c_idx == actual_col)
                    or (is_manual_score and c_idx == score_col)
                    or ((is_manual_target or is_manual_actual or is_manual_score) and c_idx == source_col)
                ):
                    cell.fill = _FILL_MANUAL
                    cell.font = _FONT_TD_MANUAL if c_idx in (target_col, actual_col, score_col) else _FONT_MANUAL_TAG
                if c_idx in (1, 2, 4, unit_col, rate_col) or (c_idx == yoy_col and not isinstance(val, (int, float))):
                    cell.alignment = _ALIGN_CENTER
                elif c_idx in (target_col, actual_col, score_col) or (c_idx == yoy_col and isinstance(val, (int, float))):
                    cell.alignment = _ALIGN_RIGHT
                else:
                    cell.alignment = _ALIGN_LEFT
                if (c_idx in (target_col, actual_col) or c_idx == yoy_col) and isinstance(val, (int, float)):
                    cell.number_format = "#,##0.0000" if ind.get("calcType") == "complaint_rank" else "#,##0.00"
                elif c_idx == score_col and isinstance(val, (int, float)):
                    cell.number_format = "0.00"

            # 记录精确坐标供 Sheet 2 矩阵表引用
            coord = f"{score_col_letter}{cur_row}"
            if "标煤" in ind_name:
                indicator_coord_map[(unit_code, "coal")] = coord
            elif ind_name == "外购热量":
                indicator_coord_map[(unit_code, "coal")] = coord
            elif ind_name == "供暖热单耗":
                indicator_coord_map[(unit_code, "heat_unit")] = coord
            elif ind_name == "厂内水耗量":
                indicator_coord_map[(unit_code, "plant_water")] = coord
            elif ind_name == "供暖电单耗":
                indicator_coord_map[(unit_code, "elec_unit")] = coord
            elif ind_name == "现货电价":
                indicator_coord_map[(unit_code, "spot_price")] = coord
            elif ind_name == "供暖水单耗":
                indicator_coord_map[(unit_code, "water_unit")] = coord
            elif ind_name == "全厂热效率":
                indicator_coord_map[(unit_code, "heat_eff")] = coord
            elif ind_name == "服务投诉率":
                indicator_coord_map[(unit_code, "complaint")] = coord
            elif ind_name == "非计划停炉停机":
                indicator_coord_map[(unit_code, "shutdown")] = coord
            elif ind_name == "停供断管率":
                indicator_coord_map[(unit_code, "pipe_cutoff")] = coord

            cur_row += 1

        # 2) 安全文明生产
        civic_ind = next(
            (i for i in (unit.get("indicators") or []) if isinstance(i, dict) and i.get("calcType") == "civic"),
            {"name": "安全文明生产", "weight": 10, "unit": "分", "targetValue": 10, "actualValue": 10, "score": 10, "calcType": "civic", "sourceLabel": "安全考核台账"},
        )
        civic_actual = _to_num(civic_ind.get("actualValue"))
        civic_yoy = _to_num(civic_ind.get("yoyActualValue")) if include_yoy_actual else None
        civic_score = _to_num(civic_ind.get("score"))
        civic_is_manual = bool(civic_ind.get("isManualActual"))
        _, civic_proc = _build_rate_and_process(civic_ind, complaint_rank_map, unit_code)
        if civic_records:
            civic_s_val = civic_score if civic_score is not None else max(0.0, 10.0 - len(civic_records))
            civic_proc = f"基准10分，安全考核台账扣减{len(civic_records)}条共{len(civic_records)}分 → {civic_s_val:.2f}分（详见《安全考核台账明细》）"
        civic_source = str(civic_ind.get("sourceLabel") or "安全考核台账")
        if civic_is_manual and "人工调整" not in civic_source:
            civic_source = f"{civic_source}【人工调整】"
        civic_vals = [
            unit_name, "管理指标", "安全文明生产", 10.0, 10.0, civic_actual,
            *([civic_yoy if civic_yoy is not None else "-"] if include_yoy_actual else []),
            "分",
            f"{civic_actual:.1f} / 10" if civic_actual is not None else "-",
            civic_proc,
            round(civic_score, 2) if civic_score is not None else None,
            civic_source,
        ]
        civic_lines = max(
            1,
            _estimate_wrapped_lines(civic_proc, 48),
            _estimate_wrapped_lines(civic_source, 24),
        )
        ws.row_dimensions[cur_row].height = max(22, civic_lines * 15 + 6)
        for c_idx, val in enumerate(civic_vals, start=1):
            cell = ws.cell(row=cur_row, column=c_idx, value=val)
            cell.font = _FONT_TD_BOLD if c_idx == score_col else (_FONT_TD_MUTED if c_idx == source_col else _FONT_TD)
            cell.border = _BORDER_ALL
            if civic_is_manual and c_idx in (actual_col, source_col):
                cell.fill = _FILL_MANUAL
                cell.font = _FONT_TD_MANUAL if c_idx == actual_col else _FONT_MANUAL_TAG
            if c_idx in (1, 2, 4, unit_col, rate_col) or (c_idx == yoy_col and not isinstance(val, (int, float))):
                cell.alignment = _ALIGN_CENTER
            elif c_idx in (target_col, actual_col, score_col) or (c_idx == yoy_col and isinstance(val, (int, float))):
                cell.alignment = _ALIGN_RIGHT
            else:
                cell.alignment = _ALIGN_LEFT
            if (c_idx in (target_col, actual_col, score_col) or c_idx == yoy_col) and isinstance(val, (int, float)):
                cell.number_format = "0.00"
        indicator_coord_map[(unit_code, "civic")] = f"{score_col_letter}{cur_row}"
        cur_row += 1

        # 3) 安全环保事故
        general_cnt = len(general_records) if general_records else (1 if unit.get("hasGeneralAccident") else 0)
        has_major = bool(unit.get("hasMajorAccident")) or len(major_records) > 0
        has_general = general_cnt > 0
        acc_score = -10.0 * general_cnt if has_general else 0.0
        acc_notes = [r["description"] for r in (general_records + major_records) if r["description"]]
        acc_note_suffix = f"（{'；'.join(acc_notes)}）" if acc_notes else ""
        if has_major and has_general:
            acc_status, acc_proc = "较大及以上+一般事故", f"一般事故{general_cnt}起扣{general_cnt * 10}分，且较大及以上事故触发一票否决（取消当月资格）{acc_note_suffix}"
        elif has_major:
            acc_status, acc_proc = "较大及以上事故", f"触发一票否决（取消当月奖金兑现资格）{acc_note_suffix}"
        elif has_general:
            acc_status, acc_proc = f"一般安全事故({general_cnt}起)" if general_cnt > 1 else "一般安全事故", f"发生一般安全事故{general_cnt}起，综合得分扣减 {general_cnt * 10:.2f} 分{acc_note_suffix}"
        else:
            acc_status, acc_proc = "无异常", "未发生安全环保事故 → 0.00分"

        acc_source = "安全考核台账" if (general_records or major_records) else "手动认定"
        acc_vals = [
            unit_name, "管理指标", "安全环保事故", "-", "-", acc_status,
            *(["-"] if include_yoy_actual else []),
            "-", "-", acc_proc, acc_score, acc_source,
        ]
        acc_lines = max(1, _estimate_wrapped_lines(acc_proc, 48))
        ws.row_dimensions[cur_row].height = max(21, acc_lines * 15 + 6)
        for c_idx, val in enumerate(acc_vals, start=1):
            cell = ws.cell(row=cur_row, column=c_idx, value=val)
            cell.font = _FONT_TD_RED if (has_major or has_general) and c_idx in (actual_col, proc_col, score_col) else (_FONT_TD_MUTED if c_idx == source_col else _FONT_TD)
            cell.border = _BORDER_ALL
            cell.alignment = _ALIGN_CENTER if (c_idx in (1, 2, 4, target_col, actual_col, unit_col, rate_col) or c_idx == yoy_col) else (_ALIGN_RIGHT if c_idx == score_col else _ALIGN_LEFT)
            if c_idx == score_col:
                cell.number_format = "0.00"
        indicator_coord_map[(unit_code, "accident")] = f"{score_col_letter}{cur_row}"
        cur_row += 1

        # 4) 红黑榜情况（红榜+5分已计入“服务投诉率”指标，黑榜触发一票否决，此处不单独计分，仅记录并提示红黑榜情况；
        #    北海热电厂、香海热电厂无供暖红黑榜考核，不写入《计算过程明细》）
        has_redblack_assessment = (
            unit_code not in ("BeiHai", "XiangHai")
            and any(
                isinstance(i, dict) and i.get("calcType") == "complaint_rank"
                for i in (unit.get("indicators") or [])
            )
        )
        if has_redblack_assessment:
            is_red = bool(unit.get("isRedListed"))
            is_black = bool(unit.get("isBlackListed"))
            if is_black and is_red:
                rb_status, rb_proc = "红榜+黑榜", "进入黑榜触发一票否决（取消当月资格）；红榜+5.00分已计入“服务投诉率”"
            elif is_black:
                rb_status, rb_proc = "黑榜", "进入投诉黑榜，一票否决取消当月兑现资格（服务投诉率仍按排名计分）"
            elif is_red:
                rb_status, rb_proc = "红榜", "进入投诉红榜（+5.00分已计入“服务投诉率”指标最终得分，此处不重复计分）"
            else:
                rb_status, rb_proc = "无", "未进入红黑榜（不涉及加分与否决）"

            rb_vals = [
                unit_name, "管理指标", "红黑榜情况", "-", "-", rb_status,
                *(["-"] if include_yoy_actual else []),
                "-", "-", rb_proc, "-", "手动认定",
            ]
            rb_lines = max(1, _estimate_wrapped_lines(rb_proc, 48))
            ws.row_dimensions[cur_row].height = max(21, rb_lines * 15 + 6)
            for c_idx, val in enumerate(rb_vals, start=1):
                cell = ws.cell(row=cur_row, column=c_idx, value=val)
                cell.font = _FONT_TD_RED if is_black and c_idx in (actual_col, proc_col) else (_FONT_TD_GREEN if is_red and c_idx in (actual_col, proc_col) else (_FONT_TD_MUTED if c_idx == source_col else _FONT_TD))
                cell.border = _BORDER_ALL
                cell.alignment = _ALIGN_CENTER if (c_idx in (1, 2, 4, target_col, actual_col, unit_col, rate_col, score_col) or c_idx == yoy_col) else _ALIGN_LEFT
            # 矩阵表第13行联动显示红黑榜状态文本（F列），不参与SUM数值求和
            indicator_coord_map[(unit_code, "redblack")] = f"F{cur_row}"
            cur_row += 1

        # 5) 单位小计行
        unit_end_row = cur_row - 1
        pending_cnt = int(unit.get("pendingCount") or 0)
        eligible = bool(unit.get("eligible", True))
        disq_reason = str(unit.get("disqualifyReason") or "")
        status_desc = (
            disq_reason if not eligible
            else (f"阶段测算（尚有{pending_cnt}项待月报出数）" if pending_cnt > 0 else "正常兑现")
        )
        ws.merge_cells(start_row=cur_row, start_column=1, end_row=cur_row, end_column=rate_col)
        ws.cell(row=cur_row, column=1, value=f"【{unit_name}】综合得分小计（基数：¥{int(unit.get('baseAmount') or 0):,}）")
        ws.cell(row=cur_row, column=proc_col, value=f"资格状态：{status_desc}")
        ws.cell(row=cur_row, column=score_col, value=f"=MAX(0, SUM({score_col_letter}{unit_start_row}:{score_col_letter}{unit_end_row}))")
        ws.cell(row=cur_row, column=source_col, value="公式汇总")
        ws.row_dimensions[cur_row].height = 22
        _style_range(
            ws, 1, cur_row, total_cols, cur_row,
            fill=_FILL_DISQUALIFIED if not eligible else _FILL_SUBTOTAL,
            font=_FONT_TD_BOLD,
            border=_BORDER_ALL,
        )
        ws.cell(row=cur_row, column=1).alignment = _ALIGN_LEFT
        ws.cell(row=cur_row, column=proc_col).alignment = _ALIGN_LEFT
        ws.cell(row=cur_row, column=score_col).alignment = _ALIGN_RIGHT
        ws.cell(row=cur_row, column=score_col).number_format = "0.00"
        ws.cell(row=cur_row, column=source_col).alignment = _ALIGN_CENTER
        subtotal_coord_map[unit_code] = f"{score_col_letter}{cur_row}"

        cur_row += 2  # 单位之间空一行，视觉更透气

    col_widths = {
        1: 14, 2: 11, 3: 18, 4: 10, target_col: 15, actual_col: 15,
        **({yoy_col: 15} if yoy_col is not None else {}),
        unit_col: 11, rate_col: 16, proc_col: 54, score_col: 12, source_col: 30,
    }
    for col_idx, width in col_widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    _configure_print_sheet(
        ws,
        fit_to_height=0,
        repeat_rows="1:4",
        footer_title=f"{month_label} 供暖期指标竞赛 · 计算过程明细",
    )

    return indicator_coord_map, subtotal_coord_map


def _build_complaint_appendix_sheet(
    wb: openpyxl.Workbook,
    month_label: str,
    complaint_rows: List[Dict[str, Any]],
    now_str: str,
) -> None:
    """独立子工作表：供热单位服务投诉率横向排名依据（适合 A4 横向单页打印）。"""
    if not complaint_rows:
        return
    ws = wb.create_sheet(title="投诉率排名依据")
    ws.views.sheetView[0].showGridLines = True

    ws.merge_cells("A1:H1")
    ws["A1"] = f"{month_label} 供热单位服务投诉率横向排名依据"
    ws["A1"].font = _FONT_TITLE
    ws["A1"].alignment = _ALIGN_CENTER
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:H2")
    ws["A2"] = f"参评范围：5 家直供管网供热单位   |   规则：投诉率升序第1名得20分，每降1名扣2分（红榜+5分，黑榜一票否决）   |   导出：{now_str}"
    ws["A2"].font = _FONT_SUBTITLE
    ws["A2"].alignment = _ALIGN_CENTER
    ws.row_dimensions[2].height = 20

    ws.merge_cells("A3:H3")
    ws["A3"] = "着色说明：浅琥珀色底纹表示“服务投诉率”实际值经过人工调整修正。"
    ws["A3"].font = _FONT_MANUAL_TAG
    ws["A3"].fill = _FILL_MANUAL
    ws["A3"].alignment = _ALIGN_CENTER
    ws.row_dimensions[3].height = 18

    c_headers = ["排名", "供热单位", "月末累计净投诉(件)", "供暖收费面积(万㎡)", "服务投诉率(件/万㎡)", "排名基础分", "红黑榜状态", "投诉最终计分"]
    ws.row_dimensions[4].height = 24
    for c_idx, h in enumerate(c_headers, start=1):
        cell = ws.cell(row=4, column=c_idx, value=h)
        cell.font = _FONT_TH
        cell.fill = _FILL_HEADER
        cell.border = _BORDER_ALL
        cell.alignment = _ALIGN_CENTER

    cur_row = 5
    for cr in complaint_rows:
        rb_text = "黑榜(否决)" if cr["isBlackListed"] else ("红榜(+5)" if cr["isRedListed"] else "无")
        c_vals = [
            cr["rank"],
            cr["name"],
            cr["complaintCount"],
            cr["heatingArea"],
            cr["actualValue"],
            cr["baseScore"],
            rb_text,
            cr["finalScore"],
        ]
        ws.row_dimensions[cur_row].height = 24
        for c_idx, val in enumerate(c_vals, start=1):
            cell = ws.cell(row=cur_row, column=c_idx, value=val)
            cell.font = _FONT_TD_BOLD if c_idx in (1, 8) else _FONT_TD
            cell.border = _BORDER_ALL
            if cr.get("isManualActual") and c_idx == 5:
                cell.fill = _FILL_MANUAL
                cell.font = _FONT_TD_MANUAL
            cell.alignment = _ALIGN_CENTER if c_idx in (1, 2, 7) else _ALIGN_RIGHT
            if c_idx == 3 and isinstance(val, (int, float)):
                cell.number_format = "#,##0"
            elif c_idx == 4 and isinstance(val, (int, float)):
                cell.number_format = "#,##0.00"
            elif c_idx == 5 and isinstance(val, (int, float)):
                cell.number_format = "0.0000"
            elif c_idx in (6, 8) and isinstance(val, (int, float)):
                cell.number_format = "0.00"
        cur_row += 1

    col_widths = {1: 9, 2: 16, 3: 20, 4: 20, 5: 20, 6: 14, 7: 16, 8: 15}
    for col_idx, width in col_widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    _configure_print_sheet(
        ws,
        fit_to_height=1,
        repeat_rows="1:4",
        footer_title=f"{month_label} 供暖期指标竞赛 · 投诉率排名依据",
    )


def _build_extra_rewards_appendix_sheet(
    wb: openpyxl.Workbook,
    month_label: str,
    units_data: List[Dict[str, Any]],
    custom_extra_items: Optional[List[Dict[str, Any]]],
    now_str: str,
) -> None:
    """独立子工作表：各单位额外嘉奖项目及金额明细（区分待批准/已批准/未批准状态与动态行高自适应打印）。"""
    extra_rows: List[Tuple[str, str, float, str, str, str]] = []
    for unit_code in STANDARD_UNIT_ORDER:
        unit_obj = next((u for u in units_data if str(u.get("code") or "") == unit_code), None)
        if not unit_obj:
            continue
        u_name = str(unit_obj.get("name") or unit_code)
        _, items = _get_unit_extra_rewards(unit_obj)
        for item in items:
            extra_rows.append(
                (u_name, item["title"], item["amount"], item.get("reason") or "", item["remark"], _resolve_extra_reward_status(item))
            )
    for c_item in custom_extra_items or []:
        extra_rows.append(
            (c_item["unitName"], c_item["title"], c_item["amount"], c_item.get("reason") or "", c_item["remark"], _resolve_extra_reward_status(c_item))
        )

    if not extra_rows:
        return

    ws = wb.create_sheet(title="额外嘉奖明细")
    ws.views.sheetView[0].showGridLines = True

    ws.merge_cells("A1:G1")
    ws["A1"] = f"{month_label} 各单位额外嘉奖项目及金额明细表"
    ws["A1"].font = _FONT_BLACK_TITLE
    ws["A1"].alignment = _ALIGN_CENTER
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:G2")
    ws["A2"] = f"口径说明：保留全部申报记录；待批准与已批准项计入总额供讨论，未批准项核定金额计 0 元（不计入兑现汇总）   |   导出：{now_str}"
    ws["A2"].font = _FONT_BLACK
    ws["A2"].alignment = _ALIGN_CENTER
    ws.row_dimensions[2].height = 20

    e_headers = ["序号", "参评单位", "嘉奖项目名称", "核定金额(元)", "审批状态", "嘉奖申请理由及内容", "备注 / 认定依据"]
    ws.row_dimensions[4].height = 24
    for c_idx, h in enumerate(e_headers, start=1):
        cell = ws.cell(row=4, column=c_idx, value=h)
        cell.font = _FONT_TH
        cell.fill = _FILL_HEADER
        cell.border = _BORDER_ALL
        cell.alignment = _ALIGN_CENTER

    cur_row = 5
    extra_start_row = cur_row
    approved_extra_count = 0
    pending_extra_count = 0
    rejected_extra_count = 0
    for idx_e, (u_name, title, amt, reason, remark, approval_status) in enumerate(extra_rows, start=1):
        if approval_status == "approved":
            approved_extra_count += 1
            disp_title = title
            disp_amt = _normalize_excel_money(amt)
            status_str = "已批准"
            disp_remark = remark or "-"
        elif approval_status == "pending":
            pending_extra_count += 1
            disp_title = title
            disp_amt = _normalize_excel_money(amt)
            status_str = "待批准"
            disp_remark = remark or "-"
        else:
            rejected_extra_count += 1
            amt_txt = f"{amt:,.0f}" if amt == int(amt) else f"{amt:,.2f}"
            disp_title = f"【未批准】{title}"
            disp_amt = 0
            status_str = "未批准"
            disp_remark = f"未批准（原申报 ¥{amt_txt}）" + (f" · {remark}" if remark else "")

        max_lines = max(
            _estimate_wrapped_lines(disp_title, 22),
            _estimate_wrapped_lines(reason, 56),
            _estimate_wrapped_lines(disp_remark, 22),
        )
        ws.row_dimensions[cur_row].height = max(24, max_lines * 16 + 8)
        row_vals = [idx_e, u_name, disp_title, disp_amt, status_str, reason or "-", disp_remark]
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=cur_row, column=c_idx, value=val)
            cell.font = _FONT_BLACK_BOLD if c_idx == 4 else _FONT_BLACK
            cell.border = _BORDER_ALL
            if c_idx in (1, 2, 5):
                cell.alignment = _ALIGN_CENTER
            elif c_idx == 4:
                cell.alignment = _ALIGN_RIGHT
                cell.number_format = "#,##0" if disp_amt == int(disp_amt) else "#,##0.00"
            else:
                cell.alignment = _ALIGN_LEFT
        cur_row += 1

    extra_end_row = cur_row - 1
    ws.row_dimensions[cur_row].height = 24
    ws.merge_cells(start_row=cur_row, start_column=1, end_row=cur_row, end_column=3)
    ws.merge_cells(start_row=cur_row, start_column=5, end_row=cur_row, end_column=7)
    ws.cell(row=cur_row, column=1, value="核定额外嘉奖合计")
    ws.cell(row=cur_row, column=4, value=f"=SUM(D{extra_start_row}:D{extra_end_row})")
    status_parts: List[str] = []
    if approved_extra_count > 0:
        status_parts.append(f"已批准 {approved_extra_count} 项")
    if pending_extra_count > 0:
        status_parts.append(f"待批准 {pending_extra_count} 项（计入总额）")
    if rejected_extra_count > 0:
        status_parts.append(f"未批准 {rejected_extra_count} 项（不计入）")
    summary_label = (
        f"共申报 {len(extra_rows)} 项：" + "、".join(status_parts)
        if (pending_extra_count > 0 or rejected_extra_count > 0)
        else f"共 {len(extra_rows)} 项额外嘉奖"
    )
    ws.cell(row=cur_row, column=5, value=summary_label)
    _style_range(ws, 1, cur_row, 7, cur_row, font=_FONT_BLACK_BOLD, fill=_FILL_SUBTOTAL, border=_BORDER_ALL)
    ws.cell(row=cur_row, column=1).alignment = _ALIGN_CENTER
    ws.cell(row=cur_row, column=4).alignment = _ALIGN_RIGHT
    ws.cell(row=cur_row, column=4).number_format = "#,##0"
    ws.cell(row=cur_row, column=5).alignment = _ALIGN_LEFT

    col_widths = {1: 7, 2: 15, 3: 24, 4: 14, 5: 11, 6: 58, 7: 24}
    for col_idx, width in col_widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    _configure_print_sheet(
        ws,
        fit_to_height=0,
        repeat_rows="1:4",
        footer_title=f"{month_label} 供暖期指标竞赛 · 额外嘉奖明细",
    )


def _build_safety_appendix_sheet(
    wb: openpyxl.Workbook,
    month_label: str,
    units_data: List[Dict[str, Any]],
    now_str: str,
) -> None:
    """独立子工作表：各单位安全考核台账明细（非停 / 安全文明生产 / 安全环保事故）。"""
    safety_cat_meta = {
        "shutdown": ("非计划停炉停机", "-5分/次"),
        "civic": ("安全文明生产", "-1分/条"),
        "general_accident": ("一般安全环保事故", "-10分/起"),
        "major_accident": ("较大及以上事故", "一票否决"),
    }
    safety_rows: List[Tuple[str, str, str, str]] = []
    for unit_code in STANDARD_UNIT_ORDER:
        unit_obj = next((u for u in units_data if str(u.get("code") or "") == unit_code), None)
        if not unit_obj:
            continue
        u_name = str(unit_obj.get("name") or unit_code)
        for s_item in _get_unit_safety_records(unit_obj):
            cat_label, impact_label = safety_cat_meta.get(s_item["category"], ("安全文明生产", "-1分/条"))
            safety_rows.append((u_name, cat_label, impact_label, s_item["description"] or "-"))

    if not safety_rows:
        return

    ws = wb.create_sheet(title="安全考核台账明细")
    ws.views.sheetView[0].showGridLines = True

    ws.merge_cells("A1:E1")
    ws["A1"] = f"{month_label} 各单位安全考核台账明细表"
    ws["A1"].font = _FONT_TITLE
    ws["A1"].alignment = _ALIGN_CENTER
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:E2")
    ws["A2"] = f"统计范畴：非计划停炉停机 / 安全文明生产 / 安全环保事故   |   导出：{now_str}"
    ws["A2"].font = _FONT_SUBTITLE
    ws["A2"].alignment = _ALIGN_CENTER
    ws.row_dimensions[2].height = 20

    s_headers = ["序号", "参评单位", "考核分类", "扣分 / 影响", "情况说明 / 问题描述"]
    ws.row_dimensions[4].height = 24
    for c_idx, h in enumerate(s_headers, start=1):
        cell = ws.cell(row=4, column=c_idx, value=h)
        cell.font = _FONT_TH
        cell.fill = _FILL_HEADER
        cell.border = _BORDER_ALL
        cell.alignment = _ALIGN_CENTER

    cur_row = 5
    for idx_s, (u_name, cat_label, impact_label, desc_text) in enumerate(safety_rows, start=1):
        line_cnt = max(1, _estimate_wrapped_lines(desc_text, 64))
        ws.row_dimensions[cur_row].height = max(22, line_cnt * 16 + 6)
        row_vals = [idx_s, u_name, cat_label, impact_label, desc_text]
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=cur_row, column=c_idx, value=val)
            cell.font = _FONT_TD_RED if (impact_label == "一票否决" and c_idx == 4) else _FONT_TD
            cell.border = _BORDER_ALL
            cell.alignment = _ALIGN_CENTER if c_idx <= 4 else _ALIGN_LEFT
        cur_row += 1

    col_widths = {1: 8, 2: 15, 3: 18, 4: 15, 5: 68}
    for col_idx, width in col_widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    _configure_print_sheet(
        ws,
        fit_to_height=0,
        repeat_rows="1:4",
        footer_title=f"{month_label} 供暖期指标竞赛 · 安全考核台账明细",
    )


def _build_matrix_sheet(
    wb: openpyxl.Workbook,
    month_label: str,
    indicator_coord_map: Dict[Tuple[str, str], str],
) -> Dict[str, str]:
    """
    构建 Sheet 2《指标得分矩阵》，完全参照《考评意见报告》内嵌表格样式：
    - 灰底双行表头，7 家单位横向并列（项目 | 分值）；
    - 运营指标 6 行，供热公司第 1~2 行为主城区耗标煤总量+供暖热单耗，其余 6 家前 2 行纵向合并；
    - 管理指标：5 家供热单位为 3 行（安全文明生产、安全环保事故、红黑榜情况）；北海、香海热电厂无红黑榜考核，第 12~13 行纵向合并展示安全环保事故；
    - 合计行使用 =MAX(0, SUM(...)) 自动合计。
    返回 {unit_code: "C14"} 供 Sheet 1 引用。
    """
    ws = wb.create_sheet(title="指标得分矩阵", index=0)
    ws.views.sheetView[0].showGridLines = True

    ws.merge_cells("A1:O1")
    ws["A1"] = f"{month_label} 各单位指标得分分布表"
    ws["A1"].font = _FONT_TITLE
    ws["A1"].alignment = _ALIGN_CENTER
    ws.row_dimensions[1].height = 28

    unit_headers = [
        ("BeiHai", "北海热电厂"),
        ("XiangHai", "香海热电厂"),
        ("GongRe", "供热公司"),
        ("JinZhou", "金州热电"),
        ("BeiFang", "北方热电"),
        ("JinPu", "金普公司"),
        ("ZhuangHe", "庄河环海"),
    ]

    # 表头第 3~4 行
    ws.merge_cells("A3:A4")
    ws["A3"] = "类别"
    ws.row_dimensions[3].height = 22
    ws.row_dimensions[4].height = 20

    for idx, (_, u_name) in enumerate(unit_headers):
        p_col = 2 + idx * 2
        s_col = p_col + 1
        ws.merge_cells(start_row=3, start_column=p_col, end_row=3, end_column=s_col)
        ws.cell(row=3, column=p_col, value=u_name)
        ws.cell(row=4, column=p_col, value="项目")
        ws.cell(row=4, column=s_col, value="分值")

    _style_range(ws, 1, 3, 15, 4, font=_FONT_TH, fill=_FILL_HEADER, border=_BORDER_ALL, alignment=_ALIGN_CENTER)

    # 类别列纵向合并：运营指标 (5~10)、管理指标 (11~13)
    ws.merge_cells("A5:A10")
    ws["A5"] = "运\n营\n指\n标"
    ws.merge_cells("A11:A13")
    ws["A11"] = "管\n理\n指\n标"
    ws["A14"] = "合计"

    def _ref_formula(u_code: str, item_key: str) -> str:
        coord = indicator_coord_map.get((u_code, item_key))
        if not coord:
            return "-"
        return f"=IF('计算过程明细'!{coord}=\"\", \"-\", '计算过程明细'!{coord})"

    # 每行高度
    for r in range(5, 15):
        ws.row_dimensions[r].height = 23

    # 各单位在矩阵中的槽位定义
    # 行 5~6：供热公司两项拆分；其他 6 家纵向合并 5~6 行
    unit_slots: Dict[str, List[Tuple[int, int, str, str]]] = {
        "BeiHai": [
            (5, 6, "耗标煤总量", "coal"),
            (7, 7, "厂内水耗量", "plant_water"),
            (8, 8, "现货电价", "spot_price"),
            (9, 9, "全厂热效率", "heat_eff"),
            (10, 10, "非计划停炉停机", "shutdown"),
        ],
        "XiangHai": [
            (5, 6, "耗标煤总量", "coal"),
            (7, 7, "厂内水耗量", "plant_water"),
            (8, 8, "现货电价", "spot_price"),
            (9, 9, "全厂热效率", "heat_eff"),
            (10, 10, "非计划停炉停机", "shutdown"),
        ],
        "GongRe": [
            (5, 5, "主城区耗标煤总量", "coal"),
            (6, 6, "供暖热单耗", "heat_unit"),
            (7, 7, "供暖电单耗", "elec_unit"),
            (8, 8, "供暖水单耗", "water_unit"),
            (9, 9, "服务投诉率", "complaint"),
            (10, 10, "停供断管率", "pipe_cutoff"),
        ],
        "JinZhou": [
            (5, 6, "耗标煤总量", "coal"),
            (7, 7, "供暖电单耗", "elec_unit"),
            (8, 8, "供暖水单耗", "water_unit"),
            (9, 9, "服务投诉率", "complaint"),
            (10, 10, "停供断管率", "pipe_cutoff"),
        ],
        "BeiFang": [
            (5, 6, "耗标煤总量", "coal"),
            (7, 7, "供暖电单耗", "elec_unit"),
            (8, 8, "供暖水单耗", "water_unit"),
            (9, 9, "服务投诉率", "complaint"),
            (10, 10, "停供断管率", "pipe_cutoff"),
        ],
        "JinPu": [
            (5, 6, "耗标煤总量", "coal"),
            (7, 7, "供暖电单耗", "elec_unit"),
            (8, 8, "供暖水单耗", "water_unit"),
            (9, 9, "服务投诉率", "complaint"),
            (10, 10, "停供断管率", "pipe_cutoff"),
        ],
        "ZhuangHe": [
            (5, 6, "外购热量", "coal"),
            (7, 7, "供暖电单耗", "elec_unit"),
            (8, 8, "供暖水单耗", "water_unit"),
            (9, 9, "服务投诉率", "complaint"),
            (10, 10, "停供断管率", "pipe_cutoff"),
        ],
    }

    matrix_total_coord: Dict[str, str] = {}
    for idx, (u_code, _) in enumerate(unit_headers):
        p_col = 2 + idx * 2
        s_col = p_col + 1
        s_letter = get_column_letter(s_col)

        if u_code in ("BeiHai", "XiangHai"):
            mgmt_slots = [
                (11, 11, "安全文明生产", "civic"),
                (12, 13, "安全环保事故", "accident"),
            ]
        else:
            mgmt_slots = [
                (11, 11, "安全文明生产", "civic"),
                (12, 12, "安全环保事故", "accident"),
                (13, 13, "红黑榜情况", "redblack"),
            ]
        slots = list(unit_slots[u_code]) + mgmt_slots

        for r_start, r_end, label, item_key in slots:
            if r_end > r_start:
                ws.merge_cells(start_row=r_start, start_column=p_col, end_row=r_end, end_column=p_col)
                ws.merge_cells(start_row=r_start, start_column=s_col, end_row=r_end, end_column=s_col)
            ws.cell(row=r_start, column=p_col, value=label)
            score_cell = ws.cell(row=r_start, column=s_col, value=_ref_formula(u_code, item_key))
            if item_key != "redblack":
                score_cell.number_format = "0.00"

        # 合计行
        total_cell = ws.cell(row=14, column=s_col, value=f"=MAX(0, SUM({s_letter}5:{s_letter}13))")
        total_cell.number_format = "0.00"
        matrix_total_coord[u_code] = f"{s_letter}14"

    _style_range(ws, 1, 5, 15, 14, font=_FONT_TD, border=_BORDER_ALL, alignment=_ALIGN_CENTER)
    ws["A5"].font = _FONT_TH
    ws["A11"].font = _FONT_TH
    _style_range(ws, 1, 14, 15, 14, font=_FONT_TD_BOLD, fill=_FILL_SUBTOTAL, border=_BORDER_ALL, alignment=_ALIGN_CENTER)

    # 列宽
    ws.column_dimensions["A"].width = 7
    for idx in range(7):
        ws.column_dimensions[get_column_letter(2 + idx * 2)].width = 13.5
        ws.column_dimensions[get_column_letter(3 + idx * 2)].width = 8.5

    _configure_print_sheet(
        ws,
        fit_to_height=1,
        footer_title=f"{month_label} 供暖期指标竞赛 · 指标得分矩阵",
    )

    return matrix_total_coord


def _build_summary_sheet(
    wb: openpyxl.Workbook,
    month_label: str,
    status_note: str,
    units_data: List[Dict[str, Any]],
    matrix_total_coord: Dict[str, str],
    now_str: str,
    custom_extra_items: Optional[List[Dict[str, Any]]] = None,
) -> None:
    """
    构建 Sheet 1《考评兑现汇总》，完全参照《考评意见报告》正文兑现表样式：
    名次 | 单位 | 基数 | 指标结果 | 竞赛指标奖励金额 | 其他嘉奖 | 奖励合计 | 资格状态(内部核查)
    """
    ws = wb.create_sheet(title="考评兑现汇总", index=0)
    ws.views.sheetView[0].showGridLines = True

    ws.merge_cells("A1:H1")
    ws["A1"] = f"{month_label} 指标竞赛活动考评兑现汇总表"
    ws["A1"].font = _FONT_TITLE
    ws["A1"].alignment = _ALIGN_CENTER
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:H2")
    ws["A2"] = f"状态：{status_note or '在线测算'}   |   绩效发放规则：基数×指标结果%，按5元倍数取整   |   导出：{now_str}"
    ws["A2"].font = _FONT_SUBTITLE
    ws["A2"].alignment = _ALIGN_CENTER
    ws.row_dimensions[2].height = 20

    headers = ["名次", "单位", "基数", "指标结果", "竞赛指标奖励金额", "其他嘉奖", "奖励合计", "资格状态（核查参考）"]
    ws.row_dimensions[4].height = 24
    for col_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=4, column=col_idx, value=h)
        cell.font = _FONT_TH
        cell.fill = _FILL_HEADER if col_idx <= 7 else _FILL_SUBHEADER
        cell.border = _BORDER_ALL
        cell.alignment = _ALIGN_CENTER

    # 按当前综合得分降序排列
    sorted_units = sorted(units_data, key=lambda u: float(u.get("score") or 0.0), reverse=True)
    disq_count = 0
    extra_summary_notes: List[str] = []
    for idx, unit in enumerate(sorted_units, start=1):
        row_num = 4 + idx
        u_code = str(unit.get("code") or "")
        u_name = str(unit.get("name") or u_code)
        base_amt = int(unit.get("baseAmount") or 0)
        pending_cnt = int(unit.get("pendingCount") or 0)
        eligible = bool(unit.get("eligible", True))
        disq_reason = str(unit.get("disqualifyReason") or "取消资格")
        extra_total, extra_items = _get_unit_extra_rewards(unit)
        counted_items = [it for it in extra_items if it.get("approved", True)]
        if counted_items:
            desc_parts = [
                f"{'【待批准】' if it.get('approvalStatus') == 'pending' else ''}{it['title']} ¥{it['amount']:,.0f}"
                if it["amount"] == int(it["amount"])
                else f"{'【待批准】' if it.get('approvalStatus') == 'pending' else ''}{it['title']} ¥{it['amount']:,.2f}"
                for it in counted_items
            ]
            extra_summary_notes.append(f"{u_name}（{'、'.join(desc_parts)}）")
        elif extra_total != 0:
            extra_summary_notes.append(f"{u_name}（¥{extra_total:,.0f}）")

        if not eligible:
            disq_count += 1
            status_text = disq_reason
        elif pending_cnt > 0:
            status_text = f"阶段测算（尚有{pending_cnt}项待月报）"
        else:
            status_text = "正常兑现"

        m_coord = matrix_total_coord.get(u_code)
        score_formula = f"='指标得分矩阵'!{m_coord}" if m_coord else float(unit.get("score") or 0.0)
        # 仅当资格状态含“取消/否决/淘汰”时归零；其余按基数×指标结果%并按5元倍数取整
        reward_formula = (
            f'=IF(ISNUMBER(SEARCH("取消",H{row_num}))+ISNUMBER(SEARCH("否决",H{row_num}))+ISNUMBER(SEARCH("淘汰",H{row_num}))>0,'
            f' 0, ROUND((C{row_num}*D{row_num}/100)/5, 0)*5)'
        )
        total_formula = f"=E{row_num}+F{row_num}"
        extra_cell_val = _normalize_excel_money(extra_total) if extra_total != 0 else 0

        vals = [idx, u_name, base_amt, score_formula, reward_formula, extra_cell_val, total_formula, status_text]
        ws.row_dimensions[row_num].height = 23
        for c_idx, val in enumerate(vals, start=1):
            cell = ws.cell(row=row_num, column=c_idx, value=val)
            cell.border = _BORDER_ALL
            cell.font = (
                _FONT_TD_RED
                if (not eligible and (c_idx in (5, 8) or (c_idx == 7 and extra_total == 0)))
                else (_FONT_TD_BOLD if c_idx in (4, 7) else _FONT_TD)
            )
            if not eligible:
                cell.fill = _FILL_DISQUALIFIED
            cell.alignment = _ALIGN_CENTER if c_idx in (1, 2, 8) else _ALIGN_RIGHT
            if c_idx in (3, 5, 6, 7):
                cell.number_format = "#,##0.00" if (c_idx == 6 and isinstance(val, float)) else "#,##0"
            elif c_idx == 4:
                cell.number_format = "0.00"

    # 按自定义单位名称归并其他单位已批准额外嘉奖
    custom_unit_groups: List[Tuple[str, float, List[Dict[str, Any]]]] = []
    group_map: Dict[str, int] = {}
    for c_item in custom_extra_items or []:
        if not c_item.get("approved", True):
            continue
        u_name = c_item["unitName"]
        if u_name not in group_map:
            group_map[u_name] = len(custom_unit_groups)
            custom_unit_groups.append((u_name, 0.0, []))
        g_idx = group_map[u_name]
        old_name, old_total, old_items = custom_unit_groups[g_idx]
        old_items.append(c_item)
        custom_unit_groups[g_idx] = (old_name, old_total + c_item["amount"], old_items)

    cur_summary_row = 5 + len(sorted_units)
    for u_name, c_total, c_items in custom_unit_groups:
        row_num = cur_summary_row
        desc_parts = [
            f"{'【待批准】' if it.get('approvalStatus') == 'pending' else ''}{it['title']} ¥{it['amount']:,.0f}"
            if it["amount"] == int(it["amount"])
            else f"{'【待批准】' if it.get('approvalStatus') == 'pending' else ''}{it['title']} ¥{it['amount']:,.2f}"
            for it in c_items
        ]
        extra_summary_notes.append(f"{u_name}（{'、'.join(desc_parts)}）")
        extra_cell_val = _normalize_excel_money(c_total) if c_total != 0 else 0
        c_vals = ["-", u_name, 0, "-", 0, extra_cell_val, f"=E{row_num}+F{row_num}", "非竞赛单位（仅额外嘉奖）"]
        ws.row_dimensions[row_num].height = 23
        for c_idx, val in enumerate(c_vals, start=1):
            cell = ws.cell(row=row_num, column=c_idx, value=val)
            cell.border = _BORDER_ALL
            cell.font = _FONT_TD_BOLD if c_idx == 7 else (_FONT_TD_MUTED if c_idx == 8 else _FONT_TD)
            cell.alignment = _ALIGN_CENTER if c_idx in (1, 2, 4, 8) else _ALIGN_RIGHT
            if c_idx in (3, 5, 6, 7):
                cell.number_format = "#,##0.00" if (c_idx == 6 and isinstance(val, float)) else "#,##0"
        cur_summary_row += 1

    # 合计行
    sum_row = cur_summary_row
    ws.row_dimensions[sum_row].height = 24
    sum_vals = [
        "",
        "合计",
        f"=SUM(C5:C{sum_row - 1})",
        "",
        f"=SUM(E5:E{sum_row - 1})",
        f"=SUM(F5:F{sum_row - 1})",
        f"=SUM(G5:G{sum_row - 1})",
        f"合格 {len(sorted_units) - disq_count} 家 / 否决 {disq_count} 家" if disq_count > 0 else "全员合格",
    ]
    for c_idx, val in enumerate(sum_vals, start=1):
        cell = ws.cell(row=sum_row, column=c_idx, value=val)
        cell.font = _FONT_TD_BOLD
        cell.fill = _FILL_SUBTOTAL
        cell.border = _BORDER_ALL
        cell.alignment = _ALIGN_CENTER if c_idx in (1, 2, 8) else _ALIGN_RIGHT
        if c_idx in (3, 5, 6, 7):
            cell.number_format = "#,##0"

    # 备注说明
    notes_list: List[str] = [
        "竞赛指标奖励金额 = ROUND((基数 × 指标结果%)/5, 0) × 5；其余嘉奖已同步页面“额外嘉奖”填报值（也可在 F 列微调），奖励合计自动联动更新。",
    ]
    if extra_summary_notes:
        notes_list.append(f"本期额外嘉奖项目：{'；'.join(extra_summary_notes)}（详见《额外嘉奖明细》）。")

    for n_idx, note_body in enumerate(notes_list, start=1):
        r_note = sum_row + 1 + n_idx
        prefix = "注：1. " if n_idx == 1 else f"{n_idx}. "
        full_note = f"{prefix}{note_body}"
        ws.merge_cells(start_row=r_note, start_column=1, end_row=r_note, end_column=8)
        ws.cell(row=r_note, column=1, value=full_note)
        ws.cell(row=r_note, column=1).font = _FONT_TD_MUTED
        ws.cell(row=r_note, column=1).alignment = _ALIGN_LEFT
        ws.row_dimensions[r_note].height = max(18, _estimate_wrapped_lines(full_note, 105) * 15)

    col_widths = {1: 8, 2: 15, 3: 13, 4: 13, 5: 19, 6: 13, 7: 14, 8: 28}
    for col_idx, width in col_widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    _configure_print_sheet(
        ws,
        fit_to_height=1,
        footer_title=f"{month_label} 供暖期指标竞赛 · 考评兑现汇总",
    )


def generate_competition_excel(payload: Dict[str, Any]) -> Tuple[bytes, str]:
    """
    生成供暖期指标竞赛多工作表 Excel 工作簿字节流及建议文件名。
    """
    month = str(payload.get("month") or "").strip()
    month_label = str(payload.get("month_label") or month or "当期").strip()
    status_note = str(payload.get("status_note") or "").strip()
    units_data = payload.get("units_data") or []
    if not isinstance(units_data, list) or len(units_data) == 0:
        raise ValueError("缺少有效的参评单位测算数据，无法导出报表")
    custom_extra_items = _get_custom_extra_rewards(payload.get("custom_extra_rewards"))
    include_yoy_actual = bool(payload.get("include_yoy_actual"))

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    wb = openpyxl.Workbook()
    # 移除默认的空白 Sheet，后面按序生成各正式工作表与独立附件子工作表
    wb.remove(wb.active)

    complaint_rows = _build_complaint_ranking(units_data)

    # 先构建《计算过程明细》拿到精确单元格坐标，再追加各独立附件子表，最后把《指标得分矩阵》《考评兑现汇总》插到最前面
    indicator_coord_map, _ = _build_detail_sheet(
        wb=wb,
        month_label=month_label,
        status_note=status_note,
        units_data=units_data,
        complaint_rows=complaint_rows,
        now_str=now_str,
        custom_extra_items=custom_extra_items,
        include_yoy_actual=include_yoy_actual,
    )
    _build_complaint_appendix_sheet(
        wb=wb,
        month_label=month_label,
        complaint_rows=complaint_rows,
        now_str=now_str,
    )
    _build_extra_rewards_appendix_sheet(
        wb=wb,
        month_label=month_label,
        units_data=units_data,
        custom_extra_items=custom_extra_items,
        now_str=now_str,
    )
    _build_safety_appendix_sheet(
        wb=wb,
        month_label=month_label,
        units_data=units_data,
        now_str=now_str,
    )
    matrix_total_coord = _build_matrix_sheet(
        wb=wb,
        month_label=month_label,
        indicator_coord_map=indicator_coord_map,
    )
    _build_summary_sheet(
        wb=wb,
        month_label=month_label,
        status_note=status_note,
        units_data=units_data,
        matrix_total_coord=matrix_total_coord,
        now_str=now_str,
        custom_extra_items=custom_extra_items,
    )

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    safe_month = month.replace("/", "-") if month else datetime.now().strftime("%Y-%m")
    filename = f"供暖期指标竞赛考评表_{safe_month}.xlsx"
    return buf.getvalue(), filename
