-- 修正存量全网例行“运行正常”汇总记录被默认归入“北海电厂”的问题（共 32 天）
-- 仅精确匹配 project_key = 'daily_report_25_26'、无时刻、非工作票、
-- responsible_org = '北海电厂' 且 raw_description 为无主体全网“运行正常”汇总表述的记录。
-- 兼容部分历史行 log_items_json 为 JSON 对象的情况（仅处理数组型列）。
-- 脚本具备幂等性：重复执行不会产生二次修改或副作用。

BEGIN;

UPDATE public.dispatch_daily_reports AS t
SET
    operations_and_tickets = CASE
        WHEN jsonb_typeof(t.operations_and_tickets) = 'array' THEN (
            SELECT COALESCE(jsonb_agg(
                CASE
                    WHEN elem->>'responsible_org' = '北海电厂'
                     AND COALESCE(elem->>'time', '') = ''
                     AND COALESCE(elem->>'is_ticket', 'false') = 'false'
                     AND btrim(COALESCE(elem->>'raw_description', '')) ~ '^(各)?(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备)([、，,及和与[:space:]]*(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备))*[[:space:]]*(运行正常|正常运行|无异常)[。.]?$'
                    THEN elem || jsonb_build_object('responsible_org', '') ||
                        CASE
                            WHEN (elem->>'source_group') LIKE '北海电厂:%'
                            THEN jsonb_build_object('source_group', 'routine:' || split_part(elem->>'source_group', ':', 2))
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
                    WHEN elem->>'responsible_org' = '北海电厂'
                     AND COALESCE(elem->>'time', '') = ''
                     AND COALESCE(elem->>'is_ticket', 'false') = 'false'
                     AND btrim(COALESCE(elem->>'raw_description', '')) ~ '^(各)?(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备)([、，,及和与[:space:]]*(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备))*[[:space:]]*(运行正常|正常运行|无异常)[。.]?$'
                    THEN elem || jsonb_build_object('responsible_org', '') ||
                        CASE
                            WHEN (elem->>'source_group') LIKE '北海电厂:%'
                            THEN jsonb_build_object('source_group', 'routine:' || split_part(elem->>'source_group', ':', 2))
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
  AND (
      EXISTS (
          SELECT 1
          FROM jsonb_array_elements(
              CASE WHEN jsonb_typeof(t.operations_and_tickets) = 'array' THEN t.operations_and_tickets ELSE '[]'::jsonb END
          ) AS elem
          WHERE elem->>'responsible_org' = '北海电厂'
            AND COALESCE(elem->>'time', '') = ''
            AND COALESCE(elem->>'is_ticket', 'false') = 'false'
            AND btrim(COALESCE(elem->>'raw_description', '')) ~ '^(各)?(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备)([、，,及和与[:space:]]*(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备))*[[:space:]]*(运行正常|正常运行|无异常)[。.]?$'
      )
      OR EXISTS (
          SELECT 1
          FROM jsonb_array_elements(
              CASE WHEN jsonb_typeof(t.log_items_json) = 'array' THEN t.log_items_json ELSE '[]'::jsonb END
          ) AS elem
          WHERE elem->>'responsible_org' = '北海电厂'
            AND COALESCE(elem->>'time', '') = ''
            AND COALESCE(elem->>'is_ticket', 'false') = 'false'
            AND btrim(COALESCE(elem->>'raw_description', '')) ~ '^(各)?(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备)([、，,及和与[:space:]]*(热源厂|高温水网|低温水网|蒸汽管网|蒸汽网|管网|系统|设备))*[[:space:]]*(运行正常|正常运行|无异常)[。.]?$'
      )
  );

COMMIT;
