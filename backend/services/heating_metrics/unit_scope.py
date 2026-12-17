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
VALID_STOP_DENOM_MODES = ("end_period", "max", "min", "weighted")

DEFAULT_UNIT_SCOPE_CONFIG: Dict[str, Any] = {
    "mode": "normal",
    "cutoff_date": "",
    "stop_denom_mode": "end_period",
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

    denom_mode = str(raw.get("stop_denom_mode") or "end_period").strip()
    if denom_mode not in VALID_STOP_DENOM_MODES:
        denom_mode = "end_period"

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
    stop_denom_mode: str = "end_period",
    *,
    project_key: str = DEFAULT_PROJECT_KEY,
    updated_by: Optional[str] = None,
) -> Dict[str, Any]:
    """校验并原子保存集团口径三态配置到 project_settings.json。"""
    clean_mode = str(mode or "").strip()
    if clean_mode not in VALID_UNIT_SCOPE_MODES:
        raise ValueError(f"无效的口径模式: {mode}，仅支持 normal / stop_report / comparable")

    clean_denom = str(stop_denom_mode or "end_period").strip()
    if clean_denom not in VALID_STOP_DENOM_MODES:
        clean_denom = "end_period"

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
        """可比模式（不含北部三家单位）下全时段隐藏北部三家单位图形与名称；停报模式始终保留展示（>=T本期按0计）。"""
        return self.effective_mode == "comparable"

    def should_hide_north_three(self, anchor_date: Optional[date] = None) -> bool:
        """
        判定指定业务日展示视图中是否应隐藏北部三家单位：
        - 可比模式（不含北部三家单位）：全时段隐藏；
        - 停报模式与正常模式（含北部三家单位）：始终保留展示三家图形与名称（停报模式 >=T 新增数据及暖收入按0计）。
        """
        _ = anchor_date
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
        根据模式与窗口期末日期计算集团全口径供暖收费面积分母（停报模式统一以期末面积为准）：
        - normal / 停报模式同期：8 家总面积；
        - comparable：无论本期或同期一律 5 家总面积；
        - stop_report 本期：
          * 统计期末 end_date < T：8 家；
          * 统计期末 end_date >= T（含当日与跨 T 累计）：5 家。
        """
        if self.effective_mode == "comparable":
            return area_5
        if self.effective_mode == "normal" or is_peer:
            return area_8
        if self.cutoff_date is None or end_date is None:
            return area_8
        if end_date >= self.cutoff_date:
            return area_5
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


def normalize_north_three_scope(value: Optional[str]) -> Optional[str]:
    """规范化局部覆盖参数：支持三态 ('normal'/'stop_report'/'comparable') 及兼容二态 ('include'/'exclude')。"""
    clean = str(value or "").strip().lower()
    if clean in ("normal", "stop_report", "comparable", "include", "exclude"):
        return clean
    return None


def default_north_three_scope_for_mode(mode: Optional[str]) -> str:
    """根据全局三态模式计算数据看板/数据分析默认二态选项（正常/停报->include，可比->exclude）。"""
    clean = str(mode or "").strip().lower()
    return "exclude" if clean == "comparable" else "include"


def build_scope_signature(policy: UnitScopePolicy) -> str:
    """生成用于看板服务端缓存隔离的策略指纹（停报模式分母已统一按期末面积计算）。"""
    cutoff_str = policy.cutoff_date.isoformat() if policy.cutoff_date else ""
    return f"{policy.global_mode}|{policy.effective_mode}|{cutoff_str}|end_period"


def resolve_scope_policy(
    project_key: str = DEFAULT_PROJECT_KEY,
    *,
    north_three_scope: Optional[str] = None,
) -> UnitScopePolicy:
    """
    解析生效中的口径策略。
    north_three_scope 支持三态 ('normal' / 'stop_report' / 'comparable') 及兼容二态 ('include' / 'exclude')。
    """
    cfg = get_unit_scope_config(project_key)
    global_mode = cfg["mode"]
    cutoff_date = _parse_optional_date(cfg.get("cutoff_date"))
    denom_mode = cfg["stop_denom_mode"]

    normalized_scope = normalize_north_three_scope(north_three_scope)
    effective_mode = global_mode
    if normalized_scope == "normal":
        effective_mode = "normal"
    elif normalized_scope == "stop_report":
        effective_mode = "stop_report" if cutoff_date is not None else "normal"
    elif normalized_scope == "comparable":
        effective_mode = "comparable"
    elif normalized_scope == "exclude":
        effective_mode = "comparable"
    elif normalized_scope == "include":
        # 全局为可比模式时切回 include 等同停报模式（无 cutoff_date 时退回 normal）；全局为 normal/stop_report 时保持全局模式
        if global_mode == "comparable":
            effective_mode = "stop_report" if cutoff_date is not None else "normal"

    return UnitScopePolicy(
        global_mode=global_mode,
        effective_mode=effective_mode,
        cutoff_date=cutoff_date,
        stop_denom_mode=denom_mode,
    )
