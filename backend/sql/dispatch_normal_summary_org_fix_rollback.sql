-- 回滚 dispatch_normal_summary_org_fix.sql
-- 仅精确匹配本次修正涉及的 32 个业务日及无主体全网“运行正常”汇总记录，
-- 将 responsible_org 从 '' 恢复回 '北海电厂'（及 routine: 前缀恢复为 北海电厂:）。
-- 兼容部分历史行 log_items_json 为 JSON 对象的情况（仅处理数组型列）。

BEGIN;

UPDATE public.dispatch_daily_reports AS t
SET
    operations_and_tickets = CASE
        WHEN jsonb_typeof(t.operations_and_tickets) = 'array' THEN (
            SELECT COALESCE(jsonb_agg(
                CASE
                    WHEN COALESCE(elem->>'responsible_org', '') = ''
                     AND COALESCE(elem->>'time', '') = ''
                     AND COALESCE(elem->>'is_ticket', 'false') = 'false'
                     AND btrim(COALESCE(elem->>'raw_description', '')) ~ '^(各)?(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备)([、，,及和与[:space:]]*(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备))*[[:space:]]*(运行正常|正常运行|无异常)[。.]?$'
                    THEN elem || jsonb_build_object('responsible_org', '北海电厂') ||
                        CASE
                            WHEN (elem->>'source_group') LIKE 'routine:%'
                            THEN jsonb_build_object('source_group', '北海电厂:' || split_part(elem->>'source_group', ':', 2))
                            ELSE '{}'::jsonb
                        END
                    ELSE elem
                END
                ORDER BY ord
            ), '[]'::jsonb)
            FROM jsonb_array_elements(t.operations_and_tickets) WITH ORDINALITY AS arr(elem, ord)
        )
        ELSE t.operations_and_tickets
    END,
    log_items_json = CASE
        WHEN jsonb_typeof(t.log_items_json) = 'array' THEN (
            SELECT COALESCE(jsonb_agg(
                CASE
                    WHEN COALESCE(elem->>'responsible_org', '') = ''
                     AND COALESCE(elem->>'time', '') = ''
                     AND COALESCE(elem->>'is_ticket', 'false') = 'false'
                     AND btrim(COALESCE(elem->>'raw_description', '')) ~ '^(各)?(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备)([、，,及和与[:space:]]*(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备))*[[:space:]]*(运行正常|正常运行|无异常)[。.]?$'
                    THEN elem || jsonb_build_object('responsible_org', '北海电厂') ||
                        CASE
                            WHEN (elem->>'source_group') LIKE 'routine:%'
                            THEN jsonb_build_object('source_group', '北海电厂:' || split_part(elem->>'source_group', ':', 2))
                            ELSE '{}'::jsonb
                        END
                    ELSE elem
                END
                ORDER BY ord
            ), '[]'::jsonb)
            FROM jsonb_array_elements(t.log_items_json) WITH ORDINALITY AS arr(elem, ord)
        )
        ELSE t.log_items_json
    END,
    updated_at = CURRENT_TIMESTAMP
WHERE t.project_key = 'daily_report_25_26'
  AND t.biz_date = ANY(ARRAY[
      DATE '2025-11-12', DATE '2025-12-02', DATE '2025-12-06', DATE '2025-12-07',
      DATE '2025-12-08', DATE '2025-12-09', DATE '2025-12-12', DATE '2025-12-16',
      DATE '2025-12-17', DATE '2025-12-21', DATE '2025-12-28', DATE '2026-01-13',
      DATE '2026-01-18', DATE '2026-01-19', DATE '2026-01-21', DATE '2026-01-28',
      DATE '2026-01-29', DATE '2026-02-12', DATE '2026-02-13', DATE '2026-02-16',
      DATE '2026-02-17', DATE '2026-02-20', DATE '2026-02-21', DATE '2026-02-23',
      DATE '2026-02-27', DATE '2026-02-28', DATE '2026-03-01', DATE '2026-03-03',
      DATE '2026-03-04', DATE '2026-03-08', DATE '2026-03-17', DATE '2026-03-30'
  ])
  AND (
      EXISTS (
          SELECT 1
          FROM jsonb_array_elements(
              CASE WHEN jsonb_typeof(t.operations_and_tickets) = 'array' THEN t.operations_and_tickets ELSE '[]'::jsonb END
          ) AS elem
          WHERE COALESCE(elem->>'responsible_org', '') = ''
            AND COALESCE(elem->>'time', '') = ''
            AND COALESCE(elem->>'is_ticket', 'false') = 'false'
            AND btrim(COALESCE(elem->>'raw_description', '')) ~ '^(各)?(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备)([、，,及和与[:space:]]*(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备))*[[:space:]]*(运行正常|正常运行|无异常)[。.]?$'
      )
      OR EXISTS (
          SELECT 1
          FROM jsonb_array_elements(
              CASE WHEN jsonb_typeof(t.log_items_json) = 'array' THEN t.log_items_json ELSE '[]'::jsonb END
          ) AS elem
          WHERE COALESCE(elem->>'responsible_org', '') = ''
            AND COALESCE(elem->>'time', '') = ''
            AND COALESCE(elem->>'is_ticket', 'false') = 'false'
            AND btrim(COALESCE(elem->>'raw_description', '')) ~ '^(各)?(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备)([、，,及和与[:space:]]*(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备))*[[:space:]]*(运行正常|正常运行|无异常)[。.]?$'
      )
  );

COMMIT;
