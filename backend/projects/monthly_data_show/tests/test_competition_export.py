# -*- coding: utf-8 -*-
"""
供暖期指标竞赛 3-Sheet Excel 导出服务单元测试。
"""

import io
import unittest

import openpyxl

from backend.projects.monthly_data_show.api.workspace import (
    ExportCompetitionExcelRequest,
    post_competition_export_excel,
)
from backend.projects.monthly_data_show.services.competition_export_service import (
    generate_competition_excel,
)


def _sample_complete_units():
    """构造完整的 7 家参评单位测试数据（含红榜、一般事故、黑榜否决情形）。"""
    return [
        {
            "code": "BeiHai",
            "name": "北海热电厂",
            "type": "热电厂",
            "baseAmount": 70000,
            "score": 100.38,
            "pendingCount": 0,
            "eligible": True,
            "disqualifyReason": "",
            "isBlackListed": False,
            "isRedListed": False,
            "hasMajorAccident": False,
            "hasGeneralAccident": False,
            "indicators": [
                {"name": "耗标煤总量", "weight": 30, "unit": "吨", "hasTarget": True, "targetValue": 52000, "actualValue": 51000, "score": 30.58, "calcType": "energy_saving", "sourceLabel": "月报表"},
                {"name": "厂内水耗量", "weight": 10, "unit": "吨", "hasTarget": True, "targetValue": 48000, "actualValue": 47000, "score": 10.21, "calcType": "consumption", "sourceLabel": "月报表"},
                {"name": "现货电价", "weight": 20, "unit": "元/MWh", "hasTarget": True, "targetValue": 234.63, "actualValue": 250.10, "score": 22.20, "calcType": "spot_price", "sourceLabel": "电力现货市场"},
                {"name": "全厂热效率", "weight": 20, "unit": "%", "hasTarget": True, "targetValue": 78.5, "actualValue": 78.0, "score": 18.73, "calcType": "efficiency", "sourceLabel": "月报表"},
                {"name": "非计划停炉停机", "weight": 10, "unit": "次", "hasTarget": False, "targetValue": 0, "actualValue": 0, "score": 10.0, "calcType": "shutdown", "sourceLabel": "手动填报"},
                None,
                {"name": "安全文明生产", "weight": 10, "unit": "分", "hasTarget": False, "targetValue": 10, "actualValue": 8.66, "score": 8.66, "calcType": "civic", "sourceLabel": "检查评定"},
            ],
        },
        {
            "code": "XiangHai",
            "name": "香海热电厂",
            "type": "热电厂",
            "baseAmount": 50000,
            "score": 96.50,
            "pendingCount": 0,
            "eligible": True,
            "disqualifyReason": "",
            "isBlackListed": False,
            "isRedListed": False,
            "hasMajorAccident": False,
            "hasGeneralAccident": False,
            "indicators": [
                {"name": "耗标煤总量", "weight": 30, "unit": "吨", "hasTarget": True, "targetValue": 40000, "actualValue": 39500, "score": 30.38, "calcType": "energy_saving", "sourceLabel": "月报表"},
                {"name": "厂内水耗量", "weight": 10, "unit": "吨", "hasTarget": True, "targetValue": 36000, "actualValue": 36500, "score": 9.86, "calcType": "consumption", "sourceLabel": "月报表"},
                {"name": "现货电价", "weight": 20, "unit": "元/MWh", "hasTarget": True, "targetValue": 234.63, "actualValue": 234.63, "score": 20.0, "calcType": "spot_price", "sourceLabel": "电力现货市场"},
                {"name": "全厂热效率", "weight": 20, "unit": "%", "hasTarget": True, "targetValue": 77.0, "actualValue": 75.5, "score": 16.10, "calcType": "efficiency", "sourceLabel": "月报表"},
                {"name": "非计划停炉停机", "weight": 10, "unit": "次", "hasTarget": False, "targetValue": 0, "actualValue": 0, "score": 10.0, "calcType": "shutdown", "sourceLabel": "手动填报"},
                None,
                {"name": "安全文明生产", "weight": 10, "unit": "分", "hasTarget": False, "targetValue": 10, "actualValue": 10.0, "score": 10.0, "calcType": "civic", "sourceLabel": "检查评定"},
            ],
        },
        {
            "code": "GongRe",
            "name": "供热公司",
            "type": "供热管网",
            "baseAmount": 60000,
            "score": 102.10,
            "pendingCount": 0,
            "eligible": True,
            "disqualifyReason": "",
            "isBlackListed": False,
            "isRedListed": True,
            "hasMajorAccident": False,
            "hasGeneralAccident": False,
            "indicators": [
                {"name": "主城区耗标煤总量", "weight": 20, "unit": "吨", "hasTarget": True, "targetValue": 110000, "actualValue": 108000, "score": 20.18, "calcType": "energy_saving_half", "sourceLabel": "月报表"},
                {"name": "供暖热单耗", "weight": 10, "unit": "GJ/万㎡", "hasTarget": True, "targetValue": 1800, "actualValue": 1750, "score": 10.28, "calcType": "consumption", "sourceLabel": "月报表"},
                {"name": "供暖电单耗", "weight": 15, "unit": "kWh/万㎡", "hasTarget": True, "targetValue": 3200, "actualValue": 3100, "score": 15.47, "calcType": "consumption", "sourceLabel": "月报表"},
                {"name": "供暖水单耗", "weight": 15, "unit": "t/万㎡", "hasTarget": True, "targetValue": 650, "actualValue": 640, "score": 15.23, "calcType": "consumption", "sourceLabel": "月报表"},
                {"name": "服务投诉率", "weight": 20, "unit": "件/万㎡", "hasTarget": False, "targetValue": 0, "actualValue": 0.082, "score": 20.0, "calcType": "complaint_rank", "complaintCount": 120, "heatingArea": 14634.15, "sourceLabel": "日报表"},
                {"name": "停供断管率", "weight": 10, "unit": "%", "hasTarget": True, "targetValue": 100, "actualValue": 100, "score": 10.0, "calcType": "pipe_cutoff", "sourceLabel": "手动填报"},
                {"name": "安全文明生产", "weight": 10, "unit": "分", "hasTarget": False, "targetValue": 10, "actualValue": 10.0, "score": 10.0, "calcType": "civic", "sourceLabel": "检查评定"},
            ],
        },
        {
            "code": "JinZhou",
            "name": "金州热电",
            "type": "热电分公司",
            "baseAmount": 50000,
            "score": 91.20,
            "pendingCount": 0,
            "eligible": True,
            "disqualifyReason": "",
            "isBlackListed": False,
            "isRedListed": False,
            "hasMajorAccident": False,
            "hasGeneralAccident": True,
            "indicators": [
                {"name": "耗标煤总量", "weight": 30, "unit": "吨", "hasTarget": True, "targetValue": 28000, "actualValue": 27500, "score": 30.54, "calcType": "energy_saving", "sourceLabel": "月报表"},
                {"name": "供暖电单耗", "weight": 15, "unit": "kWh/万㎡", "hasTarget": True, "targetValue": 3100, "actualValue": 3050, "score": 15.24, "calcType": "consumption", "sourceLabel": "月报表"},
                {"name": "供暖水单耗", "weight": 15, "unit": "t/万㎡", "hasTarget": True, "targetValue": 600, "actualValue": 590, "score": 15.25, "calcType": "consumption", "sourceLabel": "月报表"},
                {"name": "服务投诉率", "weight": 20, "unit": "件/万㎡", "hasTarget": False, "targetValue": 0, "actualValue": 0.105, "score": 18.0, "calcType": "complaint_rank", "complaintCount": 42, "heatingArea": 4000.0, "sourceLabel": "日报表"},
                {"name": "停供断管率", "weight": 10, "unit": "%", "hasTarget": True, "targetValue": 100, "actualValue": 100, "score": 10.0, "calcType": "pipe_cutoff", "sourceLabel": "手动填报"},
                None,
                {"name": "安全文明生产", "weight": 10, "unit": "分", "hasTarget": False, "targetValue": 10, "actualValue": 10.0, "score": 10.0, "calcType": "civic", "sourceLabel": "检查评定"},
            ],
        },
        {
            "code": "BeiFang",
            "name": "北方热电",
            "type": "热电分公司",
            "baseAmount": 30000,
            "score": 88.40,
            "pendingCount": 0,
            "eligible": False,
            "disqualifyReason": "投诉黑榜(取消资格)",
            "isBlackListed": True,
            "isRedListed": False,
            "hasMajorAccident": False,
            "hasGeneralAccident": False,
            "indicators": [
                {"name": "耗标煤总量", "weight": 30, "unit": "吨", "hasTarget": True, "targetValue": 18000, "actualValue": 18200, "score": 29.67, "calcType": "energy_saving", "sourceLabel": "月报表"},
                {"name": "供暖电单耗", "weight": 15, "unit": "kWh/万㎡", "hasTarget": True, "targetValue": 3000, "actualValue": 3020, "score": 14.90, "calcType": "consumption", "sourceLabel": "月报表"},
                {"name": "供暖水单耗", "weight": 15, "unit": "t/万㎡", "hasTarget": True, "targetValue": 550, "actualValue": 560, "score": 14.73, "calcType": "consumption", "sourceLabel": "月报表"},
                {"name": "服务投诉率", "weight": 20, "unit": "件/万㎡", "hasTarget": False, "targetValue": 0, "actualValue": 0.250, "score": 12.0, "calcType": "complaint_rank", "complaintCount": 30, "heatingArea": 1200.0, "sourceLabel": "日报表"},
                {"name": "停供断管率", "weight": 10, "unit": "%", "hasTarget": True, "targetValue": 100, "actualValue": 99.0, "score": 9.0, "calcType": "pipe_cutoff", "sourceLabel": "手动填报"},
                None,
                {"name": "安全文明生产", "weight": 10, "unit": "分", "hasTarget": False, "targetValue": 10, "actualValue": 8.1, "score": 8.1, "calcType": "civic", "sourceLabel": "检查评定"},
            ],
        },
        {
            "code": "JinPu",
            "name": "金普公司",
            "type": "供热分公司",
            "baseAmount": 10000,
            "score": 94.20,
            "pendingCount": 0,
            "eligible": True,
            "disqualifyReason": "",
            "isBlackListed": False,
            "isRedListed": False,
            "hasMajorAccident": False,
            "hasGeneralAccident": False,
            "indicators": [
                {"name": "耗标煤总量", "weight": 30, "unit": "吨", "hasTarget": True, "targetValue": 12000, "actualValue": 11900, "score": 30.25, "calcType": "energy_saving", "sourceLabel": "月报表"},
                {"name": "供暖电单耗", "weight": 15, "unit": "kWh/万㎡", "hasTarget": True, "targetValue": 2900, "actualValue": 2880, "score": 15.10, "calcType": "consumption", "sourceLabel": "月报表"},
                {"name": "供暖水单耗", "weight": 15, "unit": "t/万㎡", "hasTarget": True, "targetValue": 520, "actualValue": 515, "score": 15.14, "calcType": "consumption", "sourceLabel": "月报表"},
                {"name": "服务投诉率", "weight": 20, "unit": "件/万㎡", "hasTarget": False, "targetValue": 0, "actualValue": 0.130, "score": 16.0, "calcType": "complaint_rank", "complaintCount": 13, "heatingArea": 1000.0, "sourceLabel": "日报表"},
                {"name": "停供断管率", "weight": 10, "unit": "%", "hasTarget": True, "targetValue": 100, "actualValue": 100, "score": 10.0, "calcType": "pipe_cutoff", "sourceLabel": "手动填报"},
                None,
                {"name": "安全文明生产", "weight": 10, "unit": "分", "hasTarget": False, "targetValue": 10, "actualValue": 10.0, "score": 10.0, "calcType": "civic", "sourceLabel": "检查评定"},
            ],
        },
        {
            "code": "ZhuangHe",
            "name": "庄河环海",
            "type": "外购热供热",
            "baseAmount": 10000,
            "score": 89.00,
            "pendingCount": 0,
            "eligible": True,
            "disqualifyReason": "",
            "isBlackListed": False,
            "isRedListed": False,
            "hasMajorAccident": False,
            "hasGeneralAccident": False,
            "indicators": [
                {"name": "外购热量", "weight": 30, "unit": "GJ", "hasTarget": True, "targetValue": 180000, "actualValue": 179000, "score": 30.17, "calcType": "energy_saving", "sourceLabel": "月报表"},
                {"name": "供暖电单耗", "weight": 10, "unit": "kWh/万㎡", "hasTarget": True, "targetValue": 2600, "actualValue": 2610, "score": 9.96, "calcType": "consumption", "sourceLabel": "月报表"},
                {"name": "供暖水单耗", "weight": 20, "unit": "t/万㎡", "hasTarget": True, "targetValue": 500, "actualValue": 505, "score": 19.80, "calcType": "consumption", "sourceLabel": "月报表"},
                {"name": "服务投诉率", "weight": 20, "unit": "件/万㎡", "hasTarget": False, "targetValue": 0, "actualValue": 0.160, "score": 14.0, "calcType": "complaint_rank", "complaintCount": 8, "heatingArea": 500.0, "sourceLabel": "日报表"},
                {"name": "停供断管率", "weight": 10, "unit": "%", "hasTarget": True, "targetValue": 100, "actualValue": 100, "score": 10.0, "calcType": "pipe_cutoff", "sourceLabel": "手动填报"},
                None,
                {"name": "安全文明生产", "weight": 10, "unit": "分", "hasTarget": False, "targetValue": 10, "actualValue": 10.0, "score": 10.0, "calcType": "civic", "sourceLabel": "检查评定"},
            ],
        },
    ]


