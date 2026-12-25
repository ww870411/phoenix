"""三家能效解析器的日期、空值、运行状态和部分回填回归。"""

from datetime import date
from io import BytesIO

import openpyxl
import pytest
from openpyxl.utils.datetime import MAC_EPOCH, to_excel

from backend.projects.daily_report_25_26.services.beihai_efficiency_parser import parse_beihai_efficiency_excel as beihai
from backend.projects.daily_report_25_26.services.gongre_efficiency_parser import parse_gongre_efficiency_excel as gongre
from backend.projects.daily_report_25_26.services.xianghai_efficiency_parser import parse_xianghai_efficiency_excel as xianghai


def workbook(title, cells, *, extra=None, epoch=None):
    wb = openpyxl.Workbook()
    if epoch:
        wb.epoch = epoch
    ws = wb.active
    ws.title = title
    for key, value in cells.items():
        ws[key] = value
    if extra:
        wb.create_sheet(extra)
    output = BytesIO()
    wb.save(output)
    return output.getvalue()


def values(result, key):
    return {c["row_label"]: c["value"] for c in result["data"][key]["cells"]}


@pytest.mark.parametrize("parse,row", [(beihai, 1), (xianghai, 2), (gongre, 2)])
def test_reject_wrong_month_day_and_duplicates(parse, row):
    target = "2026-01-15"
    header = {f"Q{row}": date(2026, 1, 15)}
    for month in (10, 11, 12):
        with pytest.raises(ValueError, match="0 张月表"):
            parse(workbook(f"2026.{month}", header), target)
    with pytest.raises(ValueError, match="2 张月表"):
        parse(workbook("2026.01", header, extra="2026.1"), target)
    for wrong in (date(2025, 1, 15), date(2026, 11, 15), "15月累计", "2026-01-14", 32):
        with pytest.raises(ValueError, match="0 个日期列"):
            parse(workbook("2026.1", {f"Q{row}": wrong, f"AI{row}": 15, f"Q{row+1}": 15}), target)
    with pytest.raises(ValueError, match="2 个日期列"):
        parse(workbook("2026.1", {**header, f"C{row}": "15日"}), target)
    with pytest.raises(ValueError, match="无效的业务日期"):
        parse(b"", "2026-02-29")


def test_beihai_idle_water_boilers_and_auxiliary_column():
    raw = workbook("2026-12", {"T1": date(2026, 12, 18), "AI1": date(2026, 12, 18),
                               "T346": 0, "T366": 154.166, "T351": "#REF!", "T429": "停运"})
    result = beihai(raw, "2026-12-18")
    assert values(result, "BeiHai_water_boiler_Sheet") == {
        "供热量": 0, "首站供热量": 0, "耗水量": 154.166, "其中：电厂耗水量": 154.166,
    }
    assert values(result, "BeiHai_gas_boiler_Sheet") == {"运行天然气炉数": 0}
    assert result["summary"]["invalid_count"] == 1
    assert result["summary"]["blank_count"] == 32
    assert not result["summary"]["all_zero_or_empty"]


def test_xianghai_serial_date_conversion_and_partial_data():
    raw = workbook(" 香海2026.01 ", {
        "C2": to_excel(date(2026, 1, 1), MAC_EPOCH), "C10": "#1、3炉 #2机",
        "C13": "1,234.5", "C50": "#DIV/0!", "C58": "NaN", "C63": "1,2",
        "C89": 12500, "C94": "=1+1", "C99": "inf",
    }, epoch=MAC_EPOCH)
    result = xianghai(raw, "2026-01-01")
    assert values(result, "XiangHai_Sheet") == {
        "发电量": 1234.5, "外购电量": 1.25, "其中：电厂外购电量": 1.25,
        "运行汽炉数": 2, "运行汽轮机数": 1,
    }
    assert result["summary"]["invalid_count"] == 4
    assert result["summary"]["blank_count"] == 12


def test_gongre_negative_temperature_and_missing_power():
    raw = workbook("供热2026年1月", {"C2": "2026/1/1", "C6": -8, "C7": 0, "C29": "#VALUE!", "C188": 0})
    result = gongre(raw, "2026-01-01")
    assert values(result, "GongRe_Sheet") == {"日最低气温": -8, "日最高气温": 0}
    assert result["summary"]["invalid_count"] == 2
    assert result["data"]["GongRe_branches_detail_Sheet"]["cells"][0]["sub_label"] == "华乐中心"


@pytest.mark.parametrize("status,matched", [(None, 0), ("停", 2), ("#N/A", 0), ("#1炉停#2炉运行", 0)])
def test_empty_and_zero_only_are_not_blocked(status, matched):
    result = xianghai(workbook("2026.1", {"C2": "2026年1月1日", "C10": status}), "2026-01-01")
    assert result["ok"] and result["summary"]["all_zero_or_empty"]
    assert result["summary"]["total_matched"] == matched
    assert result["summary"]["invalid_count"] == (2 if status and not matched else 0)


