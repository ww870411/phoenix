-- 为 paln_and_real_month_data 补齐 26-27 供暖期（2026-10-01 ~ 2027-04-01）
-- 庄河环海（ZhuangHe）、研究院（YanJiuYuan）的「站内耗热量」月度计划值（等于对应供热量月计划）。
-- 25-26 供暖期供热公司（GongRe）无该项月计划，故本次不插入历史季，避免集团汇总仅含庄河与研究院而失真。
-- 脚本具备幂等性（WHERE NOT EXISTS），重复执行不会产生重复行。

BEGIN;

INSERT INTO public.paln_and_real_month_data (
    company,
    company_cn,
    item,
    item_cn,
    unit,
    period,
    value,
    type
)
SELECT
    src.company,
    src.company_cn,
    'consumption_station_heat' AS item,
    '站内耗热量' AS item_cn,
    COALESCE(src.unit, 'GJ') AS unit,
    src.period,
    src.value,
    'plan' AS type
FROM public.paln_and_real_month_data AS src
WHERE src.company IN ('ZhuangHe', 'YanJiuYuan')
  AND src.item = 'amount_heat_supply'
  AND src.type = 'plan'
  AND src.period BETWEEN '2026-10-01' AND '2027-04-01'
  AND NOT EXISTS (
      SELECT 1
      FROM public.paln_and_real_month_data AS dst
      WHERE dst.company = src.company
        AND dst.item = 'consumption_station_heat'
        AND dst.type = 'plan'
        AND dst.period = src.period
  )
ORDER BY src.company, src.period;

COMMIT;
