"""
供热公司能效分析表（Excel）解析服务
原则上仅抽取【本期】生产数据，严禁触碰其他指标同期值。
唯一例外：新增指标「汽网网损量」「高温水网网损量」「低温水网网损量」同时抽取本期（52/57/62）与同期（51/56/61）。
对应生产日报子表：
1. GongRe_Sheet: 5.供热公司表
2. GongRe_branches_detail_Sheet: 6.供热公司分中心明细表（10个分中心换热站补水量）
"""

from typing import Any, Dict

from .efficiency_common import EfficiencyDay


def parse_gongre_efficiency_excel(file_bytes: bytes, biz_date_str: str) -> Dict[str, Any]:
    """仅提取供热业务日的本期指标，空白和错误不改写日报。"""
    day = EfficiencyDay(file_bytes, biz_date_str, "供热", 2)
    get_num = day.number
    ws = day.ws
    station_power_wan_kwh = get_num(29, divisor=10000)

    # 补水量：
    # Row 24: 耗水总量 -> 日报系统【耗水量】
    # Row 23: 2026年电厂侧 -> 日报系统【其中：电厂一次网补水量】
    # Row 22: 2026年站内 -> 日报系统【其中：换热站补水量】
    water_total = get_num(24)
    water_plant_side = get_num(23)
    water_station = get_num(22)

    # 气温：
    # Row 6: 2026 当日最低温度
    # Row 7: 2026 当日最高温度
    temp_min = get_num(6)
    temp_max = get_num(7)

    gongre_cells = [
        {"row_label": "网口供热量", "unit": "GJ", "value": get_num(10)},
        # 高温水销售量无对应来源，保留日报原值。
        {"row_label": "售汽量", "unit": "吨", "value": get_num(40)},
        {"row_label": "耗水量", "unit": "吨", "value": water_total},
        {"row_label": "其中：电厂一次网补水量", "unit": "吨", "value": water_plant_side},
        {"row_label": "其中：换热站补水量", "unit": "吨", "value": water_station},
        {"row_label": "外购电量", "unit": "万kWh", "value": station_power_wan_kwh},
        {"row_label": "其中：换热站外购电量", "unit": "万kWh", "value": station_power_wan_kwh},
        {"row_label": "站内耗热量", "unit": "GJ", "value": get_num(15)},
        {"row_label": "汽网网损量", "unit": "吨", "value": get_num(52)},       # Row 52: 2026年 汽网网损量(T)
        {"row_label": "汽网网损量", "unit": "吨", "period": "peer", "value": get_num(51)},  # Row 51: 2025年 同期汽网网损量(T)
        {"row_label": "高温水网网损量", "unit": "GJ", "value": get_num(57)},   # Row 57: 2026年 高温水网网损量(GJ)
        {"row_label": "高温水网网损量", "unit": "GJ", "period": "peer", "value": get_num(56)},  # Row 56: 2025年 同期高温水网网损量(GJ)
        {"row_label": "低温水网网损量", "unit": "GJ", "value": get_num(62)},   # Row 62: 2026年 低温水网网损量(GJ)
        {"row_label": "低温水网网损量", "unit": "GJ", "period": "peer", "value": get_num(61)},  # Row 61: 2025年 同期低温水网网损量(GJ)
        # 售高温水收入与售汽收入遵循业务要求不做自动识别，留空
        {"row_label": "日最高气温", "unit": "℃", "value": temp_max},
        {"row_label": "日最低气温", "unit": "℃", "value": temp_min},
    ]

    # === 表 6: 供热公司分中心明细表 (GongRe_branches_detail_Sheet) ===
    # 动态扫描能效报表下部列出各中心简称、指标名为“耗水量”的行（如“华乐  耗水量（吨）”）
    # 在分中心明细表中对应指标“其中：换热站补水量”
    # 分中心明细表列定义：c0=项目, c1=中心, c2=计量单位, c3=(本期日), c4=(同期日), c5=解释说明
    center_definitions = [
        ("华乐中心", "华乐", 188),
        ("东港中心", "东港", 189),
        ("春海中心", "春海", 190),
        ("中山中心", "中山", 191),
        ("北岗中心", "北岗", 192),
        ("双兴中心", "双兴", 193),
        ("香炉礁中心", "香炉礁", 194),
        ("兴工中心", "兴工", 195),
        ("大纺中心", "大纺", 196),
        ("管网中心", "管网", 197),
    ]

    # 动态嗅探定位行号，优先使用动态匹配到的行号，以默认行号兜底
    dynamic_branch_rows = {}
    for r in range(150, ws.max_row + 1):
        a_val = str(ws.cell(r, 1).value or '')
        if '耗水' in a_val:
            for full_name, short_name, _ in center_definitions:
                if short_name in a_val and full_name not in dynamic_branch_rows:
                    dynamic_branch_rows[full_name] = r
                    break

    branches_cells = []
    for full_name, short_name, default_row in center_definitions:
        row_idx = dynamic_branch_rows.get(full_name, default_row)
        val = get_num(row_idx)
        branches_cells.append({
            "row_label": "其中：换热站补水量",
            "sub_label": full_name,
            "unit": "吨",
            "col_index": 3,  # 本期日所在列索引为 3
            "value": val,
        })

    return day.result({
        "GongRe_Sheet": ("5.供热公司表", gongre_cells),
        "GongRe_branches_detail_Sheet": ("6.供热公司分中心明细表", branches_cells),
    })