@pytest.mark.parametrize(
    "cells,expected_cur,expected_peer,expected_reason",
    [
        ({"C469": 8784, "C485": 5876, "C498": 190, "C468": 9694, "C484": 13247, "C497": 232}, 14850.0, 23173.0, None),
        ({"C469": 8784, "C485": 5876, "C468": 9694, "C484": 13247}, 14660.0, 22941.0, None),
        ({}, None, None, "blank"),
        ({"C469": 8784, "C485": "#VALUE!", "C498": 190, "C468": 9694, "C484": "#REF!", "C497": 232}, None, None, "invalid"),
    ],
)
def test_beihai_first_station_heat_sum_boundaries(cells, expected_cur, expected_peer, expected_reason):
    result = beihai(workbook("2026.12", {"C1": date(2026, 12, 1), **cells}), "2026-12-01")
    co_gen = result["data"]["BeiHai_co_generation_Sheet"]["cells"]
    cur_matched = [c for c in co_gen if c["row_label"] == "首站供热量" and c.get("period") != "peer"]
    peer_matched = [c for c in co_gen if c["row_label"] == "首站供热量" and c.get("period") == "peer"]
    assert all(c["row_label"] == "首站供热量" for c in co_gen if c.get("period") == "peer")
    if expected_reason is None:
        assert len(cur_matched) == 1 and cur_matched[0]["unit"] == "GJ" and cur_matched[0]["value"] == expected_cur
        assert len(peer_matched) == 1 and peer_matched[0]["unit"] == "GJ" and peer_matched[0]["value"] == expected_peer
    else:
        assert not cur_matched and not peer_matched
        for period in ("current", "peer"):
            skipped = [
                s for s in result["summary"]["skipped"]
                if s["sheet_key"] == "BeiHai_co_generation_Sheet"
                and s["row_label"] == "首站供热量"
                and s.get("period") == period
            ]
            assert len(skipped) == 1 and skipped[0]["reason"] == expected_reason


def test_xianghai_new_heat_indicators():
    raw = workbook(
        "香海2026.12",
        {"C2": date(2026, 12, 1), "C55": 4344, "C54": 7423, "C347": 11152, "C346": 14704},
    )
    result = xianghai(raw, "2026-12-01")
    cells = result["data"]["XiangHai_Sheet"]["cells"]
    cur_by_label = {c["row_label"]: c for c in cells if c.get("period") != "peer"}
    peer_by_label = {c["row_label"]: c for c in cells if c.get("period") == "peer"}
    assert set(peer_by_label) == {"首站供热量", "低真空供热量"}
    assert cur_by_label["首站供热量"]["unit"] == "GJ" and cur_by_label["首站供热量"]["value"] == 11152.0
    assert peer_by_label["首站供热量"]["unit"] == "GJ" and peer_by_label["首站供热量"]["value"] == 14704.0
    assert cur_by_label["低真空供热量"]["unit"] == "GJ" and cur_by_label["低真空供热量"]["value"] == 4344.0
    assert peer_by_label["低真空供热量"]["unit"] == "GJ" and peer_by_label["低真空供热量"]["value"] == 7423.0


def test_gongre_new_network_loss_indicators():
    raw = workbook(
        "2026.11",
        {"D2": date(2026, 11, 2), "D52": 818, "D51": 244, "D57": 4737, "D56": 5955, "D62": -460, "D61": -1572},
    )
    result = gongre(raw, "2026-11-02")
    cells = result["data"]["GongRe_Sheet"]["cells"]
    cur_by_label = {c["row_label"]: c for c in cells if c.get("period") != "peer"}
    peer_by_label = {c["row_label"]: c for c in cells if c.get("period") == "peer"}
    assert set(peer_by_label) == {"汽网网损量", "高温水网网损量", "低温水网网损量"}
    assert cur_by_label["汽网网损量"]["unit"] == "吨" and cur_by_label["汽网网损量"]["value"] == 818.0
    assert peer_by_label["汽网网损量"]["unit"] == "吨" and peer_by_label["汽网网损量"]["value"] == 244.0
    assert cur_by_label["高温水网网损量"]["unit"] == "GJ" and cur_by_label["高温水网网损量"]["value"] == 4737.0
    assert peer_by_label["高温水网网损量"]["unit"] == "GJ" and peer_by_label["高温水网网损量"]["value"] == 5955.0
    assert cur_by_label["低温水网网损量"]["unit"] == "GJ" and cur_by_label["低温水网网损量"]["value"] == -460.0
    assert peer_by_label["低温水网网损量"]["unit"] == "GJ" and peer_by_label["低温水网网损量"]["value"] == -1572.0
