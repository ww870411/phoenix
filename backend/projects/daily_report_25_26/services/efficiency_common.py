"""能效表共用的日期定位、逐项取值与跳过统计。"""

import calendar
import io
import math
import re
from datetime import date, datetime
from enum import Enum

import openpyxl
from openpyxl.utils.datetime import from_excel


class Skip(Enum):
    BLANK = "blank"
    INVALID = "invalid"


# 仅限以下新增指标允许在导入能效报表与普通日报提交时写入同期值（其余指标同期值仍严格只读）。
PEER_EDITABLE_EFFICIENCY_ITEMS = frozenset({
    ("BeiHai_co_generation_Sheet", "amount_first_station_heat_supply"),
    ("BeiHai_water_boiler_Sheet", "amount_first_station_heat_supply"),
    ("XiangHai_Sheet", "amount_first_station_heat_supply"),
    ("XiangHai_Sheet", "amount_low_vacuum_heat_supply"),
    ("GongRe_Sheet", "amount_steam_network_loss"),
    ("GongRe_Sheet", "amount_high_temp_water_network_loss"),
    ("GongRe_Sheet", "amount_low_temp_water_network_loss"),
})


def _header_date(value, target, epoch):
    """完整日期必须年月日一致。旧版纯日号只在已严格匹配的月表中解释。"""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    try:
        if re.fullmatch(r"\d{1,2}日?", text):
            return target.replace(day=int(text.rstrip("日")))
        if isinstance(value, (int, float)) or re.fullmatch(r"\d{5}(?:\.0+)?", text):
            parsed = from_excel(float(value), epoch)
            return parsed.date() if isinstance(parsed, datetime) else None
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y年%m月%d日"):
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                continue
    except (ValueError, OverflowError):
        return None
    return None


class EfficiencyDay:
    def __init__(self, file_bytes, biz_date, prefix, header_row):
        try:
            self.date = datetime.strptime(biz_date.strip(), "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValueError("无效的业务日期，应为 YYYY-MM-DD") from exc
        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
        year, month = self.date.year, self.date.month
        pattern = rf"(?:{prefix})?{year}(?:[.-]0?{month}|年0?{month}月)"
        names = [name for name in wb.sheetnames if re.fullmatch(pattern, name.strip())]
        if len(names) != 1:
            raise ValueError(f"{year}年{month}月匹配到 {len(names)} 张月表，请核对工作表名称")
        self.ws = wb[names[0]]
        # 三家日数据均从 C 列起，排除短月预留列、月累计和北海 AI 等辅助列。
        days = calendar.monthrange(year, month)[1]
        matches = [
            col for col in range(3, 3 + days)
            if _header_date(self.ws.cell(header_row, col).value, self.date, wb.epoch) == self.date
        ]
        if len(matches) != 1:
            raise ValueError(f"工作表【{self.ws.title}】中 {self.date} 匹配到 {len(matches)} 个日期列，请核对表头")
        self.col = matches[0]

    def number(self, row, divisor=1):
        """保留有效的零和负数，缺失与异常在单位换算前分流。"""
        value = self.ws.cell(row, self.col).value
        if value is None or not str(value).strip():
            return Skip.BLANK
        text = str(value).strip()
        if "," in text and not re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", text):
            return Skip.INVALID
        try:
            number = float(text.replace(",", ""))
        except ValueError:
            return Skip.INVALID
        if not math.isfinite(number):
            return Skip.INVALID
        return round(round(number, 4) / divisor, 4)

    def sum_numbers(self, *rows, divisor=1):
        """对多个物理行求和；任一行异常则跳过，全部空白则跳过，部分空白按 0 累加。"""
        values = [self.number(row) for row in rows]
        if Skip.INVALID in values:
            return Skip.INVALID
        valid = [value for value in values if value is not Skip.BLANK]
        if not valid:
            return Skip.BLANK
        return round(round(sum(valid), 4) / divisor, 4)

    def equipment(self, row, *, steam=False):
        """不根据空白推断停机，也不据此屏蔽同日其他指标。"""
        value = self.ws.cell(row, self.col).value
        text = "" if value is None else str(value).strip()
        if not text:
            result = Skip.BLANK
        elif re.fullmatch(r"0(?:\.0+)?|无|(?:水炉|燃气炉|天然气炉|机组)?(?:停|停运|全停|全部停运)", text):
            result = 0
        elif "停" in text or not re.search(r"[炉机]" if steam else r"炉", text):
            # 混合启停说明无法直接通过编号计数，不猜测台数。
            result = Skip.INVALID
        else:
            def count(kind):
                match = re.search(r"([^机炉]*)" + kind, text)
                if not match:
                    return 0
                return len(re.findall(r"\d+", match[1])) or Skip.INVALID

            return (count("炉"), count("机")) if steam else count("炉")
        return (result, result) if steam else result

    def result(self, sheets):
        """旧客户端也只收到可写入的 cells，跳过项单独返回。"""
        data, skipped = {}, []
        for key, (name, candidates) in sheets.items():
            cells = []
            for cell in candidates:
                value = cell["value"]
                if isinstance(value, Skip):
                    skipped.append({
                        "sheet_key": key, "sheet_name": name, "row_label": cell["row_label"],
                        "sub_label": cell.get("sub_label"), "period": cell.get("period", "current"),
                        "reason": value.value,
                    })
                else:
                    cells.append(cell)
            data[key] = {"sheet_name": name, "matched_count": len(cells), "cells": cells}
        values = [c["value"] for sheet in data.values() for c in sheet["cells"]]
        blanks = sum(item["reason"] == "blank" for item in skipped)
        invalid = len(skipped) - blanks
        message = f"{self.date} 识别有效指标 {len(values)} 项，空白跳过 {blanks} 项，异常跳过 {invalid} 项。"
        if not any(values):
            message += "未识别到非零值，请核对当日原表。"
        return {
            "ok": True, "biz_date": self.date.isoformat(), "sheet_name": self.ws.title,
            "day": self.date.day, "data": data,
            "summary": {
                "total_matched": len(values), "skipped": skipped, "blank_count": blanks,
                "invalid_count": invalid, "all_zero_or_empty": not any(values), "message": message,
            },
        }
