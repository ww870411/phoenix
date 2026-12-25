"""
香海热电厂能效分析表（Excel）解析服务
原则上仅抽取【本期】生产数据，严禁触碰其他指标同期值。
唯一例外：新增指标「首站供热量」「低真空供热量」同时抽取本期（347/55）与同期（346/54）。
对应生产日报子表：
XiangHai_Sheet: 4.香海热电厂表
"""

from typing import Any, Dict

from .efficiency_common import EfficiencyDay


def parse_xianghai_efficiency_excel(file_bytes: bytes, biz_date_str: str) -> Dict[str, Any]:
    """仅提取香海业务日的本期指标，空白和错误不改写日报。"""
    day = EfficiencyDay(file_bytes, biz_date_str, "香海", 2)
    get_num = day.number
    boiler_count, turbine_count = day.equipment(10, steam=True)
    power_wan_kwh = get_num(89, divisor=10000)

    # 耗水量说明：
    # Row 73 为自来水量 -> 对应日报系统【耗水量】
    # Row 76 为电厂耗水量 -> 对应日报系统【其中：电厂耗水量】
    water_total = get_num(73)
    water_plant = get_num(76)

    cells = [
        {"row_label": "发电量", "unit": "万kWh", "value": get_num(13)},
        {"row_label": "供热量", "unit": "GJ", "value": get_num(50)},
        {"row_label": "供汽量", "unit": "吨", "value": get_num(43)},
        {"row_label": "首站供热量", "unit": "GJ", "value": get_num(347)},      # Row 347: 2026 香海高温水首站供热量
        {"row_label": "首站供热量", "unit": "GJ", "period": "peer", "value": get_num(346)},  # Row 346: 2025 同期首站供热量
        {"row_label": "低真空供热量", "unit": "GJ", "value": get_num(55)},     # Row 55: 2026 低真空供热总量
        {"row_label": "低真空供热量", "unit": "GJ", "period": "peer", "value": get_num(54)},  # Row 54: 2025 同期低真空供热总量
        {"row_label": "售电量", "unit": "万kWh", "value": get_num(28)},
        {"row_label": "原煤耗量", "unit": "吨", "value": get_num(58)},
        {"row_label": "标煤耗量", "unit": "吨", "value": get_num(63)},
        {"row_label": "耗水量", "unit": "吨", "value": water_total},
        {"row_label": "其中：电厂耗水量", "unit": "吨", "value": water_plant},
        {"row_label": "外购电量", "unit": "万kWh", "value": power_wan_kwh},
        {"row_label": "其中：电厂外购电量", "unit": "万kWh", "value": power_wan_kwh},
        {"row_label": "耗酸量", "unit": "吨", "value": get_num(109)},
        {"row_label": "耗碱量", "unit": "吨", "value": get_num(114)},
        {"row_label": "耗油量", "unit": "吨", "value": get_num(84)},
        {"row_label": "耗氨水量", "unit": "吨", "value": get_num(94)},
        {"row_label": "耗石灰石粉量", "unit": "吨", "value": get_num(99)},
        {"row_label": "运行汽炉数", "unit": "台", "value": boiler_count},
        {"row_label": "运行汽轮机数", "unit": "台", "value": turbine_count},
    ]

    return day.result({
        "XiangHai_Sheet": ("4.香海热电厂表", cells),
    })
