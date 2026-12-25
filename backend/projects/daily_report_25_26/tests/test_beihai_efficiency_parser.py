"""北海热电厂能效分析表解析服务单元测试。"""

from io import BytesIO
import openpyxl

from backend.projects.daily_report_25_26.services.beihai_efficiency_parser import (
    parse_beihai_efficiency_excel,
)


def _build_beihai_workbook_bytes() -> bytes:
    """构造最小化北海能效分析表工作簿字节流，覆盖热电联产、水炉与天然气炉三部分行号。"""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "2026.11"
    ws.cell(1, 3, 5)

    # 热电联产部分
    ws.cell(171, 3, "#1#2炉 #1机")
    ws.cell(174, 3, 100.5)
    ws.cell(179, 3, 88.2)
    ws.cell(194, 3, 210.0)
    ws.cell(199, 3, 3200.0)
    ws.cell(204, 3, 450.0)
    ws.cell(209, 3, 310.0)
    ws.cell(222, 3, 55.0)
    ws.cell(230, 3, 0.5)
    ws.cell(235, 3, 12.34)
    ws.cell(242, 3, 1.2)
    ws.cell(247, 3, 0.8)
    ws.cell(252, 3, 0.3)
    ws.cell(257, 3, 0.4)
    # 首站供热量（本期：#1首站 + #2首站 + 香水湾；同期：Row 468 + Row 484 + Row 497）
    ws.cell(469, 3, 8784.0)
    ws.cell(485, 3, 5876.0)
    ws.cell(498, 3, 190.0)
    ws.cell(468, 3, 9694.0)
    ws.cell(484, 3, 13247.0)
    ws.cell(497, 3, 232.0)

    # 水炉部分（刻意在 Row 379 写入数值，验证不映射为外购电量/其中：电厂外购电量）
    ws.cell(343, 3, "#1#2炉")
    ws.cell(345, 3, 11068.0)
    ws.cell(346, 3, 980.0)
    ws.cell(351, 3, 120.0)
    ws.cell(356, 3, 85.0)
    ws.cell(366, 3, 18.5)
    ws.cell(374, 3, 0.2)
    ws.cell(379, 3, 1234.5)
    ws.cell(384, 3, 0.6)
    ws.cell(389, 3, 0.1)

    # 天然气炉部分
    ws.cell(429, 3, "#1炉")
    ws.cell(432, 3, 15.0)
    ws.cell(435, 3, 260.0)
    ws.cell(438, 3, 4.5)
    ws.cell(441, 3, 0.75)
    ws.cell(444, 3, 8200.0)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_water_boiler_skips_purchased_power_fields():
    """水炉表不再识别 Row 379 为「外购电量」和「其中：电厂外购电量」，保持留空。"""
    res = parse_beihai_efficiency_excel(_build_beihai_workbook_bytes(), "2026-11-05")
    assert res["ok"] is True

    wb_sheet = res["data"]["BeiHai_water_boiler_Sheet"]
    wb_cur_cells = [cell for cell in wb_sheet["cells"] if cell.get("period") != "peer"]
    wb_peer_cells = [cell for cell in wb_sheet["cells"] if cell.get("period") == "peer"]
    wb_map = {cell["row_label"]: cell["value"] for cell in wb_cur_cells}

    assert "外购电量" not in wb_map
    assert "其中：电厂外购电量" not in wb_map
    # 水炉耗酸、耗碱没有 Excel 来源，不能用固定零覆盖手填值。
    assert "耗酸量" not in wb_map and "耗碱量" not in wb_map
    assert wb_sheet["matched_count"] == 11
    assert wb_map["供热量"] == 980.0
    assert wb_map["首站供热量"] == 980.0
    assert [(c["row_label"], c["value"]) for c in wb_peer_cells] == [("首站供热量", 11068.0)]
    assert wb_map["耗水量"] == 18.5
    assert wb_map["其中：电厂耗水量"] == 18.5
    assert wb_map["运行水炉数"] == 2

    # 联产表与燃气炉表外购电量逻辑保持不变
    co_gen_cells = res["data"]["BeiHai_co_generation_Sheet"]["cells"]
    co_gen_map = {
        cell["row_label"]: cell["value"]
        for cell in co_gen_cells
        if cell.get("period") != "peer"
    }
    co_gen_peer_cells = [cell for cell in co_gen_cells if cell.get("period") == "peer"]
    gas_cells = res["data"]["BeiHai_gas_boiler_Sheet"]["cells"]
    gas_map = {
        cell["row_label"]: cell["value"]
        for cell in gas_cells
    }
    assert co_gen_map["首站供热量"] == 14850.0
    assert [(c["row_label"], c["value"]) for c in co_gen_peer_cells] == [("首站供热量", 23173.0)]
    assert all(c.get("period") != "peer" for c in gas_cells)
    assert co_gen_map["外购电量"] == 12.34
    assert co_gen_map["其中：电厂外购电量"] == 12.34
    assert gas_map["外购电量"] == 0.75
    assert gas_map["其中：电厂外购电量"] == 0.75
    assert res["summary"]["total_matched"] == 38
