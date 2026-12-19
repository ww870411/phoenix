-- 生产调度历史事件修正，最后验证日期 2026-12-20。整体运行，脚本自行提交。
-- 仅针对 daily_report_25_26 经过核对的 31 天。首次执行需有 public 建表权限。
-- 每个日期的 JSON 键是原数组从 1 开始的序号，值是替换列表，空列表表示该片段已并入前文或为标题。
-- 原始数组版本、双字段一致性及条数均须匹配。任一不符时整批撤销，禁止为通过检查而跳过校验。
-- 保留 24:15 原文，不改设备表或人工选择。工期起点标注为计划时间。
BEGIN;
SET LOCAL lock_timeout = '5s';

CREATE TABLE IF NOT EXISTS public.dispatch_events_backup_20261220 (
    project_key text NOT NULL,
    biz_date date NOT NULL,
    original_events jsonb NOT NULL,
    repaired_events jsonb NOT NULL,
    original_updated_at timestamptz,
    backed_up_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (project_key, biz_date)
);

DO $repair$
DECLARE
    project CONSTANT text := 'daily_report_25_26';
    plan record;
    current_row record;
    saved record;
    replacement jsonb;
    processed integer := 0;
    changed integer := 0;
BEGIN
    FOR plan IN
        SELECT * FROM (VALUES
        (DATE '2025-11-03', 'a3ec3c7021e93a2104006b24a3f4e45f', 8, 10, $events${
  "1": [
    {
      "time": "14:06",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#4炉点火",
      "responsible_org": "香海电厂",
      "source_description": "#4炉点火/并汽。",
      "source_time": "14:06/4日00:46",
      "operation_split_version": 2,
      "event_date": "2025-11-03",
      "event_clock": "14:06",
      "main_description": "#4炉点火",
      "main_context_device": "#4炉",
      "subject_inferred": false,
      "operation_fragment": "#4炉点火"
    },
    {
      "time": "4日00:46",
      "action": "并汽",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#4炉并汽",
      "responsible_org": "香海电厂",
      "source_description": "#4炉点火/并汽。",
      "source_time": "14:06/4日00:46",
      "operation_split_version": 2,
      "event_date": "2025-11-04",
      "event_clock": "00:46",
      "main_description": "#4炉并汽",
      "main_context_device": "#4炉",
      "subject_inferred": true,
      "operation_fragment": "并汽",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    },
    {
      "time": "14:50",
      "action": "冲转",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#4机冲转",
      "responsible_org": "香海电厂",
      "source_description": "#4机冲转/#4机与系统并列",
      "source_time": "14:50/18:00",
      "operation_split_version": 2,
      "event_date": "2025-11-03",
      "event_clock": "14:50",
      "main_description": "#4机冲转",
      "main_context_device": "#4机",
      "subject_inferred": false,
      "operation_fragment": "#4机冲转"
    },
    {
      "time": "18:00",
      "action": "并列",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#4机与系统并列",
      "responsible_org": "香海电厂",
      "source_description": "#4机冲转/#4机与系统并列",
      "source_time": "14:50/18:00",
      "operation_split_version": 2,
      "event_date": "2025-11-03",
      "event_clock": "18:00",
      "main_description": "#4机并列",
      "main_context_device": "#4机",
      "subject_inferred": false,
      "operation_fragment": "#4机与系统并列"
    }
  ],
  "2": []
}$events$::jsonb),
        (DATE '2025-11-04', 'ed7371187c6ed2e7eadc342a76302ff1', 10, 11, $events${
  "3": [
    {
      "time": "19:29",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "source_time": "19:29/5日3:16",
      "raw_description": "#2水炉点火",
      "responsible_org": "北海电厂",
      "source_description": "#2水炉点火/并热网运行。",
      "operation_split_version": 2,
      "event_date": "2025-11-04",
      "event_clock": "19:29",
      "main_description": "#2水炉点火",
      "main_context_device": "#2水炉",
      "subject_inferred": false,
      "operation_fragment": "#2水炉点火"
    },
    {
      "time": "5日3:16",
      "action": "并热网",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "source_time": "19:29/5日3:16",
      "raw_description": "#2水炉并热网",
      "responsible_org": "北海电厂",
      "source_description": "#2水炉点火/并热网运行。",
      "operation_split_version": 2,
      "event_date": "2025-11-05",
      "event_clock": "03:16",
      "main_description": "#2水炉并热网",
      "main_context_device": "#2水炉",
      "subject_inferred": true,
      "operation_fragment": "并热网运行",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    }
  ]
}$events$::jsonb),
        (DATE '2025-11-06', '85a14607eb07a88e38d85748ac564195', 11, 13, $events${
  "1": [
    {
      "time": "9:50",
      "action": "并热网",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1机并热网",
      "responsible_org": "北海电厂",
      "source_description": "#1机并热网,9:55与系统并列。",
      "source_time": "9:50",
      "operation_split_version": 2,
      "event_date": "2025-11-06",
      "event_clock": "09:50",
      "main_description": "#1机并热网",
      "main_context_device": "#1机",
      "subject_inferred": false,
      "operation_fragment": "#1机并热网"
    },
    {
      "time": "9:55",
      "action": "并列",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1机并列",
      "responsible_org": "北海电厂",
      "source_description": "#1机并热网,9:55与系统并列。",
      "source_time": "9:50",
      "operation_split_version": 2,
      "event_date": "2025-11-06",
      "event_clock": "09:55",
      "main_description": "#1机并列",
      "main_context_device": "#1机",
      "subject_inferred": true,
      "operation_fragment": "与系统并列",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    }
  ],
  "6": [
    {
      "time": "7日1:00",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#3汽炉点火",
      "responsible_org": "北海电厂",
      "source_description": "#3汽炉点火,3:18灭火。",
      "source_time": "7日1:00",
      "operation_split_version": 2,
      "event_date": "2025-11-07",
      "event_clock": "01:00",
      "main_description": "#3汽炉点火",
      "main_context_device": "#3汽炉",
      "subject_inferred": false,
      "operation_fragment": "#3汽炉点火"
    },
    {
      "time": "7日3:18",
      "action": "灭火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#3汽炉灭火",
      "responsible_org": "北海电厂",
      "source_description": "#3汽炉点火,3:18灭火。",
      "source_time": "7日1:00",
      "operation_split_version": 2,
      "event_date": "2025-11-07",
      "event_clock": "03:18",
      "main_description": "#3汽炉灭火",
      "main_context_device": "#3汽炉",
      "subject_inferred": true,
      "operation_fragment": "灭火",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    }
  ]
}$events$::jsonb),
        (DATE '2025-11-08', '83c297d42e85f765e5d23b54d86ad18b', 8, 9, $events${
  "2": [
    {
      "time": "16:45",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#3蒸汽炉点火",
      "responsible_org": "北海电厂",
      "source_description": "#3蒸汽炉点火,20:50并汽。",
      "source_time": "16:45",
      "operation_split_version": 2,
      "event_date": "2025-11-08",
      "event_clock": "16:45",
      "main_description": "#3蒸汽炉点火",
      "main_context_device": "#3蒸汽炉",
      "subject_inferred": false,
      "operation_fragment": "#3蒸汽炉点火"
    },
    {
      "time": "20:50",
      "action": "并汽",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#3蒸汽炉并汽",
      "responsible_org": "北海电厂",
      "source_description": "#3蒸汽炉点火,20:50并汽。",
      "source_time": "16:45",
      "operation_split_version": 2,
      "event_date": "2025-11-08",
      "event_clock": "20:50",
      "main_description": "#3蒸汽炉并汽",
      "main_context_device": "#3蒸汽炉",
      "subject_inferred": true,
      "operation_fragment": "并汽",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    }
  ]
}$events$::jsonb),
        (DATE '2025-11-17', 'ef4bd39006e31b8e3161735a7f4a60cd', 4, 5, $events${
  "2": [
    {
      "time": "16:22",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#3水炉点火",
      "responsible_org": "北海电厂",
      "source_description": "#3水炉点火,20:25并入热网。",
      "source_time": "16:22",
      "operation_split_version": 2,
      "event_date": "2025-11-17",
      "event_clock": "16:22",
      "main_description": "#3水炉点火",
      "main_context_device": "#3水炉",
      "subject_inferred": false,
      "operation_fragment": "#3水炉点火"
    },
    {
      "time": "20:25",
      "action": "并入热网",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#3水炉并入热网",
      "responsible_org": "北海电厂",
      "source_description": "#3水炉点火,20:25并入热网。",
      "source_time": "16:22",
      "operation_split_version": 2,
      "event_date": "2025-11-17",
      "event_clock": "20:25",
      "exclude_main_inference": true,
      "subject_inferred": true,
      "operation_fragment": "并入热网",
      "subject_inference_basis": "同一原始描述的设备或支线操作"
    }
  ]
}$events$::jsonb),
        (DATE '2025-11-19', '055989cc8e29aaaf5eccc252dd960ad5', 2, 3, $events${
  "2": [
    {
      "time": "12:40",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#2炉点火",
      "responsible_org": "北方热电",
      "source_description": "#2炉点火,14:30 并汽。",
      "source_time": "12:40",
      "operation_split_version": 2,
      "event_date": "2025-11-19",
      "event_clock": "12:40",
      "main_description": "#2炉点火",
      "main_context_device": "#2炉",
      "subject_inferred": false,
      "operation_fragment": "#2炉点火"
    },
    {
      "time": "14:30",
      "action": "并汽",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#2炉并汽",
      "responsible_org": "北方热电",
      "source_description": "#2炉点火,14:30 并汽。",
      "source_time": "12:40",
      "operation_split_version": 2,
      "event_date": "2025-11-19",
      "event_clock": "14:30",
      "main_description": "#2炉并汽",
      "main_context_device": "#2炉",
      "subject_inferred": true,
      "operation_fragment": "并汽",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    }
  ]
}$events$::jsonb),
        (DATE '2025-11-20', '92e08af8b5083dfb8d6e2be2cdd882b3', 3, 4, $events${
  "1": [
    {
      "time": "18:15",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1蒸汽炉点火",
      "responsible_org": "北海电厂",
      "source_description": "#1蒸汽炉点火,22:55并汽。",
      "source_time": "18:15",
      "operation_split_version": 2,
      "event_date": "2025-11-20",
      "event_clock": "18:15",
      "main_description": "#1蒸汽炉点火",
      "main_context_device": "#1蒸汽炉",
      "subject_inferred": false,
      "operation_fragment": "#1蒸汽炉点火"
    },
    {
      "time": "22:55",
      "action": "并汽",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1蒸汽炉并汽",
      "responsible_org": "北海电厂",
      "source_description": "#1蒸汽炉点火,22:55并汽。",
      "source_time": "18:15",
      "operation_split_version": 2,
      "event_date": "2025-11-20",
      "event_clock": "22:55",
      "main_description": "#1蒸汽炉并汽",
      "main_context_device": "#1蒸汽炉",
      "subject_inferred": true,
      "operation_fragment": "并汽",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    }
  ]
}$events$::jsonb),
        (DATE '2025-11-23', '9defa019a64de3235b4b8dfe364c7e47', 2, 3, $events${
  "2": [
    {
      "time": "12:09",
      "action": "运行操作",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1汽炉乙引风机跳闸（变频器故障）",
      "responsible_org": "北海电厂",
      "source_description": "#1汽炉乙引风机跳闸（变频器故障）,13:50 处理好恢复运行。",
      "source_time": "12:09",
      "operation_split_version": 2,
      "event_date": "2025-11-23",
      "event_clock": "12:09",
      "exclude_main_inference": true
    },
    {
      "time": "13:50",
      "action": "处理好恢复运行",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1汽炉乙引风机处理好恢复运行",
      "responsible_org": "北海电厂",
      "source_description": "#1汽炉乙引风机跳闸（变频器故障）,13:50 处理好恢复运行。",
      "source_time": "12:09",
      "operation_split_version": 2,
      "event_date": "2025-11-23",
      "event_clock": "13:50",
      "exclude_main_inference": true,
      "subject_inferred": true,
      "operation_fragment": "处理好恢复运行",
      "subject_inference_basis": "同一原始描述的设备或支线操作"
    }
  ]
}$events$::jsonb),
        (DATE '2025-11-24', '2dcc0535d5ca7a08e3e6fe5ead8dcb96', 2, 4, $events${
  "1": [
    {
      "time": "12:45",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#2蒸汽炉点火",
      "responsible_org": "北海电厂",
      "source_description": "#2蒸汽炉点火,17:35并汽。",
      "source_time": "12:45",
      "operation_split_version": 2,
      "event_date": "2025-11-24",
      "event_clock": "12:45",
      "main_description": "#2蒸汽炉点火",
      "main_context_device": "#2蒸汽炉",
      "subject_inferred": false,
      "operation_fragment": "#2蒸汽炉点火"
    },
    {
      "time": "17:35",
      "action": "并汽",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#2蒸汽炉并汽",
      "responsible_org": "北海电厂",
      "source_description": "#2蒸汽炉点火,17:35并汽。",
      "source_time": "12:45",
      "operation_split_version": 2,
      "event_date": "2025-11-24",
      "event_clock": "17:35",
      "main_description": "#2蒸汽炉并汽",
      "main_context_device": "#2蒸汽炉",
      "subject_inferred": true,
      "operation_fragment": "并汽",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    },
    {
      "time": "12:40",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1炉点火",
      "responsible_org": "北方热电",
      "source_description": "#1炉点火,14:55并汽。",
      "source_time": "12:40",
      "operation_split_version": 2,
      "event_date": "2025-11-24",
      "event_clock": "12:40",
      "main_description": "#1炉点火",
      "main_context_device": "#1炉",
      "subject_inferred": false,
      "operation_fragment": "#1炉点火"
    },
    {
      "time": "14:55",
      "action": "并汽",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1炉并汽",
      "responsible_org": "北方热电",
      "source_description": "#1炉点火,14:55并汽。",
      "source_time": "12:40",
      "operation_split_version": 2,
      "event_date": "2025-11-24",
      "event_clock": "14:55",
      "main_description": "#1炉并汽",
      "main_context_device": "#1炉",
      "subject_inferred": true,
      "operation_fragment": "并汽",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    }
  ],
  "2": []
}$events$::jsonb),
        (DATE '2025-11-30', '2d14050cdb2ad67cb825f787dd410542', 6, 7, $events${
  "1": [
    {
      "time": "13:48",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1汽炉点火",
      "responsible_org": "北海电厂",
      "source_description": "#1汽炉点火,18:18并汽。",
      "source_time": "13:48",
      "operation_split_version": 2,
      "event_date": "2025-11-30",
      "event_clock": "13:48",
      "main_description": "#1汽炉点火",
      "main_context_device": "#1汽炉",
      "subject_inferred": false,
      "operation_fragment": "#1汽炉点火"
    },
    {
      "time": "18:18",
      "action": "并汽",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1汽炉并汽",
      "responsible_org": "北海电厂",
      "source_description": "#1汽炉点火,18:18并汽。",
      "source_time": "13:48",
      "operation_split_version": 2,
      "event_date": "2025-11-30",
      "event_clock": "18:18",
      "main_description": "#1汽炉并汽",
      "main_context_device": "#1汽炉",
      "subject_inferred": true,
      "operation_fragment": "并汽",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    }
  ]
}$events$::jsonb),
        (DATE '2025-12-03', 'f8c299d31242be64b8ea273c77c14694', 2, 3, $events${
  "1": [
    {
      "time": "14:20",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#3炉点火",
      "responsible_org": "北方热电",
      "source_description": "#3炉点火,13:30并汽。",
      "source_time": "14:20",
      "operation_split_version": 2,
      "event_date": "2025-12-03",
      "event_clock": "14:20",
      "main_description": "#3炉点火",
      "main_context_device": "#3炉",
      "subject_inferred": false,
      "operation_fragment": "#3炉点火"
    },
    {
      "time": "13:30",
      "action": "并汽",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#3炉并汽",
      "responsible_org": "北方热电",
      "source_description": "#3炉点火,13:30并汽。",
      "source_time": "14:20",
      "operation_split_version": 2,
      "event_date": "2025-12-03",
      "event_clock": "13:30",
      "main_description": "#3炉并汽",
      "main_context_device": "#3炉",
      "subject_inferred": true,
      "operation_fragment": "并汽",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    }
  ]
}$events$::jsonb),
        (DATE '2025-12-11', '0eb935b191b3738676d8f2e6c9b4fdec', 2, 3, $events${
  "1": [
    {
      "time": "8:25",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#2水炉点火",
      "responsible_org": "北海电厂",
      "source_description": "#2水炉点火,12:20停油枪并热网。",
      "source_time": "8:25",
      "operation_split_version": 2,
      "event_date": "2025-12-11",
      "event_clock": "08:25",
      "main_description": "#2水炉点火",
      "main_context_device": "#2水炉",
      "subject_inferred": false,
      "operation_fragment": "#2水炉点火"
    },
    {
      "time": "12:20",
      "action": "停油枪并热网",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#2水炉停油枪并热网",
      "responsible_org": "北海电厂",
      "source_description": "#2水炉点火,12:20停油枪并热网。",
      "source_time": "8:25",
      "operation_split_version": 2,
      "event_date": "2025-12-11",
      "event_clock": "12:20",
      "exclude_main_inference": true,
      "subject_inferred": true,
      "operation_fragment": "停油枪并热网",
      "subject_inference_basis": "同一原始描述的设备或支线操作"
    }
  ]
}$events$::jsonb),
        (DATE '2026-01-03', '0ace807ed50d3890d2ba526ec110655e', 4, 5, $events${
  "1": [
    {
      "time": "11:00",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#4汽炉点火",
      "responsible_org": "北海电厂",
      "source_description": "#4汽炉点火,13:00并汽。",
      "source_time": "11:00",
      "operation_split_version": 2,
      "event_date": "2026-01-03",
      "event_clock": "11:00",
      "main_description": "#4汽炉点火",
      "main_context_device": "#4汽炉",
      "subject_inferred": false,
      "operation_fragment": "#4汽炉点火"
    },
    {
      "time": "13:00",
      "action": "并汽",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#4汽炉并汽",
      "responsible_org": "北海电厂",
      "source_description": "#4汽炉点火,13:00并汽。",
      "source_time": "11:00",
      "operation_split_version": 2,
      "event_date": "2026-01-03",
      "event_clock": "13:00",
      "main_description": "#4汽炉并汽",
      "main_context_device": "#4汽炉",
      "subject_inferred": true,
      "operation_fragment": "并汽",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    }
  ]
}$events$::jsonb),
        (DATE '2026-01-09', '82ba714f8ae3b290c74e3dee0c98890a', 4, 5, $events${
  "2": [
    {
      "time": "14:05",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#2炉点火",
      "responsible_org": "香海电厂",
      "source_description": "#2炉点火,20:18并汽。",
      "source_time": "14:05",
      "operation_split_version": 2,
      "event_date": "2026-01-09",
      "event_clock": "14:05",
      "main_description": "#2炉点火",
      "main_context_device": "#2炉",
      "subject_inferred": false,
      "operation_fragment": "#2炉点火"
    },
    {
      "time": "20:18",
      "action": "并汽",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#2炉并汽",
      "responsible_org": "香海电厂",
      "source_description": "#2炉点火,20:18并汽。",
      "source_time": "14:05",
      "operation_split_version": 2,
      "event_date": "2026-01-09",
      "event_clock": "20:18",
      "main_description": "#2炉并汽",
      "main_context_device": "#2炉",
      "subject_inferred": true,
      "operation_fragment": "并汽",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    }
  ]
}$events$::jsonb),
        (DATE '2026-02-05', '1cb37558a69bf0a2aa6dbf7bfa88ba22', 5, 7, $events${
  "2": [
    {
      "time": "19:55",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#2水炉点火",
      "responsible_org": "北海电厂",
      "source_description": "#2水炉点火,6日0:08并入热网运行。",
      "source_time": "19:55",
      "operation_split_version": 2,
      "event_date": "2026-02-05",
      "event_clock": "19:55",
      "main_description": "#2水炉点火",
      "main_context_device": "#2水炉",
      "subject_inferred": false,
      "operation_fragment": "#2水炉点火"
    },
    {
      "time": "6日0:08",
      "action": "并入热网运行",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#2水炉并入热网运行",
      "responsible_org": "北海电厂",
      "source_description": "#2水炉点火,6日0:08并入热网运行。",
      "source_time": "19:55",
      "operation_split_version": 2,
      "event_date": "2026-02-06",
      "event_clock": "00:08",
      "exclude_main_inference": true,
      "subject_inferred": true,
      "operation_fragment": "并入热网运行",
      "subject_inference_basis": "同一原始描述的设备或支线操作"
    }
  ],
  "4": [
    {
      "time": "10:30",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#2炉点火",
      "responsible_org": "北方热电",
      "source_description": "#2炉点火,11:30并汽。",
      "source_time": "10:30",
      "operation_split_version": 2,
      "event_date": "2026-02-05",
      "event_clock": "10:30",
      "main_description": "#2炉点火",
      "main_context_device": "#2炉",
      "subject_inferred": false,
      "operation_fragment": "#2炉点火"
    },
    {
      "time": "11:30",
      "action": "并汽",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#2炉并汽",
      "responsible_org": "北方热电",
      "source_description": "#2炉点火,11:30并汽。",
      "source_time": "10:30",
      "operation_split_version": 2,
      "event_date": "2026-02-05",
      "event_clock": "11:30",
      "main_description": "#2炉并汽",
      "main_context_device": "#2炉",
      "subject_inferred": true,
      "operation_fragment": "并汽",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    }
  ]
}$events$::jsonb),
        (DATE '2026-02-08', '249776b2362f19b3b4732526ce8a93ac', 5, 6, $events${
  "4": [
    {
      "time": "17:00",
      "action": "并网并列",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#6炉按计划停炉",
      "responsible_org": "金州热电",
      "source_description": "#6炉按计划停炉,17:10#3炉并汽。",
      "source_time": "17:00",
      "operation_split_version": 2,
      "event_date": "2026-02-08",
      "event_clock": "17:00",
      "exclude_main_inference": true
    },
    {
      "time": "17:10",
      "action": "并网并列",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#3炉并汽",
      "responsible_org": "金州热电",
      "source_description": "#6炉按计划停炉,17:10#3炉并汽。",
      "source_time": "17:00",
      "operation_split_version": 2,
      "event_date": "2026-02-08",
      "event_clock": "17:10",
      "exclude_main_inference": true
    }
  ]
}$events$::jsonb),
        (DATE '2026-02-22', '7c985b0dcb8398ae8cfeea0c7f513741', 4, 4, $events${
  "2": [
    {
      "time": "23日4:50",
      "action": "并热网",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "source_time": "23日0:00",
      "raw_description": "#3水炉并热网运行",
      "responsible_org": "北海电厂",
      "source_description": "#3水炉点火,4:50并热网运行。",
      "exclude_main_inference": true,
      "operation_split_version": 2,
      "event_date": "2026-02-23",
      "event_clock": "04:50"
    }
  ]
}$events$::jsonb),
        (DATE '2026-03-09', '3ab1b2dc89db39ddfd1c9c9ee0d24a25', 9, 12, $events${
  "3": [
    {
      "time": "17:00",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#3汽炉点火",
      "responsible_org": "北海电厂",
      "source_description": "#3汽炉点火,18:10并汽。",
      "source_time": "17:00",
      "operation_split_version": 2,
      "event_date": "2026-03-09",
      "event_clock": "17:00",
      "main_description": "#3汽炉点火",
      "main_context_device": "#3汽炉",
      "subject_inferred": false,
      "operation_fragment": "#3汽炉点火"
    },
    {
      "time": "18:10",
      "action": "并汽",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#3汽炉并汽",
      "responsible_org": "北海电厂",
      "source_description": "#3汽炉点火,18:10并汽。",
      "source_time": "17:00",
      "operation_split_version": 2,
      "event_date": "2026-03-09",
      "event_clock": "18:10",
      "main_description": "#3汽炉并汽",
      "main_context_device": "#3汽炉",
      "subject_inferred": true,
      "operation_fragment": "并汽",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    },
    {
      "time": "19:00",
      "action": "运行操作",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1机一段暖管及背压倒暖",
      "responsible_org": "北海电厂",
      "source_description": "#1机一段暖管及背压倒暖,22:45#1机冲转。",
      "source_time": "19:00",
      "operation_split_version": 2,
      "event_date": "2026-03-09",
      "event_clock": "19:00",
      "exclude_main_inference": true
    },
    {
      "time": "22:45",
      "action": "冲转",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1机冲转",
      "responsible_org": "北海电厂",
      "source_description": "#1机一段暖管及背压倒暖,22:45#1机冲转。",
      "source_time": "19:00",
      "operation_split_version": 2,
      "event_date": "2026-03-09",
      "event_clock": "22:45",
      "main_description": "#1机冲转",
      "main_context_device": "#1机",
      "subject_inferred": false,
      "operation_fragment": "#1机冲转"
    }
  ],
  "4": [],
  "7": [
    {
      "time": "22:10",
      "action": "点火",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1水炉点火",
      "responsible_org": "北海电厂",
      "source_description": "#1水炉点火,10日2:10并入热网运行。",
      "source_time": "22:10",
      "operation_split_version": 2,
      "event_date": "2026-03-09",
      "event_clock": "22:10",
      "main_description": "#1水炉点火",
      "main_context_device": "#1水炉",
      "subject_inferred": false,
      "operation_fragment": "#1水炉点火"
    },
    {
      "time": "10日2:10",
      "action": "并入热网运行",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1水炉并入热网运行",
      "responsible_org": "北海电厂",
      "source_description": "#1水炉点火,10日2:10并入热网运行。",
      "source_time": "22:10",
      "operation_split_version": 2,
      "event_date": "2026-03-10",
      "event_clock": "02:10",
      "exclude_main_inference": true,
      "subject_inferred": true,
      "operation_fragment": "并入热网运行",
      "subject_inference_basis": "同一原始描述的设备或支线操作"
    }
  ]
}$events$::jsonb),
        (DATE '2026-03-21', 'fb37fabe869b43b6c4570b04e88abea5', 1, 2, $events${
  "1": [
    {
      "time": "11:25",
      "action": "启动投运",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1汽炉甲吸风机跳闸",
      "responsible_org": "北海电厂",
      "source_description": "#1汽炉甲吸风机跳闸,12:05甲吸风机工频启动,锅炉负荷恢复正常。",
      "source_time": "11:25",
      "operation_split_version": 2,
      "event_date": "2026-03-21",
      "event_clock": "11:25",
      "exclude_main_inference": true
    },
    {
      "time": "12:05",
      "action": "启动投运",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "甲吸风机工频启动,锅炉负荷恢复正常",
      "responsible_org": "北海电厂",
      "source_description": "#1汽炉甲吸风机跳闸,12:05甲吸风机工频启动,锅炉负荷恢复正常。",
      "source_time": "11:25",
      "operation_split_version": 2,
      "event_date": "2026-03-21",
      "event_clock": "12:05",
      "exclude_main_inference": true
    }
  ]
}$events$::jsonb),
        (DATE '2026-03-29', 'a87d80d488933edd42a25200ac970dab', 4, 5, $events${
  "1": [
    {
      "time": "10:15",
      "action": "解列",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#2机与系统解列",
      "responsible_org": "北海电厂",
      "source_description": "#2机与系统解列,10:20打闸停机。",
      "source_time": "10:15",
      "operation_split_version": 2,
      "event_date": "2026-03-29",
      "event_clock": "10:15",
      "main_description": "#2机解列",
      "main_context_device": "#2机",
      "subject_inferred": false,
      "operation_fragment": "#2机与系统解列"
    },
    {
      "time": "10:20",
      "action": "打闸停机",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#2机打闸停机",
      "responsible_org": "北海电厂",
      "source_description": "#2机与系统解列,10:20打闸停机。",
      "source_time": "10:15",
      "operation_split_version": 2,
      "event_date": "2026-03-29",
      "event_clock": "10:20",
      "main_description": "#2机打闸停机",
      "main_context_device": "#2机",
      "subject_inferred": true,
      "operation_fragment": "打闸停机",
      "subject_inference_basis": "同一原始描述内承接前文主设备"
    }
  ]
}$events$::jsonb),
        (DATE '2026-10-30', 'cbdedd8a534ba681a91df1cbd0802ce8', 12, 10, $events${
  "4": [
    {
      "time": "10:00",
      "action": "启动投运",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#3机低真空系统低速泵投运。高、低速泵互联试验正常。",
      "responsible_org": "香海电厂",
      "source_description": "#3机低真空系统低速泵投运。高、低速泵互联试验正常。",
      "source_time": "10:00",
      "operation_split_version": 2,
      "event_date": "2026-10-30",
      "event_clock": "10:00",
      "exclude_main_inference": true
    }
  ],
  "5": [],
  "8": [
    {
      "time": "9:20",
      "action": "开启倒闸",
      "location": "网久寿街",
      "is_ticket": false,
      "pipe_size": "DN800",
      "time_range": "",
      "raw_description": "开启高温水网久寿街DN800门,关闭旁路门。",
      "responsible_org": "供热公司",
      "source_description": "开启高温水网久寿街DN800门,关闭旁路门。",
      "source_time": "9:20",
      "operation_split_version": 2,
      "event_date": "2026-10-30",
      "event_clock": "09:20",
      "exclude_main_inference": true
    }
  ],
  "9": [],
  "12": [
    {
      "time": "16:18",
      "action": "并列",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "raw_description": "#1机与系统并列。",
      "responsible_org": "北方热电",
      "source_description": "#1机与系统并列。",
      "source_time": "16:18",
      "operation_split_version": 2,
      "event_date": "2026-10-30",
      "event_clock": "16:18",
      "main_description": "#1机并列",
      "main_context_device": "#1机",
      "subject_inferred": false,
      "operation_fragment": "#1机与系统并列。"
    }
  ]
}$events$::jsonb),
        (DATE '2026-11-23', 'b2603cec6799d9793dbe8335c6bd6e93', 4, 4, $events${
  "2": [
    {
      "source_description": "发工作票一份:“高温水网DN400泄露抢修（人民广场公安局门前街）” 工期: 23/11 19:30~24/11 8:30。21:53关闭人民广场公安局门前街DN400大门",
      "source_time": "",
      "source_group": "供热公司:3",
      "time": "11月23日19:30",
      "responsible_org": "供热公司",
      "is_ticket": true,
      "action": "查漏抢修",
      "pipe_size": "DN400",
      "location": "人民广场公安局门前街",
      "time_range": "23/11 19:30~24/11 8:30",
      "raw_description": "签发工作票一份:“高温水网DN400泄露抢修（人民广场公安局门前街）”工期 23/11 19:30~24/11 8:30。",
      "time_basis": "工期开始",
      "exclude_main_inference": true,
      "event_date": "2026-11-23",
      "event_clock": "19:30"
    },
    {
      "source_description": "发工作票一份:“高温水网DN400泄露抢修（人民广场公安局门前街）” 工期: 23/11 19:30~24/11 8:30。21:53关闭人民广场公安局门前街DN400大门",
      "source_time": "",
      "source_group": "供热公司:3",
      "time": "21:53",
      "responsible_org": "供热公司",
      "is_ticket": false,
      "action": "关闭倒闸",
      "pipe_size": "DN400",
      "location": "人民广场公安局门前街",
      "time_range": "",
      "raw_description": "关闭人民广场公安局门前街DN400大门",
      "exclude_main_inference": true,
      "operation_split_version": 2,
      "event_date": "2026-11-23",
      "event_clock": "21:53"
    }
  ],
  "3": []
}$events$::jsonb),
        (DATE '2026-11-26', '1b3eeb5f04a8ec967e99f84287d5606e', 5, 5, $events${
  "5": [
    {
      "time": "17:26",
      "action": "恢复",
      "location": "",
      "is_ticket": false,
      "pipe_size": "DN800",
      "time_range": "",
      "source_time": "12:38",
      "source_group": "供热公司:6",
      "raw_description": "高温水莲花山支线DN800大门恢复",
      "responsible_org": "供热公司",
      "source_description": "关闭高温水莲花山支线DN800大门消缺,17:26恢复。",
      "exclude_main_inference": true,
      "operation_split_version": 2,
      "subject_inferred": true,
      "operation_fragment": "恢复",
      "subject_inference_basis": "同一原始描述的设备或支线操作",
      "event_date": "2026-11-26",
      "event_clock": "17:26"
    }
  ]
}$events$::jsonb),
        (DATE '2026-11-27', 'a76169ac128568a91ca77979979cfd4b', 5, 5, $events${
  "2": [
    {
      "time": "19:30",
      "action": "停油枪接带负荷",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "source_time": "15:00",
      "source_group": "北海电厂:1",
      "raw_description": "#1水炉停油枪接带负荷",
      "responsible_org": "北海电厂",
      "source_description": "#1水炉点火,19:30停油枪接带负荷。",
      "exclude_main_inference": true,
      "operation_split_version": 2,
      "subject_inferred": true,
      "operation_fragment": "停油枪接带负荷",
      "subject_inference_basis": "同一原始描述的设备或支线操作",
      "event_date": "2026-11-27",
      "event_clock": "19:30"
    }
  ]
}$events$::jsonb),
        (DATE '2026-11-28', '61443fa0e9be6f0e2d1d8a815626a3f7', 9, 9, $events${
  "7": [
    {
      "time": "18:30",
      "action": "工频启动恢复",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "source_time": "17:51",
      "source_group": "北海电厂:5",
      "raw_description": "#4汽炉乙吸风机工频启动恢复",
      "responsible_org": "北海电厂",
      "source_description": "#4汽炉乙吸风机跳闸（变频器故障）,18:30工频启动恢复,22:30切换至变频运行。",
      "exclude_main_inference": true,
      "operation_split_version": 2,
      "subject_inferred": true,
      "operation_fragment": "工频启动恢复",
      "subject_inference_basis": "同一原始描述的设备或支线操作",
      "event_date": "2026-11-28",
      "event_clock": "18:30"
    },
    {
      "time": "22:30",
      "action": "切换至变频运行",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "source_time": "17:51",
      "source_group": "北海电厂:5",
      "raw_description": "#4汽炉乙吸风机切换至变频运行",
      "responsible_org": "北海电厂",
      "source_description": "#4汽炉乙吸风机跳闸（变频器故障）,18:30工频启动恢复,22:30切换至变频运行。",
      "exclude_main_inference": true,
      "operation_split_version": 2,
      "subject_inferred": true,
      "operation_fragment": "切换至变频运行",
      "subject_inference_basis": "同一原始描述的设备或支线操作",
      "event_date": "2026-11-28",
      "event_clock": "22:30"
    }
  ],
  "8": []
}$events$::jsonb),
        (DATE '2026-12-02', 'b2c68dd1c5ad1f473d57bc51f760c8d3', 12, 12, $events${
  "2": [
    {
      "time": "14:50",
      "action": "停油枪接带负荷",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "source_time": "10:10",
      "source_group": "北海电厂:1",
      "raw_description": "#2水炉停油枪接带负荷",
      "responsible_org": "北海电厂",
      "source_description": "#2水炉点火,14:50停油枪接带负荷。",
      "exclude_main_inference": true,
      "operation_split_version": 2,
      "subject_inferred": true,
      "operation_fragment": "停油枪接带负荷",
      "subject_inference_basis": "同一原始描述的设备或支线操作",
      "event_date": "2026-12-02",
      "event_clock": "14:50"
    }
  ],
  "11": [
    {
      "time": "22:53",
      "action": "并汽",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "source_time": "20:35",
      "source_group": "香海电厂:9",
      "raw_description": "#3并汽",
      "responsible_org": "香海电厂",
      "source_description": "#3点火,22:53并汽。",
      "exclude_main_inference": true,
      "operation_split_version": 2,
      "subject_inferred": true,
      "operation_fragment": "并汽",
      "subject_inference_basis": "同一原始描述的设备或支线操作",
      "event_date": "2026-12-02",
      "event_clock": "22:53"
    }
  ]
}$events$::jsonb),
        (DATE '2026-12-04', '1fb996c0f38a827f1d3aeab15bf33db4', 4, 3, $events${
  "3": [
    {
      "source_description": "签发工作票“老造船DN400管线泄漏,新DN400抽头施工（沿海街造船渔轮 西厂进户井旁） 工期:4/12 18:00至10/12 16:30。",
      "source_time": "",
      "source_group": "供热公司:4",
      "time": "12月4日18:00",
      "responsible_org": "供热公司",
      "is_ticket": true,
      "action": "运行操作",
      "pipe_size": "DN400",
      "location": "沿海街造船渔轮西厂进户井旁",
      "time_range": "4/12 18:00至10/12 16:30",
      "raw_description": "签发工作票“老造船DN400管线泄漏,新DN400抽头施工（沿海街造船渔轮西厂进户井旁）” 工期 4/12 18:00至10/12 16:30。",
      "time_basis": "工期开始",
      "exclude_main_inference": true,
      "event_date": "2026-12-04",
      "event_clock": "18:00"
    }
  ],
  "4": []
}$events$::jsonb),
        (DATE '2026-12-06', '7c3e8a8ab7c7f5de46c1ee3e3f019535', 13, 13, $events${
  "2": [
    {
      "time": "15:40",
      "action": "停油枪接带负荷",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "source_time": "11:35",
      "source_group": "北海电厂:1",
      "raw_description": "#1水炉停油枪接带负荷",
      "responsible_org": "北海电厂",
      "source_description": "#1水炉点火,15:40停油枪接带负荷。",
      "exclude_main_inference": true,
      "operation_split_version": 2,
      "subject_inferred": true,
      "operation_fragment": "停油枪接带负荷",
      "subject_inference_basis": "同一原始描述的设备或支线操作",
      "event_date": "2026-12-06",
      "event_clock": "15:40"
    }
  ],
  "13": [
    {
      "time": "7日4:40",
      "action": "停油枪接带负荷",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "source_time": "7日2:25",
      "source_group": "金州热电:12",
      "raw_description": "#6炉停油枪接带负荷",
      "responsible_org": "金州热电",
      "source_description": "#6炉点火,4:40停油枪接带负荷。",
      "exclude_main_inference": true,
      "operation_split_version": 2,
      "subject_inferred": true,
      "operation_fragment": "停油枪接带负荷",
      "subject_inference_basis": "同一原始描述的设备或支线操作",
      "event_date": "2026-12-07",
      "event_clock": "04:40"
    }
  ]
}$events$::jsonb),
        (DATE '2026-12-13', '1cc479dc50b3354cef91bf78653c73e3', 3, 3, $events${
  "2": [
    {
      "time": "13:55",
      "action": "投运",
      "location": "",
      "is_ticket": false,
      "pipe_size": "",
      "time_range": "",
      "source_time": "9:05",
      "source_group": "北海电厂:1",
      "raw_description": "#3高减投运",
      "responsible_org": "北海电厂",
      "source_description": "#3高减退出运行,13:55投运。",
      "exclude_main_inference": true,
      "operation_split_version": 2,
      "subject_inferred": true,
      "operation_fragment": "投运",
      "subject_inference_basis": "同一原始描述的设备或支线操作",
      "event_date": "2026-12-13",
      "event_clock": "13:55"
    }
  ]
}$events$::jsonb),
        (DATE '2026-12-16', '0aa189fb3b0d8075fb5bddbfdf0d698d', 7, 6, $events${
  "4": [
    {
      "source_description": "签发工作票“高温水民众支线,民众街交北京街查漏抢修DN200”工期:16/12 19:00至17/12 5:00。 17日1:00恢复。",
      "source_time": "",
      "source_group": "供热公司:6",
      "time": "12月16日19:00",
      "responsible_org": "供热公司",
      "is_ticket": true,
      "action": "查漏抢修",
      "pipe_size": "DN200",
      "location": "民众街交北京街",
      "time_range": "16/12 19:00至17/12 5:00",
      "raw_description": "签发工作票“高温水民众支线,民众街交北京街查漏抢修DN200”工期 16/12 19:00至17/12 5:00。",
      "time_basis": "工期开始",
      "exclude_main_inference": true,
      "event_date": "2026-12-16",
      "event_clock": "19:00"
    },
    {
      "source_description": "签发工作票“高温水民众支线,民众街交北京街查漏抢修DN200”工期:16/12 19:00至17/12 5:00。 17日1:00恢复。",
      "source_time": "",
      "source_group": "供热公司:6",
      "time": "17日1:00",
      "responsible_org": "供热公司",
      "is_ticket": false,
      "action": "恢复",
      "pipe_size": "DN200",
      "location": "民众街交北京街",
      "time_range": "",
      "raw_description": "高温水民众支线,民众街交北京街查漏抢修DN200：恢复",
      "exclude_main_inference": true,
      "operation_split_version": 2,
      "operation_fragment": "恢复",
      "subject_inferred": true,
      "subject_inference_basis": "同一工作票工期后的明确操作",
      "event_date": "2026-12-17",
      "event_clock": "01:00"
    }
  ],
  "5": [],
  "6": []
}$events$::jsonb),
        (DATE '2026-12-17', 'e30e0ef031ce78a2182894b65f285b0f', 4, 4, $events${
  "1": [],
  "4": [
    {
      "source_description": "签发工作票:“高温水华城支线DN300管查漏抢修（长城资产院内）”工期:17/12 13:30至17/12 20:00。 20:54抢修工作结束完成上水。",
      "source_time": "",
      "source_group": "供热公司:5",
      "time": "12月17日13:30",
      "responsible_org": "供热公司",
      "is_ticket": true,
      "action": "查漏抢修",
      "pipe_size": "DN300",
      "location": "长城资产院内",
      "time_range": "17/12 13:30至17/12 20:00",
      "raw_description": "签发工作票:“高温水华城支线DN300管查漏抢修（长城资产院内）”工期 17/12 13:30至17/12 20:00。",
      "time_basis": "工期开始",
      "exclude_main_inference": true,
      "event_date": "2026-12-17",
      "event_clock": "13:30"
    },
    {
      "source_description": "签发工作票:“高温水华城支线DN300管查漏抢修（长城资产院内）”工期:17/12 13:30至17/12 20:00。 20:54抢修工作结束完成上水。",
      "source_time": "",
      "source_group": "供热公司:5",
      "time": "20:54",
      "responsible_org": "供热公司",
      "is_ticket": false,
      "action": "恢复",
      "pipe_size": "DN300",
      "location": "长城资产院内",
      "time_range": "",
      "raw_description": "高温水华城支线DN300管查漏抢修（长城资产院内）：抢修工作结束完成上水",
      "exclude_main_inference": true,
      "operation_split_version": 2,
      "operation_fragment": "抢修工作结束完成上水",
      "subject_inferred": true,
      "subject_inference_basis": "同一工作票工期后的明确操作",
      "event_date": "2026-12-17",
      "event_clock": "20:54"
    }
  ]
}$events$::jsonb)
        ) AS fixes(day, original_md5, old_count, new_count, edits)
        ORDER BY day
    LOOP
        SELECT operations_and_tickets, log_items_json, updated_at INTO STRICT current_row
        FROM public.dispatch_daily_reports
        WHERE project_key = project AND biz_date = plan.day FOR UPDATE;
        processed := processed + 1;
        IF current_row.operations_and_tickets IS DISTINCT FROM current_row.log_items_json THEN
            RAISE EXCEPTION '% 的两个事件字段不一致，已中止', plan.day;
        END IF;
        SELECT * INTO saved FROM public.dispatch_events_backup_20261220
        WHERE project_key = project AND biz_date = plan.day;
        IF FOUND THEN
            IF md5(saved.original_events::text) <> plan.original_md5 THEN
                RAISE EXCEPTION '% 存在不同版本备份，已中止', plan.day;
            END IF;
            IF current_row.operations_and_tickets = saved.repaired_events THEN
                CONTINUE;
            END IF;
        END IF;
        IF md5(current_row.operations_and_tickets::text) IS DISTINCT FROM plan.original_md5
           OR jsonb_array_length(current_row.operations_and_tickets) <> plan.old_count THEN
            RAISE EXCEPTION '% 的原始事件已变化，请重新核对，已中止', plan.day;
        END IF;

        SELECT jsonb_agg(out_item.value ORDER BY old_item.pos, out_item.pos)
        INTO replacement
        FROM jsonb_array_elements(current_row.operations_and_tickets) WITH ORDINALITY AS old_item(value, pos)
        CROSS JOIN LATERAL jsonb_array_elements(
            COALESCE(plan.edits -> (old_item.pos::text), jsonb_build_array(old_item.value))
        ) WITH ORDINALITY AS out_item(value, pos);
        IF jsonb_array_length(replacement) IS DISTINCT FROM plan.new_count
           OR (saved.repaired_events IS NOT NULL AND saved.repaired_events <> replacement) THEN
            RAISE EXCEPTION '% 新事件清单校验失败', plan.day;
        END IF;
        INSERT INTO public.dispatch_events_backup_20261220
            (project_key, biz_date, original_events, repaired_events, original_updated_at)
        VALUES (project, plan.day, current_row.operations_and_tickets, replacement, current_row.updated_at)
        ON CONFLICT (project_key, biz_date) DO NOTHING;

        UPDATE public.dispatch_daily_reports
        SET operations_and_tickets = replacement, log_items_json = replacement, updated_at = now()
        WHERE project_key = project AND biz_date = plan.day;
        IF NOT FOUND THEN RAISE EXCEPTION '% 更新失败', plan.day; END IF;
        changed := changed + 1;
    END LOOP;
    IF processed <> 31 OR (
        SELECT count(*) FROM public.dispatch_events_backup_20261220 b
        JOIN public.dispatch_daily_reports r USING (project_key, biz_date)
        WHERE b.project_key = project AND r.operations_and_tickets = b.repaired_events
          AND r.log_items_json = b.repaired_events
    ) <> 31 THEN
        RAISE EXCEPTION '未通过 31 天整批复核';
    END IF;
    RAISE NOTICE '复核 % 天，实际更新 % 天', processed, changed;
END
$repair$;
COMMIT;

-- 正常结果为 31 天、174 → 195 条，两个事件字段一致且均与修正版相同。
SELECT count(*) AS "核对天数", sum(jsonb_array_length(b.original_events)) AS "修正前",
       sum(jsonb_array_length(b.repaired_events)) AS "修正后",
       bool_and(r.operations_and_tickets = b.repaired_events AND r.log_items_json = b.repaired_events) AS "核对通过"
FROM public.dispatch_events_backup_20261220 b
JOIN public.dispatch_daily_reports r USING (project_key, biz_date)
WHERE b.project_key = 'daily_report_25_26';
