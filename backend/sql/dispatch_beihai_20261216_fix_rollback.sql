-- 回滚脚本：将 2026-12-16 北海电厂调度日志从「#4汽炉按计划停炉。」恢复为「#1汽炉按计划停炉。」

BEGIN;

UPDATE public.dispatch_daily_reports AS t
SET
    operations_and_tickets = (
        SELECT jsonb_agg(
            CASE
                WHEN elem->>'responsible_org' = '北海电厂'
                 AND elem->>'source_group' = '北海电厂:1'
                 AND elem->>'raw_description' = '#4汽炉按计划停炉。'
                THEN elem || jsonb_build_object(
                    'raw_description', '#1汽炉按计划停炉。',
                    'source_description', '#1汽炉按计划停炉。'
                )
                ELSE elem
            END
            ORDER BY ord
        )
        FROM jsonb_array_elements(COALESCE(t.operations_and_tickets, '[]'::jsonb)) WITH ORDINALITY AS arr(elem, ord)
    ),
    log_items_json = (
        SELECT jsonb_agg(
            CASE
                WHEN elem->>'responsible_org' = '北海电厂'
                 AND elem->>'source_group' = '北海电厂:1'
                 AND elem->>'raw_description' = '#4汽炉按计划停炉。'
                THEN elem || jsonb_build_object(
                    'raw_description', '#1汽炉按计划停炉。',
                    'source_description', '#1汽炉按计划停炉。'
                )
                ELSE elem
            END
            ORDER BY ord
        )
        FROM jsonb_array_elements(COALESCE(t.log_items_json, '[]'::jsonb)) WITH ORDINALITY AS arr(elem, ord)
    ),
    updated_at = CURRENT_TIMESTAMP
WHERE t.project_key = 'daily_report_25_26'
  AND t.biz_date = DATE '2026-12-16'
  AND (
      EXISTS (
          SELECT 1
          FROM jsonb_array_elements(COALESCE(t.operations_and_tickets, '[]'::jsonb)) AS elem
          WHERE elem->>'responsible_org' = '北海电厂'
            AND elem->>'source_group' = '北海电厂:1'
            AND elem->>'raw_description' = '#4汽炉按计划停炉。'
      )
      OR EXISTS (
          SELECT 1
          FROM jsonb_array_elements(COALESCE(t.log_items_json, '[]'::jsonb)) AS elem
          WHERE elem->>'responsible_org' = '北海电厂'
            AND elem->>'source_group' = '北海电厂:1'
            AND elem->>'raw_description' = '#4汽炉按计划停炉。'
      )
  );

COMMIT;
