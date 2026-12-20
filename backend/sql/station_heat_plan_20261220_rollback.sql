-- 回滚脚本：删除由 station_heat_plan_20261220.sql 补齐的
-- 26-27 供暖期（2026-10-01 ~ 2027-04-01）庄河环海、研究院「站内耗热量」月度计划行。

BEGIN;

DELETE FROM public.paln_and_real_month_data
WHERE company IN ('ZhuangHe', 'YanJiuYuan')
  AND item = 'consumption_station_heat'
  AND type = 'plan'
  AND period BETWEEN '2026-10-01' AND '2027-04-01';

COMMIT;
