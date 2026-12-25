-- 2026-12-25 调度时间轴综合修复回滚脚本
-- 从备份表 public.dispatch_daily_reports_backup_20261225 一键恢复受影响日期的 4 个 JSONB 字段及 updated_at
BEGIN;
UPDATE public.dispatch_daily_reports AS t
SET
    boiler_turbine_status = b.boiler_turbine_status,
    eqp_status_json = b.eqp_status_json,
    operations_and_tickets = b.operations_and_tickets,
    log_items_json = b.log_items_json,
    updated_at = b.updated_at
FROM public.dispatch_daily_reports_backup_20261225 AS b
WHERE t.project_key = b.project_key
  AND t.biz_date = b.biz_date;
COMMIT;
