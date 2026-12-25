"""
北海热电厂能效报表（Excel）解析服务
原则上仅抽取【本期】生产数据，严禁触碰其他指标同期值。
唯一例外：热电联产表新增指标「首站供热量」同时抽取本期（469+485+498）与同期（468+484+497）；水炉表新增指标「首站供热量」同时抽取本期（346）与同期（345）。
分别映射到生产日报的 3 张子表：
1. BeiHai_co_generation_Sheet: 1.北海热电厂（热电联产）表
2. BeiHai_water_boiler_Sheet: 2.北海热电厂（水炉）表
3. BeiHai_gas_boiler_Sheet: 3.北海热电厂（天然气炉）表
"""

from typing import Any, Dict

from .efficiency_common import EfficiencyDay


def parse_beihai_efficiency_excel(file_bytes: bytes, biz_date_str: str) -> Dict[str, Any]:
    """仅提取北海业务日的本期指标，空白和错误不改写日报。"""
    day = EfficiencyDay(file_bytes, biz_date_str, "北海", 1)
    get_current_num = day.number
    boiler_count, turbine_count = day.equipment(171, steam=True)

    co_gen_water = get_current_num(222) # Row 222: 2026 电厂耗水量
    co_gen_power = get_current_num(235) # Row 235: 2026 外购电量
    
    co_gen_cells = [
        {"row_label": "发电量", "unit": "万kWh", "value": get_current_num(174)},       # Row 174: 2026本期发电量
        {"row_label": "供热量", "unit": "GJ", "value": get_current_num(199)},         # Row 199: 2026本期供热量
        {"row_label": "供汽量", "unit": "吨", "value": get_current_num(194)},         # Row 194: 2026本期供汽量
        {"row_label": "首站供热量", "unit": "GJ", "value": day.sum_numbers(469, 485, 498)},  # Row 469(#1首站) + Row 485(#2首站) + Row 498(香水湾)
        {"row_label": "首站供热量", "unit": "GJ", "period": "peer", "value": day.sum_numbers(468, 484, 497)},  # 同期：Row 468 + Row 484 + Row 497
        {"row_label": "售电量", "unit": "万kWh", "value": get_current_num(179)},       # Row 179: 2026本期上网供电量
        {"row_label": "原煤耗量", "unit": "吨", "value": get_current_num(204)},       # Row 204: 2026本期耗原煤量
        {"row_label": "标煤耗量", "unit": "吨", "value": get_current_num(209)},       # Row 209: 2026本期耗标煤量
        {"row_label": "耗水量", "unit": "吨", "value": co_gen_water},
        {"row_label": "其中：电厂耗水量", "unit": "吨", "value": co_gen_water},
        {"row_label": "外购电量", "unit": "万kWh", "value": co_gen_power},
        {"row_label": "其中：电厂外购电量", "unit": "万kWh", "value": co_gen_power},
        {"row_label": "耗酸量", "unit": "吨", "value": get_current_num(252)},         # Row 252: 2026本期耗酸量
        {"row_label": "耗碱量", "unit": "吨", "value": get_current_num(257)},         # Row 257: 2026本期耗碱量
        {"row_label": "耗油量", "unit": "吨", "value": get_current_num(230)},         # Row 230: 2026本期耗柴油量
        {"row_label": "耗氨水量", "unit": "吨", "value": get_current_num(247)},       # Row 247: 2026本期氨水
        {"row_label": "耗石灰石粉量", "unit": "吨", "value": get_current_num(242)},   # Row 242: 2026本期石灰石
        {"row_label": "运行汽炉数", "unit": "台", "value": boiler_count},
        {"row_label": "运行汽轮机数", "unit": "台", "value": turbine_count},
    ]

    # === 表 2: 水炉表 (BeiHai_water_boiler_Sheet) ===
    # 严格使用 2026 本期物理行号：
    water_boiler_count = day.equipment(343)

    wb_heat = get_current_num(346)  # Row 346: 2026本期炉侧供热量
    wb_water = get_current_num(366) # Row 366: 2026 水炉耗水量
    # 注：能效分析表中水炉 Row 379 为“耗电量”，与日报“外购电量 / 其中：电厂外购电量”口径不同，此处不做自动识别，保持留空

    water_boiler_cells = [
        {"row_label": "供热量", "unit": "GJ", "value": wb_heat},                     # Row 346: 2026本期炉侧供热量
        {"row_label": "首站供热量", "unit": "GJ", "value": wb_heat},                  # 与供热量联动相等
        {"row_label": "首站供热量", "unit": "GJ", "period": "peer", "value": get_current_num(345)},  # Row 345: 2025 同期水炉炉侧供热量
        {"row_label": "原煤耗量", "unit": "吨", "value": get_current_num(351)},       # Row 351: 2026本期耗原煤量
        {"row_label": "标煤耗量", "unit": "吨", "value": get_current_num(356)},       # Row 356: 2026本期耗标煤量
        {"row_label": "耗水量", "unit": "吨", "value": wb_water},
        {"row_label": "其中：电厂耗水量", "unit": "吨", "value": wb_water},
        # 水炉耗酸量、耗碱量没有来源，保留日报原值。
        {"row_label": "耗油量", "unit": "吨", "value": get_current_num(374)},         # Row 374: 2026本期耗柴油量
        {"row_label": "耗氨水量", "unit": "吨", "value": get_current_num(389)},       # Row 389: 2026本期氨水
        {"row_label": "耗石灰石粉量", "unit": "吨", "value": get_current_num(384)},   # Row 384: 2026本期石灰石
        {"row_label": "运行水炉数", "unit": "台", "value": water_boiler_count},
    ]

    # === 表 3: 天然气炉表 (BeiHai_gas_boiler_Sheet) ===
    # 严格使用燃气炉本期物理行号：
    gas_boiler_count = day.equipment(429)

    gas_water = get_current_num(438) # Row 438: 燃气炉耗水量
    gas_power = get_current_num(441) # Row 441: 燃气炉耗电量
    
    gas_boiler_cells = [
        {"row_label": "供热量", "unit": "GJ", "value": get_current_num(435)},         # Row 435: 燃气炉供热量
        {"row_label": "供汽量", "unit": "吨", "value": get_current_num(432)},         # Row 432: 燃气炉供汽量
        {"row_label": "耗天然气量", "unit": "m³", "value": get_current_num(444)},       # Row 444: 燃气炉耗天然气量
        {"row_label": "耗水量", "unit": "吨", "value": gas_water},
        {"row_label": "其中：电厂耗水量", "unit": "吨", "value": gas_water},
        {"row_label": "外购电量", "unit": "万kWh", "value": gas_power},
        {"row_label": "其中：电厂外购电量", "unit": "万kWh", "value": gas_power},
        {"row_label": "运行天然气炉数", "unit": "台", "value": gas_boiler_count},
    ]

    return day.result({
        "BeiHai_co_generation_Sheet": ("1.北海热电厂（热电联产）表", co_gen_cells),
        "BeiHai_water_boiler_Sheet": ("2.北海热电厂（水炉）表", water_boiler_cells),
        "BeiHai_gas_boiler_Sheet": ("3.北海热电厂（天然气炉）表", gas_boiler_cells),
    })
