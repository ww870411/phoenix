# -*- coding: utf-8 -*-
"""
北部三家单位（金州、北方、金普）集团口径三态模式管理与共享规则引擎。

不修改底层数据库表结构及历史数据，通过读取 project_settings.json 中的 unit_scope 节点，
为大盘计算、多维分析、每日简报、动态计划、标煤进度、周期汇报、补水哑铃图及填报审批流
提供统一口径判断。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Dict, Optional, Tuple

from backend.services.auth_manager import EAST_8
from backend.services.project_settings import (
    DEFAULT_PROJECT_KEY,
    get_settings_section,
    update_settings_section,
)

NORTH_THREE_COMPANIES: Tuple[str, ...] = ("JinZhou", "BeiFang", "JinPu")
NORTH_THREE_SET = frozenset(NORTH_THREE_COMPANIES)
NORTH_THREE_CN: Dict[str, str] = {
    "JinZhou": "金州热电",
    "BeiFang": "北方热电",
    "JinPu": "金普热电",
}

RETAINED_GROUP_COMPANIES: Tuple[str, ...] = (
    "BeiHai",
    "XiangHai",
    "GongRe",
    "ZhuangHe",
    "YanJiuYuan",
)
ALL_GROUP_COMPANIES: Tuple[str, ...] = (
    "BeiHai",
    "XiangHai",
    "GongRe",
    "JinZhou",
    "BeiFang",
    "JinPu",
    "ZhuangHe",
    "YanJiuYuan",
)

RETAINED_COAL_COMPANIES: Tuple[str, ...] = ("BeiHai", "XiangHai", "ZhuangHe")
ALL_COAL_COMPANIES: Tuple[str, ...] = (
    "BeiHai",
    "XiangHai",
    "JinZhou",
    "BeiFang",
    "JinPu",
    "ZhuangHe",
)

RETAINED_ZHANGTUN_BASE_COMPANIES: Tuple[str, ...] = ("BeiHai", "XiangHai", "GongRe")
ALL_ZHANGTUN_BASE_COMPANIES: Tuple[str, ...] = (
    "BeiHai",
    "XiangHai",
    "GongRe",
    "JinZhou",
    "BeiFang",
    "JinPu",
)

NORTH_THREE_BASIC_SHEETS = frozenset({"JinZhou_Sheet", "BeiFang_Sheet", "JinPu_Sheet"})
NORTH_THREE_APPROVAL_SHEETS = frozenset(
    {"JinZhou_approval_Sheet", "BeiFang_approval_Sheet", "JinPu_approval_Sheet"}
)
NORTH_THREE_CONSTANT_SHEETS = frozenset(
    {"JinZhou_constant_Sheet", "BeiFang_constant_Sheet", "JinPu_constant_Sheet"}
)

VALID_UNIT_SCOPE_MODES = ("normal", "stop_report", "comparable")
VALID_STOP_DENOM_MODES = ("max", "min", "weighted")

DEFAULT_UNIT_SCOPE_CONFIG: Dict[str, Any] = {
    "mode": "normal",
    "cutoff_date": "",
    "stop_denom_mode": "max",
    "updated_at": None,
    "updated_by": None,
}


def _parse_optional_date(raw_value: Any) -> Optional[date]:
    text_val = str(raw_value or "").strip()
    if not text_val:
        return None
    try:
        return date.fromisoformat(text_val[:10])
    except ValueError:
        return None


def get_unit_scope_config(project_key: str = DEFAULT_PROJECT_KEY) -> Dict[str, Any]:
    """读取并规范化当前项目的北部三家单位口径配置。"""
    raw = get_settings_section(
        "unit_scope",
        project_key=project_key,
        defaults=DEFAULT_UNIT_SCOPE_CONFIG,
    )
    mode = str(raw.get("mode") or "normal").strip()
    if mode not in VALID_UNIT_SCOPE_MODES:
        mode = "normal"

    denom_mode = str(raw.get("stop_denom_mode") or "max").strip()
    if denom_mode not in VALID_STOP_DENOM_MODES:
        denom_mode = "max"

    cutoff_dt = _parse_optional_date(raw.get("cutoff_date"))
    cutoff_str = cutoff_dt.isoformat() if cutoff_dt else ""
    if mode in ("stop_report", "comparable") and not cutoff_dt:
        # 缺少有效截断日期时安全回退正常模式，避免出现未定义截断边界。
        mode = "normal"

    return {
        "mode": mode,
        "cutoff_date": cutoff_str,
        "stop_denom_mode": denom_mode,
        "updated_at": raw.get("updated_at"),
        "updated_by": raw.get("updated_by"),
    }


def save_unit_scope_config(
    mode: str,
    cutoff_date: Optional[str] = None,
    stop_denom_mode: str = "max",
    *,
    project_key: str = DEFAULT_PROJECT_KEY,
    updated_by: Optional[str] = None,
) -> Dict[str, Any]:
    """校验并原子保存集团口径三态配置到 project_settings.json。"""
    clean_mode = str(mode or "").strip()
    if clean_mode not in VALID_UNIT_SCOPE_MODES:
        raise ValueError(f"无效的口径模式: {mode}，仅支持 normal / stop_report / comparable")

    clean_denom = str(stop_denom_mode or "max").strip()
    if clean_denom not in VALID_STOP_DENOM_MODES:
        raise ValueError(f"无效的分母模式: {stop_denom_mode}，仅支持 max / min / weighted")

    clean_cutoff = str(cutoff_date or "").strip()
    parsed_cutoff: Optional[date] = None
    if clean_cutoff:
        try:
            parsed_cutoff = date.fromisoformat(clean_cutoff[:10])
            clean_cutoff = parsed_cutoff.isoformat()
        except ValueError as exc:
            raise ValueError(f"截断生效日期格式错误: {cutoff_date}，须为 YYYY-MM-DD") from exc

    if clean_mode in ("stop_report", "comparable") and parsed_cutoff is None:
        raise ValueError("停报模式与可比模式均须指定有效的截断生效日期 T")

    payload = {
        "mode": clean_mode,
        "cutoff_date": clean_cutoff,
        "stop_denom_mode": clean_denom,
        "updated_at": datetime.now(tz=EAST_8).isoformat(),
        "updated_by": updated_by,
    }
    update_settings_section(
        "unit_scope",
        payload,
        project_key=project_key,
        defaults=DEFAULT_UNIT_SCOPE_CONFIG,
        replace=True,
    )
    return get_unit_scope_config(project_key)


@dataclass(frozen=True)
class UnitScopePolicy:
    """封装口径模式下的统一业务规则判定。"""

    global_mode: str
    effective_mode: str
    cutoff_date: Optional[date]
    stop_denom_mode: str

    @staticmethod
    def is_north_three(company: str) -> bool:
        return company in NORTH_THREE_SET

    @property
    def mode(self) -> str:
        return self.effective_mode

    @property
    def is_normal(self) -> bool:
        return self.effective_mode == "normal"

    @property
    def is_comparable(self) -> bool:
        return self.effective_mode == "comparable"

    @property
    def is_stop_report(self) -> bool:
        return self.effective_mode == "stop_report"

    @property
    def hide_north_three_in_display(self) -> bool:
        """可比模式下各展示与分析位置不再显示北部三家单位名字。"""
        return self.effective_mode == "comparable"

    def should_mask_raw_row(self, company: str, target_date: Optional[date]) -> bool:
        """
        判定指定单位在指定日期的底表填报/煤库记录是否应被屏蔽（截断不计入）：
        - 可比模式：全部日期均屏蔽；
        - 停报模式：target_date >= cutoff_date 时屏蔽（即使库里有误填数据也自动截断）。
        """
        if company not in NORTH_THREE_SET:
            return False
        if self.effective_mode == "comparable":
            return True
        if self.effective_mode == "stop_report" and self.cutoff_date is not None:
            if target_date is not None and target_date >= self.cutoff_date:
                return True
        return False

    def should_skip_entry_and_workflow(self, biz_date: Optional[date]) -> bool:
        """
        在停报模式或可比模式下，当业务日 >= T 时不再要求北部三家填报与审批；
        当查看 < T 的历史业务日时，保留历史填报与审批记录供查阅。
        """
        if self.global_mode not in ("stop_report", "comparable"):
            return False
        if self.cutoff_date is None or biz_date is None:
            return False
        return biz_date >= self.cutoff_date

    def active_group_companies(
        self,
        anchor_date: Optional[date] = None,
        *,
        is_peer: bool = False,
    ) -> Tuple[str, ...]:
        """返回集团汇总口径涉及的实体单位清单。"""
        if self.effective_mode == "comparable":
            return RETAINED_GROUP_COMPANIES
        if self.effective_mode == "stop_report" and not is_peer:
            if self.cutoff_date is not None and anchor_date is not None and anchor_date >= self.cutoff_date:
                return RETAINED_GROUP_COMPANIES
        return ALL_GROUP_COMPANIES

    def zhangtun_base_companies(
        self,
        anchor_date: Optional[date] = None,
        *,
        is_peer: bool = False,
    ) -> Tuple[str, ...]:
        """返回张屯口径原煤/标煤汇总中除庄河外的其余电厂清单。"""
        if self.effective_mode == "comparable":
            return RETAINED_ZHANGTUN_BASE_COMPANIES
        if self.effective_mode == "stop_report" and not is_peer:
            if self.cutoff_date is not None and anchor_date is not None and anchor_date >= self.cutoff_date:
                return RETAINED_ZHANGTUN_BASE_COMPANIES
        return ALL_ZHANGTUN_BASE_COMPANIES

    def clip_heating_income_window(
        self,
        company: str,
        start_date: date,
        end_date: date,
        *,
        is_peer: bool = False,
    ) -> Optional[Tuple[date, date]]:
        """
        计算暖收入按天分摊时的有效统计窗口：
        - 非北部三家：原样返回；
        - 可比模式：返回 None（无暖收入）；
        - 停报模式本期：仅保留 < T 的天数（>= T 不再分摊暖收入）。
        """
        if company not in NORTH_THREE_SET:
            return start_date, end_date
        if self.effective_mode == "comparable":
            return None
        if self.effective_mode == "stop_report" and not is_peer and self.cutoff_date is not None:
            clipped_end = min(end_date, self.cutoff_date - timedelta(days=1))
            if start_date > clipped_end:
                return None
            return start_date, clipped_end
        return start_date, end_date

    def group_area_for_window(
        self,
        area_8: float,
        area_5: float,
        start_date: Optional[date],
        end_date: Optional[date],
        *,
        is_peer: bool = False,
    ) -> float:
        """
        根据模式与窗口边界计算集团全口径供暖收费面积分母：
        - normal / 停报模式同期：8 家总面积；
        - comparable：无论本期或同期一律 5 家总面积；
        - stop_report 本期：
          * 全在 < T：8 家；
          * 全在 >= T（含 >= T 的单日窗口）：5 家；
          * 跨 T 多日累计：按 stop_denom_mode（max / min / weighted）计算。
        """
        if self.effective_mode == "comparable":
            return area_5
        if self.effective_mode == "normal" or is_peer:
            return area_8
        if self.cutoff_date is None or start_date is None or end_date is None:
            return area_8
        if end_date < self.cutoff_date:
            return area_8
        if start_date >= self.cutoff_date:
            return area_5

        # 跨 T 日窗口：start_date < T <= end_date
        if self.stop_denom_mode == "min":
            return area_5
        if self.stop_denom_mode == "weighted":
            days_before = (self.cutoff_date - start_date).days
            days_after = (end_date - self.cutoff_date).days + 1
            total_days = days_before + days_after
            if total_days > 0:
                return (days_before * area_8 + days_after * area_5) / total_days
        return area_8

    def should_use_retained_coal_plan_sum(self, month_start: date) -> bool:
        """
        标煤月计划分母（不修改数据库）：
        - comparable：所有月份均忽略原 Group 直报行，改为加总留存 5 家计划；
        - stop_report：若整月均在 >= T（例如 1 月及之后），忽略原 Group 行改为加总留存 5 家；
          跨 T 月（如 12 月）仍使用原 Group 计划。
        """
        if self.effective_mode == "comparable":
            return True
        if self.effective_mode == "stop_report" and self.cutoff_date is not None:
            return month_start >= self.cutoff_date
        return False


def resolve_scope_policy(
    project_key: str = DEFAULT_PROJECT_KEY,
    *,
    north_three_scope: Optional[str] = None,
) -> UnitScopePolicy:
    """
    解析生效中的口径策略。
    north_three_scope 支持 'include' / 'exclude'（用于数据分析页局部覆盖）。
    """
    cfg = get_unit_scope_config(project_key)
    global_mode = cfg["mode"]
    cutoff_date = _parse_optional_date(cfg.get("cutoff_date"))
    denom_mode = cfg["stop_denom_mode"]

    effective_mode = global_mode
    if north_three_scope == "exclude":
        effective_mode = "comparable"
    elif north_three_scope == "include":
        # 若全局为可比模式，局部切回“含北部三家单位”时，在 >= T 日期仍按 T 日截断（等同停报模式）
        if global_mode == "comparable":
            effective_mode = "stop_report"

    return UnitScopePolicy(
        global_mode=global_mode,
        effective_mode=effective_mode,
        cutoff_date=cutoff_date,
        stop_denom_mode=denom_mode,
    )
