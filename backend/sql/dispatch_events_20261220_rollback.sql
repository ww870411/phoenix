-- 仅在需要撤销本次修正时整体执行。保留备份供审计，已还原的日期可安全重复检查。
BEGIN;
SET LOCAL lock_timeout = '5s';
DO $undo$
DECLARE
    saved record;
    current_row record;
    checked integer := 0;
    restored integer := 0;
BEGIN
    FOR saved IN SELECT * FROM public.dispatch_events_backup_20261220
                 WHERE project_key = 'daily_report_25_26' ORDER BY biz_date
    LOOP
        SELECT operations_and_tickets, log_items_json, updated_at INTO STRICT current_row
        FROM public.dispatch_daily_reports
        WHERE project_key = saved.project_key AND biz_date = saved.biz_date FOR UPDATE;
        checked := checked + 1;
        IF current_row.operations_and_tickets IS DISTINCT FROM current_row.log_items_json THEN
            RAISE EXCEPTION '% 的两个事件字段版本不一致，停止回滚', saved.biz_date;
        END IF;
        IF current_row.operations_and_tickets = saved.original_events THEN CONTINUE; END IF;
        IF current_row.operations_and_tickets IS DISTINCT FROM saved.repaired_events THEN
            RAISE EXCEPTION '% 修正后又有事件变动，停止回滚', saved.biz_date;
        END IF;
        UPDATE public.dispatch_daily_reports
        SET operations_and_tickets = saved.original_events, log_items_json = saved.original_events,
            updated_at = CASE WHEN updated_at = saved.backed_up_at THEN saved.original_updated_at ELSE now() END
        WHERE project_key = saved.project_key AND biz_date = saved.biz_date;
        IF NOT FOUND THEN RAISE EXCEPTION '% 回滚失败', saved.biz_date; END IF;
        restored := restored + 1;
    END LOOP;
    IF checked <> 31 OR (
        SELECT count(*) FROM public.dispatch_events_backup_20261220 b
        JOIN public.dispatch_daily_reports r USING (project_key, biz_date)
        WHERE b.project_key = 'daily_report_25_26' AND r.operations_and_tickets = b.original_events
          AND r.log_items_json = b.original_events
    ) <> 31 THEN
        RAISE EXCEPTION '未通过 31 天回滚复核';
    END IF;
    RAISE NOTICE '复核 % 天，实际还原 % 天', checked, restored;
END
$undo$;
COMMIT;