class CompetitionExportTests(unittest.TestCase):
    def test_generate_complete_3_sheet_workbook(self):
        payload = {
            "month": "2026-02",
            "month_label": "2026年02月",
            "status_note": "在线测算验收",
            "units_data": _sample_complete_units(),
        }
        xlsx_bytes, filename = generate_competition_excel(payload)

        self.assertEqual(filename, "供暖期指标竞赛考评表_2026-02.xlsx")
        self.assertGreater(len(xlsx_bytes), 5000)

        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=False)
        self.assertEqual(wb.sheetnames, ["考评兑现汇总", "指标得分矩阵", "计算过程明细", "投诉率排名依据"])

        # 1. 验证 Sheet 1: 考评兑现汇总
        ws_sum = wb["考评兑现汇总"]
        headers = [ws_sum.cell(row=4, column=c).value for c in range(1, 9)]
        self.assertEqual(
            headers,
            ["名次", "单位", "基数", "指标结果", "竞赛指标奖励金额", "其他嘉奖", "奖励合计", "资格状态（核查参考）"],
        )
        # 按分数降序：第1名应为供热公司 (102.10)，第2名为北海热电厂 (100.38)
        self.assertEqual(ws_sum["B5"].value, "供热公司")
        self.assertEqual(ws_sum["B6"].value, "北海热电厂")
        # 跨表引用得分与5元倍数取整公式
        self.assertEqual(ws_sum["D5"].value, "='指标得分矩阵'!G14")
        self.assertIn("ROUND((C5*D5/100)/5, 0)*5", ws_sum["E5"].value)
        self.assertEqual(ws_sum["G5"].value, "=E5+F5")
        # 合计行
        self.assertEqual(ws_sum["B12"].value, "合计")
        self.assertEqual(ws_sum["E12"].value, "=SUM(E5:E11)")
        self.assertIn("否决 1 家", ws_sum["H12"].value)
        # 黑榜被否决单位（北方热电 88.40，排在第7行=row 11）
        self.assertEqual(ws_sum["B11"].value, "北方热电")
        self.assertEqual(ws_sum["H11"].value, "投诉黑榜(取消资格)")

        # 2. 验证 Sheet 2: 指标得分矩阵
        ws_mat = wb["指标得分矩阵"]
        merged_coords = {str(rng) for rng in ws_mat.merged_cells.ranges}
        self.assertIn("A5:A10", merged_coords)
        self.assertIn("A11:A13", merged_coords)
        # 北海前两行合并 5~6，供热公司 5/6 拆分为主城区耗标煤总量+供暖热单耗
        self.assertIn("B5:B6", merged_coords)
        self.assertEqual(ws_mat["F5"].value, "主城区耗标煤总量")
        self.assertEqual(ws_mat["F6"].value, "供暖热单耗")
        self.assertEqual(ws_mat["B8"].value, "现货电价")
        # 北海、香海在《指标得分矩阵》不保留“红黑榜奖惩”项，12~13行纵向合并为“安全环保事故”
        self.assertIn("B12:B13", merged_coords)
        self.assertIn("C12:C13", merged_coords)
        self.assertIn("D12:D13", merged_coords)
        self.assertIn("E12:E13", merged_coords)
        self.assertEqual(ws_mat["B12"].value, "安全环保事故")
        self.assertEqual(ws_mat["D12"].value, "安全环保事故")
        self.assertIsNone(ws_mat["B13"].value)
        self.assertIsNone(ws_mat["D13"].value)
        self.assertEqual(ws_mat["F13"].value, "红黑榜情况")
        self.assertTrue(str(ws_mat["G13"].value).startswith("=IF('计算过程明细'!F"))
        self.assertEqual(ws_mat["C14"].value, "=MAX(0, SUM(C5:C13))")
        self.assertTrue(str(ws_mat["C5"].value).startswith("=IF('计算过程明细'!"))

        # 3. 验证 Sheet 3: 计算过程明细 & 独立子表《投诉率排名依据》与打印设置
        ws_det = wb["计算过程明细"]
        all_texts = [ws_det.cell(row=r, column=c).value for r in range(1, ws_det.max_row + 1) for c in range(1, 12)]
        self.assertTrue(any(isinstance(v, str) and v.startswith("=MAX(0, SUM(J") for v in all_texts))
        self.assertEqual(ws_det.page_setup.orientation, ws_det.ORIENTATION_LANDSCAPE)
        self.assertEqual(ws_det.page_setup.fitToWidth, 1)
        self.assertEqual(ws_det.page_setup.fitToHeight, 0)
        self.assertTrue(ws_det.print_options.horizontalCentered)
        self.assertEqual(str(ws_det.print_title_rows or ""), "$1:$4")
        self.assertIn("&P", str(ws_det.oddFooter.right.text or ""))

        ws_comp = wb["投诉率排名依据"]
        comp_texts = [ws_comp.cell(row=r, column=c).value for r in range(1, ws_comp.max_row + 1) for c in range(1, 9)]
        self.assertTrue(any("服务投诉率横向排名依据" in str(t or "") for t in comp_texts))
        self.assertEqual(ws_comp.page_setup.fitToWidth, 1)
        self.assertEqual(ws_comp.page_setup.fitToHeight, 1)
        self.assertTrue(ws_comp.print_options.horizontalCentered)
        # 验证投诉率子表与明细主表：
        # 1) 黑榜单位（北方热电）保留排名基础分 12.0，投诉最终计分仍为 12.0 并计入总分，仅取消当月兑现资格
        beifang_complaint_row = next(
            r for r in range(5, ws_comp.max_row + 1)
            if ws_comp.cell(row=r, column=2).value == "北方热电" and ws_comp.cell(row=r, column=7).value == "黑榜(否决)"
        )
        self.assertEqual(ws_comp.cell(row=beifang_complaint_row, column=6).value, 12.0)
        self.assertEqual(ws_comp.cell(row=beifang_complaint_row, column=8).value, 12.0)
        # 2) 红榜单位（供热公司）基础分 20.0，投诉最终计分 25.0，且 Sheet 3 主表“服务投诉率”直接显示 25.0、“红黑榜情况”不算分（显示“-”）且不含“民心网”字样
        gongre_complaint_row = next(
            r for r in range(5, ws_comp.max_row + 1)
            if ws_comp.cell(row=r, column=2).value == "供热公司" and ws_comp.cell(row=r, column=7).value == "红榜(+5)"
        )
        self.assertEqual(ws_comp.cell(row=gongre_complaint_row, column=6).value, 20.0)
        self.assertEqual(ws_comp.cell(row=gongre_complaint_row, column=8).value, 25.0)
        gongre_main_complaint_row = next(
            r for r in range(1, ws_det.max_row + 1)
            if ws_det.cell(row=r, column=1).value == "供热公司" and ws_det.cell(row=r, column=3).value == "服务投诉率"
        )
        gongre_main_rb_row = next(
            r for r in range(1, ws_det.max_row + 1)
            if ws_det.cell(row=r, column=1).value == "供热公司" and ws_det.cell(row=r, column=3).value == "红黑榜情况"
        )
        self.assertEqual(ws_det.cell(row=gongre_main_complaint_row, column=10).value, 25.0)
        self.assertEqual(ws_det.cell(row=gongre_main_rb_row, column=6).value, "红榜")
        self.assertEqual(ws_det.cell(row=gongre_main_rb_row, column=10).value, "-")
        self.assertFalse(any("民心网" in str(t or "") for t in all_texts))

    def test_pending_month_keeps_blank_actuals_as_none(self):
        units = _sample_complete_units()
        # 模拟 11 月月中：北海耗标煤总量仅有计划值、尚无月报实际值
        units[0]["pendingCount"] = 3
        units[0]["score"] = 42.20
        units[0]["indicators"][0]["actualValue"] = None
        units[0]["indicators"][0]["score"] = None

        xlsx_bytes, _ = generate_competition_excel(
            {
                "month": "2026-11",
                "month_label": "2026年11月（含启动考评）",
                "status_note": "自动取数完成（月报实际值尚未出数）",
                "units_data": units,
            }
        )
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=False)
        ws_sum = wb["考评兑现汇总"]
        statuses = [ws_sum.cell(row=r, column=8).value for r in range(5, 12)]
        self.assertTrue(any("阶段测算（尚有3项待月报）" == s for s in statuses))

        ws_det = wb["计算过程明细"]
        # 找到北海耗标煤总量所在行，确认实际完成值为 None 且核算得分为 None、算式说明含“待月报发布”
        found_row = None
        for r in range(5, ws_det.max_row + 1):
            if ws_det.cell(row=r, column=1).value == "北海热电厂" and ws_det.cell(row=r, column=3).value == "耗标煤总量":
                found_row = r
                break
        self.assertIsNotNone(found_row)
        self.assertIsNone(ws_det.cell(row=found_row, column=6).value)
        self.assertIsNone(ws_det.cell(row=found_row, column=10).value)
        self.assertIn("月报尚未出数", str(ws_det.cell(row=found_row, column=9).value))

    def test_empty_units_raises_value_error(self):
        with self.assertRaises(ValueError):
            generate_competition_excel({"month": "2026-11", "units_data": []})

    def test_api_handler_returns_xlsx_streaming_response(self):
        req = ExportCompetitionExcelRequest(
            month="2026-02",
            month_label="2026年02月",
            status_note="接口测试",
            units_data=_sample_complete_units(),
        )
        resp = post_competition_export_excel(req)
        self.assertEqual(
            resp.media_type,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertIn("filename*=UTF-8''", resp.headers.get("Content-Disposition", ""))

    def test_group_viewer_cannot_export_competition_excel(self):
        from datetime import datetime, timezone
        from fastapi import HTTPException
        from backend.services.auth_manager import ActionFlags, AuthSession, GroupPermissions, ProjectPermissions

        req = ExportCompetitionExcelRequest(
            month="2026-02",
            month_label="2026年02月",
            status_note="权限校验测试",
            units_data=_sample_complete_units(),
        )
        viewer_session = AuthSession(
            username="nyjt",
            group="Group_viewer",
            unit="Group",
            hierarchy=50,
            permissions=GroupPermissions(
                name="Group_viewer",
                hierarchy=50,
                page_access=set(),
                sheet_rules={},
                units_access=["Group"],
                actions=ActionFlags(can_extract_xlsx=False),
                projects={
                    "monthly_data_show": ProjectPermissions(
                        project_key="monthly_data_show",
                        page_access=set(),
                        sheet_rules={},
                        units_access=["Group"],
                        actions=ActionFlags(can_extract_xlsx=False),
                    )
                },
            ),
            allowed_units={"Group"},
            token="test-token-viewer",
            issued_at=datetime.now(timezone.utc),
        )
        with self.assertRaises(HTTPException) as ctx:
            post_competition_export_excel(req, session=viewer_session)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_extra_rewards_populate_summary_and_detail_sheet(self):
        units = _sample_complete_units()
        long_reason = (
            "1. 11月寒潮期间连续72小时高负荷顶峰运行，提前完成#3/#4炉管网联合排查消缺；\n"
            "2. 通过精细化调控实现主蒸汽参数达标且厂用电率同比下降，保障居民供暖零投诉。"
        )
        units[0]["extraRewards"] = [
            {"title": "寒潮稳供专项嘉奖", "reason": long_reason, "amount": 5000, "remark": "董事长专题会"},
            {"title": "机组运行创新奖", "amount": 2500, "remark": ""},
        ]
        xlsx_bytes, _ = generate_competition_excel(
            {
                "month": "2026-02",
                "month_label": "2026年02月",
                "status_note": "含额外嘉奖测算",
                "units_data": units,
            }
        )
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=False)
        ws_sum = wb["考评兑现汇总"]
        # 北海热电厂排在第 2 行数据 (row=6)，F6 应为 7500
        self.assertEqual(ws_sum["B6"].value, "北海热电厂")
        self.assertEqual(ws_sum["F6"].value, 7500)
        summary_notes = [str(ws_sum.cell(row=r, column=1).value or "") for r in range(13, ws_sum.max_row + 1)]
        self.assertTrue(any("寒潮稳供专项嘉奖" in t for t in summary_notes))

        self.assertIn("额外嘉奖明细", wb.sheetnames)
        ws_extra = wb["额外嘉奖明细"]
        extra_texts = [ws_extra.cell(row=r, column=c).value for r in range(1, ws_extra.max_row + 1) for c in range(1, 8)]
        self.assertIn("嘉奖申请理由及内容", extra_texts)
        self.assertIn("审批状态", extra_texts)
        self.assertIn("寒潮稳供专项嘉奖", extra_texts)
        self.assertIn(long_reason, extra_texts)
        self.assertIn("机组运行创新奖", extra_texts)
        self.assertTrue(any(isinstance(v, str) and v.startswith("=SUM(D") for v in extra_texts))
        reason_row = next(
            r for r in range(5, ws_extra.max_row + 1)
            if ws_extra.cell(row=r, column=6).value == long_reason
        )
        self.assertGreater(ws_extra.row_dimensions[reason_row].height, 25)
        self.assertEqual(str(ws_extra.print_title_rows or ""), "$1:$4")
        self.assertTrue(ws_extra.print_options.horizontalCentered)

    def test_manual_actual_coloring_and_annotation(self):
        units = _sample_complete_units()
        # 北海热电厂“耗标煤总量”和“安全文明生产”标记为人工调整，供热公司“服务投诉率”标记为人工调整
        units[0]["indicators"][0]["isManualActual"] = True
        civic_ind = next(i for i in units[0]["indicators"] if i and i.get("calcType") == "civic")
        civic_ind["isManualActual"] = True
        gongre = next(u for u in units if u["code"] == "GongRe")
        complaint_ind = next(i for i in gongre["indicators"] if i and i.get("calcType") == "complaint_rank")
        complaint_ind["isManualActual"] = True

        xlsx_bytes, _ = generate_competition_excel(
            {
                "month": "2026-02",
                "month_label": "2026年02月",
                "status_note": "人工调整着色测试",
                "units_data": units,
            }
        )
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=False)
        ws_det = wb["计算过程明细"]

        # 第 3 行应显示浅琥珀色着色说明
        self.assertIn("浅琥珀色底纹", str(ws_det["A3"].value or ""))
        self.assertEqual(ws_det["A3"].fill.start_color.rgb, "00FEF3C7")

        # 北海耗标煤总量（第 5 行）与安全文明生产（第 10 行）的 F 列和 K 列应着色并标注【人工调整】
        self.assertEqual(ws_det["F5"].fill.start_color.rgb, "00FEF3C7")
        self.assertEqual(ws_det["K5"].fill.start_color.rgb, "00FEF3C7")
        self.assertIn("人工调整", str(ws_det["K5"].value or ""))

        civic_rows = [r for r in range(5, ws_det.max_row + 1) if ws_det.cell(row=r, column=1).value == "北海热电厂" and ws_det.cell(row=r, column=3).value == "安全文明生产"]
        self.assertEqual(len(civic_rows), 1)
        cr_row = civic_rows[0]
        self.assertEqual(ws_det.cell(row=cr_row, column=6).fill.start_color.rgb, "00FEF3C7")
        self.assertIn("人工调整", str(ws_det.cell(row=cr_row, column=11).value or ""))

        # 独立子表《投诉率排名依据》中供热公司的服务投诉率单元格（第 5 列）应着色
        ws_comp = wb["投诉率排名依据"]
        app_rows = [
            r for r in range(5, ws_comp.max_row + 1)
            if ws_comp.cell(row=r, column=2).value == "供热公司" and isinstance(ws_comp.cell(row=r, column=1).value, int)
        ]
        self.assertEqual(len(app_rows), 1)
        self.assertEqual(ws_comp.cell(row=app_rows[0], column=5).fill.start_color.rgb, "00FEF3C7")

    def test_safety_records_populate_detail_sheet_and_appendix(self):
        units = _sample_complete_units()
        # 北海：1次非停(-5) + 1条安全文明(-1)
        units[0]["safetyRecords"] = [
            {"category": "shutdown", "description": "启动#4汽炉，并汽后发现并汽门漏泄"},
            {"category": "civic", "description": "违章操作“11·7”带负荷合刀闸"},
        ]
        shutdown_ind = next(i for i in units[0]["indicators"] if i and i.get("calcType") == "shutdown")
        shutdown_ind["actualValue"] = 1
        shutdown_ind["score"] = 5.0
        shutdown_ind["isManualActual"] = True
        civic_ind = next(i for i in units[0]["indicators"] if i and i.get("calcType") == "civic")
        civic_ind["actualValue"] = 9.0
        civic_ind["score"] = 9.0
        civic_ind["isManualActual"] = True

        # 金州：一般安全事故 1 起
        units[3]["hasGeneralAccident"] = True
        units[3]["safetyRecords"] = [
            {"category": "general_accident", "description": "有限空间作业审批滞后引发一般事件"},
        ]

        xlsx_bytes, _ = generate_competition_excel(
            {
                "month": "2026-11",
                "month_label": "2026年11月",
                "status_note": "含安全考核台账明细",
                "units_data": units,
            }
        )
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=False)
        ws_det = wb["计算过程明细"]
        det_texts = [str(ws_det.cell(row=r, column=c).value or "") for r in range(1, ws_det.max_row + 1) for c in range(1, 12)]

        self.assertTrue(any("启动#4汽炉，并汽后发现并汽门漏泄" in t for t in det_texts))
        self.assertTrue(any("安全考核台账扣减1条共1分" in t for t in det_texts))
        self.assertTrue(any("安全考核台账明细" in t for t in det_texts))

        self.assertIn("安全考核台账明细", wb.sheetnames)
        ws_safety = wb["安全考核台账明细"]
        safety_texts = [str(ws_safety.cell(row=r, column=c).value or "") for r in range(1, ws_safety.max_row + 1) for c in range(1, 6)]
        self.assertTrue(any("违章操作“11·7”带负荷合刀闸" in t for t in safety_texts))
        self.assertTrue(any("有限空间作业审批滞后引发一般事件" in t for t in safety_texts))
        self.assertEqual(str(ws_safety.print_title_rows or ""), "$1:$4")
        self.assertTrue(ws_safety.print_options.horizontalCentered)

    def test_manual_target_and_score_override_reasons_export(self):
        units = _sample_complete_units()
        # 北海耗标煤总量直接修改计划值与得分并附带理由
        coal_ind = units[0]["indicators"][0]
        coal_ind["isManualTarget"] = True
        coal_ind["targetModifyReason"] = "集团计划调整"
        coal_ind["isManualScore"] = True
        coal_ind["formulaScore"] = 30.58
        coal_ind["score"] = 31.00
        coal_ind["scoreModifyReason"] = "专题会核定加分"

        xlsx_bytes, _ = generate_competition_excel(
            {
                "month": "2026-11",
                "month_label": "2026年11月",
                "status_note": "含计划与得分直接修正",
                "units_data": units,
            }
        )
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=False)
        ws_det = wb["计算过程明细"]
        self.assertEqual(ws_det["E5"].fill.start_color.rgb, "00FEF3C7")
        self.assertEqual(ws_det["J5"].fill.start_color.rgb, "00FEF3C7")
        self.assertEqual(ws_det["K5"].fill.start_color.rgb, "00FEF3C7")
        self.assertIn("专题会核定加分", str(ws_det["I5"].value or ""))
        self.assertIn("30.58分", str(ws_det["I5"].value or ""))

    def test_disqualified_unit_still_keeps_extra_rewards(self):
        units = _sample_complete_units()
        # 北方热电（投诉黑榜）与金普公司（手动取消资格）均存在额外嘉奖
        beifang = next(u for u in units if u["code"] == "BeiFang")
        beifang["extraRewards"] = [{"title": "抢险保供嘉奖", "amount": 3000, "remark": "独立兑现"}]
        jinpu = next(u for u in units if u["code"] == "JinPu")
        jinpu["eligible"] = False
        jinpu["isManualDisqualified"] = True
        jinpu["disqualifyReason"] = "手动取消(专题会)"
        jinpu["extraRewards"] = [{"title": "创新嘉奖", "amount": 2000, "remark": "不受取消资格影响"}]

        xlsx_bytes, _ = generate_competition_excel(
            {
                "month": "2026-11",
                "month_label": "2026年11月",
                "status_note": "取消资格与额外嘉奖独立核算",
                "units_data": units,
            }
        )
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=False)
        ws_sum = wb["考评兑现汇总"]
        row_map = {ws_sum.cell(row=r, column=2).value: r for r in range(5, 12)}
        for u_name, expected_extra in [("北方热电", 3000), ("金普公司", 2000)]:
            r = row_map[u_name]
            self.assertEqual(ws_sum.cell(row=r, column=6).value, expected_extra)
            self.assertEqual(ws_sum.cell(row=r, column=7).value, f"=E{r}+F{r}")
            self.assertIn("取消", str(ws_sum.cell(row=r, column=8).value))

    def test_custom_unit_extra_rewards_export(self):
        units = _sample_complete_units()
        custom_rewards = [
            {"unitName": "调度中心", "title": "寒潮抢险专项嘉奖", "amount": 2500, "remark": "2026-11专题会"},
            {"unitName": "调度中心", "title": "跨网调峰协同奖", "amount": 1500, "remark": "二季度追认"},
            {"unitName": "检修公司", "title": "管网应急抢修嘉奖", "amount": 3000, "remark": "突发抢修"},
        ]

        xlsx_bytes, _ = generate_competition_excel(
            {
                "month": "2026-11",
                "month_label": "2026年11月",
                "status_note": "含自定义单位额外嘉奖",
                "units_data": units,
                "custom_extra_rewards": custom_rewards,
            }
        )
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=False)
        ws_sum = wb["考评兑现汇总"]
        # 5..11 为 7 家竞赛单位；12 为调度中心(4000)；13 为检修公司(3000)；14 为合计行
        self.assertEqual(ws_sum.cell(row=12, column=1).value, "-")
        self.assertEqual(ws_sum.cell(row=12, column=2).value, "调度中心")
        self.assertEqual(ws_sum.cell(row=12, column=6).value, 4000)
        self.assertEqual(ws_sum.cell(row=12, column=7).value, "=E12+F12")
        self.assertEqual(ws_sum.cell(row=12, column=8).value, "非竞赛单位（仅额外嘉奖）")

        self.assertEqual(ws_sum.cell(row=13, column=2).value, "检修公司")
        self.assertEqual(ws_sum.cell(row=13, column=6).value, 3000)
        self.assertEqual(ws_sum.cell(row=13, column=7).value, "=E13+F13")

        self.assertEqual(ws_sum.cell(row=14, column=2).value, "合计")
        self.assertEqual(ws_sum.cell(row=14, column=6).value, "=SUM(F5:F13)")
        self.assertEqual(ws_sum.cell(row=14, column=7).value, "=SUM(G5:G13)")

        ws_extra = wb["额外嘉奖明细"]
        extra_texts = [str(ws_extra.cell(row=r, column=c).value or "") for r in range(1, ws_extra.max_row + 1) for c in range(1, 8)]
        self.assertTrue(any("寒潮抢险专项嘉奖" in t for t in extra_texts))
        self.assertTrue(any(t == "调度中心" for t in extra_texts))
        self.assertTrue(any(t == "检修公司" for t in extra_texts))
        self.assertTrue(any("管网应急抢修嘉奖" in t for t in extra_texts))

    def test_unapproved_extra_rewards_excluded_from_payout_but_kept_in_appendix(self):
        units = _sample_complete_units()
        units[0]["extraRewards"] = [
            {"title": "已批保供奖", "reason": "寒潮达标", "amount": 4000, "remark": "专题会同意", "approved": True},
            {"title": "未批创新奖", "reason": "材料尚不充分", "amount": 9000, "remark": "待补充证明", "approved": False},
        ]
        custom_rewards = [
            {"unitName": "调度中心", "title": "跨网调峰协同奖", "amount": 1500, "approved": True},
            {"unitName": "待定部门", "title": "未过会申报项目", "reason": "未予批准的原始申报记录", "amount": 6000, "approved": False},
        ]

        xlsx_bytes, _ = generate_competition_excel(
            {
                "month": "2026-11",
                "month_label": "2026年11月",
                "status_note": "含未批准额外嘉奖",
                "units_data": units,
                "custom_extra_rewards": custom_rewards,
            }
        )
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=False)
        ws_sum = wb["考评兑现汇总"]
        # 北海热电厂(row=6) F6 应只计已批准的 4000
        self.assertEqual(ws_sum["B6"].value, "北海热电厂")
        self.assertEqual(ws_sum["F6"].value, 4000)
        # 自定义单位仅调度中心入兑现表，“待定部门”全部未批准不应入 Sheet 1
        sum_units = [ws_sum.cell(row=r, column=2).value for r in range(5, ws_sum.max_row + 1)]
        self.assertIn("调度中心", sum_units)
        self.assertNotIn("待定部门", sum_units)
        summary_notes = "\n".join(str(ws_sum.cell(row=r, column=1).value or "") for r in range(13, ws_sum.max_row + 1))
        self.assertIn("已批保供奖", summary_notes)
        self.assertNotIn("未批创新奖", summary_notes)

        ws_extra = wb["额外嘉奖明细"]
        extra_rows = [
            (
                ws_extra.cell(row=r, column=2).value,
                ws_extra.cell(row=r, column=3).value,
                ws_extra.cell(row=r, column=4).value,
                ws_extra.cell(row=r, column=5).value,
                ws_extra.cell(row=r, column=6).value,
                ws_extra.cell(row=r, column=7).value,
            )
            for r in range(5, ws_extra.max_row + 1)
        ]
        # 独立子表《额外嘉奖明细》保留所有申报记录，但未批准项名称标注【未批准】、核定金额为 0、审批状态为未批准且备注标明原申报金额
        unapproved_unit_row = next((row for row in extra_rows if row[1] == "【未批准】未批创新奖"), None)
        self.assertIsNotNone(unapproved_unit_row)
        self.assertEqual(unapproved_unit_row[2], 0)
        self.assertEqual(unapproved_unit_row[3], "未批准")
        self.assertEqual(unapproved_unit_row[4], "材料尚不充分")
        self.assertIn("原申报 ¥9,000", str(unapproved_unit_row[5]))

        unapproved_custom_row = next((row for row in extra_rows if row[0] == "待定部门"), None)
        self.assertIsNotNone(unapproved_custom_row)
        self.assertEqual(unapproved_custom_row[1], "【未批准】未过会申报项目")
        self.assertEqual(unapproved_custom_row[2], 0)
        self.assertEqual(unapproved_custom_row[3], "未批准")
        self.assertEqual(unapproved_custom_row[4], "未予批准的原始申报记录")

        # 额外嘉奖明细表全部非空单元格文字统一为纯黑色 (00000000)，保障黑白打印效果
        for r in range(1, ws_extra.max_row + 1):
            for c in range(1, 8):
                cell = ws_extra.cell(row=r, column=c)
                if cell.value is not None:
                    self.assertEqual(cell.font.color.rgb, "00000000")

    def test_beihai_and_xianghai_exclude_redblack_from_detail_sheet(self):
        """北海、香海热电厂无供暖红黑榜考核，《计算过程明细》应去掉相关记录，仅保留5家供热单位。"""
        units = _sample_complete_units()
        # 即使脏数据中误带了红黑榜标记，北海/香海也不应在《计算过程明细》生成红黑榜情况行
        units[0]["isRedListed"] = True
        units[1]["isBlackListed"] = True

        xlsx_bytes, _ = generate_competition_excel(
            {
                "month": "2026-11",
                "month_label": "2026年11月",
                "status_note": "红黑榜范围校验",
                "units_data": units,
            }
        )
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=False)
        ws_det = wb["计算过程明细"]
        rb_units = [
            ws_det.cell(row=r, column=1).value
            for r in range(5, ws_det.max_row + 1)
            if ws_det.cell(row=r, column=3).value == "红黑榜情况"
        ]
        self.assertEqual(
            rb_units,
            ["供热公司", "金州热电", "北方热电", "金普公司", "庄河环海"],
        )
        self.assertNotIn("北海热电厂", rb_units)
        self.assertNotIn("香海热电厂", rb_units)

        # 确认北海/香海单位小计公式终点行紧随“安全环保事故”行
        beihai_acc_row = next(
            r for r in range(5, ws_det.max_row + 1)
            if ws_det.cell(row=r, column=1).value == "北海热电厂" and ws_det.cell(row=r, column=3).value == "安全环保事故"
        )
        self.assertIn("【北海热电厂】综合得分小计", str(ws_det.cell(row=beihai_acc_row + 1, column=1).value or ""))
        self.assertEqual(ws_det.cell(row=beihai_acc_row + 1, column=10).value, f"=MAX(0, SUM(J5:J{beihai_acc_row}))")

        ws_mat = wb["指标得分矩阵"]
        merged_coords = {str(rng) for rng in ws_mat.merged_cells.ranges}
        self.assertIn("B12:B13", merged_coords)
        self.assertIn("D12:D13", merged_coords)
        self.assertEqual(ws_mat["B12"].value, "安全环保事故")
        self.assertEqual(ws_mat["D12"].value, "安全环保事故")
        self.assertIsNone(ws_mat["B13"].value)
        self.assertIsNone(ws_mat["D13"].value)
        self.assertEqual(ws_mat["F13"].value, "红黑榜情况")

    def test_pending_extra_rewards_default_and_counted_for_discussion(self):
        """额外嘉奖新增“待批准”状态且为默认值，待批准额度应计入总额并在《额外嘉奖明细》准确标记。"""
        units = _sample_complete_units()
        units[0]["extraRewards"] = [
            {"title": "待批保供申请", "reason": "寒潮抢修申报", "amount": 3500, "remark": "待专题会讨论"},
            {"title": "已批创新奖", "reason": "已过会", "amount": 2000, "approvalStatus": "approved"},
            {"title": "未批申报项", "reason": "材料不足", "amount": 8000, "approvalStatus": "rejected"},
        ]
        custom_rewards = [
            {"unitName": "调度中心", "title": "默认待批调度奖", "amount": 1500, "approvalStatus": "pending"},
        ]

        xlsx_bytes, _ = generate_competition_excel(
            {
                "month": "2026-11",
                "month_label": "2026年11月",
                "status_note": "含待批准额外嘉奖讨论测算",
                "units_data": units,
                "custom_extra_rewards": custom_rewards,
            }
        )
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=False)
        ws_sum = wb["考评兑现汇总"]
        # 北海热电厂(row=6)：待批 3500 + 已批 2000 = 5500（未批 8000 不计）
        self.assertEqual(ws_sum["B6"].value, "北海热电厂")
        self.assertEqual(ws_sum["F6"].value, 5500)
        # 调度中心：待批 1500 计入总额
        sum_rows = {ws_sum.cell(row=r, column=2).value: ws_sum.cell(row=r, column=6).value for r in range(5, ws_sum.max_row + 1)}
        self.assertEqual(sum_rows.get("调度中心"), 1500)
        summary_notes = "\n".join(str(ws_sum.cell(row=r, column=1).value or "") for r in range(13, ws_sum.max_row + 1))
        self.assertNotIn("复制 A4:G", summary_notes)
        self.assertNotIn("可直接截图作为报告附图", summary_notes)
        self.assertIn("注：1. 竞赛指标奖励金额", summary_notes)
        self.assertIn("2. 本期额外嘉奖项目：", summary_notes)
        self.assertIn("【待批准】待批保供申请", summary_notes)
        self.assertIn("【待批准】默认待批调度奖", summary_notes)
        self.assertNotIn("提示：本期含", summary_notes)

        ws_extra = wb["额外嘉奖明细"]
        extra_rows = [
            (
                ws_extra.cell(row=r, column=2).value,
                ws_extra.cell(row=r, column=3).value,
                ws_extra.cell(row=r, column=4).value,
                ws_extra.cell(row=r, column=5).value,
            )
            for r in range(5, ws_extra.max_row + 1)
        ]
        self.assertIn(("北海热电厂", "待批保供申请", 3500, "待批准"), extra_rows)
        self.assertIn(("北海热电厂", "已批创新奖", 2000, "已批准"), extra_rows)
        self.assertIn(("北海热电厂", "【未批准】未批申报项", 0, "未批准"), extra_rows)
        self.assertIn(("调度中心", "默认待批调度奖", 1500, "待批准"), extra_rows)
        summary_text = str(ws_extra.cell(row=ws_extra.max_row, column=5).value or "")
        self.assertIn("待批准 2 项（计入总额）", summary_text)
        self.assertIn("已批准 1 项", summary_text)
        self.assertIn("未批准 1 项（不计入）", summary_text)

    def test_export_includes_yoy_actual_column_when_enabled(self):
        """开启 include_yoy_actual=True 时，《计算过程明细》在实际完成值右侧加入同期完成值列且公式联动同步顺延。"""
        units = _sample_complete_units()
        units[0]["indicators"][0]["yoyActualValue"] = 49888.5
        units[0]["indicators"][6]["yoyActualValue"] = 9.0
        # 供热公司服务投诉率补充 4 位小数同期完成值
        gongre = next(u for u in units if u["code"] == "GongRe")
        for ind in gongre["indicators"]:
            if isinstance(ind, dict) and ind.get("calcType") == "complaint_rank":
                ind["yoyActualValue"] = 0.0597

        # 1) 默认关闭：保持 11 列（A~K）
        default_bytes, _ = generate_competition_excel(
            {
                "month": "2026-11",
                "month_label": "2026年11月",
                "units_data": units,
            }
        )
        wb_default = openpyxl.load_workbook(io.BytesIO(default_bytes), data_only=False)
        ws_default_detail = wb_default["计算过程明细"]
        default_headers = [ws_default_detail.cell(row=4, column=c).value for c in range(1, 13)]
        self.assertNotIn("同期完成值", default_headers)
        self.assertEqual(ws_default_detail["J4"].value, "核算得分")

        # 2) 开启开关：新增 G 列「同期完成值」，后续列顺延至 L 列，矩阵表公式自动引用 K 列
        req = ExportCompetitionExcelRequest(
            month="2026-11",
            month_label="2026年11月",
            units_data=units,
            include_yoy_actual=True,
        )
        resp = post_competition_export_excel(req, session=None)
        self.assertEqual(resp.status_code, 200)
        xlsx_bytes, _ = generate_competition_excel(req.model_dump())
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=False)
        ws_detail = wb["计算过程明细"]

        headers = [ws_detail.cell(row=4, column=c).value for c in range(1, 13)]
        self.assertEqual(
            headers,
            [
                "参评单位", "指标类别", "考核指标", "权重分",
                "计划值(标准)", "实际完成值", "同期完成值", "计量单位",
                "达成率/排名", "得分计算过程（算式与规则说明）", "核算得分", "数据来源",
            ],
        )
        # 北海热电厂第 1 行（耗标煤总量）在 row=5，G5=49888.5，K5=30.58
        self.assertEqual(ws_detail["C5"].value, "耗标煤总量")
        self.assertEqual(ws_detail["G5"].value, 49888.5)
        self.assertEqual(ws_detail["G5"].number_format, "#,##0.00")
        self.assertEqual(ws_detail["K5"].value, 30.58)
        # 北海厂内水耗量无 yoyActualValue -> "-"
        self.assertEqual(ws_detail["G6"].value, "-")
        # 北海安全文明生产 -> 9.0
        self.assertEqual(ws_detail["C10"].value, "安全文明生产")
        self.assertEqual(ws_detail["G10"].value, 9.0)
        # 北海安全环保事故 -> "-"
        self.assertEqual(ws_detail["C11"].value, "安全环保事故")
        self.assertEqual(ws_detail["G11"].value, "-")
        # 小计行公式汇总 K 列
        self.assertEqual(ws_detail["K12"].value, "=MAX(0, SUM(K5:K11))")

        # 供热公司服务投诉率保留 4 位小数格式
        complaint_row = next(
            r for r in range(5, ws_detail.max_row + 1)
            if ws_detail.cell(row=r, column=1).value == "供热公司"
            and ws_detail.cell(row=r, column=3).value == "服务投诉率"
        )
        self.assertEqual(ws_detail.cell(row=complaint_row, column=7).value, 0.0597)
        self.assertEqual(ws_detail.cell(row=complaint_row, column=7).number_format, "#,##0.0000")

        # 验证《指标得分矩阵》已自动同步指向 K 列（红黑榜第 13 行仍指向 F 列）
        ws_matrix = wb["指标得分矩阵"]
        self.assertEqual(ws_matrix["C5"].value, "=IF('计算过程明细'!K5=\"\", \"-\", '计算过程明细'!K5)")
        gongre_rb_row = next(
            r for r in range(5, ws_detail.max_row + 1)
            if ws_detail.cell(row=r, column=1).value == "供热公司"
            and ws_detail.cell(row=r, column=3).value == "红黑榜情况"
        )
        self.assertEqual(
            ws_matrix["G13"].value,
            f"=IF('计算过程明细'!F{gongre_rb_row}=\"\", \"-\", '计算过程明细'!F{gongre_rb_row})",
        )


if __name__ == "__main__":
    unittest.main()
