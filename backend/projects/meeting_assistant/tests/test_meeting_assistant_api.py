# -*- coding: utf-8 -*-
"""会议助手后端权限与数据规范化单元测试（不依赖写入生产数据）。"""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from fastapi import HTTPException

from backend.projects.meeting_assistant.api.router import _require_global_admin
from backend.projects.meeting_assistant.services.speech_service import (
    _prepare_entry_fields,
    normalize_date_str,
    normalize_tag_list,
    parse_import_sessions,
)


class MeetingAssistantTests(unittest.TestCase):
    def test_require_global_admin_blocks_non_admin(self):
        non_admin = SimpleNamespace(group="Group_admin", groups=["Group_admin"])
        with self.assertRaises(HTTPException) as ctx:
            _require_global_admin(non_admin)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_require_global_admin_allows_admin(self):
        admin = SimpleNamespace(group="Global_admin", groups=["Global_admin"])
        _require_global_admin(admin)

    def test_normalize_tag_list_deduplicates_and_splits(self):
        self.assertEqual(normalize_tag_list("作风管理，考核制度、作风管理; 战略市场"), ["作风管理", "考核制度", "战略市场"])
        self.assertEqual(normalize_tag_list([" 北海 ", "", "香海", "北海"]), ["北海", "香海"])
        self.assertEqual(normalize_tag_list(None), [])

    def test_normalize_date_str(self):
        self.assertEqual(normalize_date_str("2026-12-22"), "2026-12-22")
        with self.assertRaises(ValueError):
            normalize_date_str("2026-13-40")

    def test_prepare_entry_fields_auto_marks_golden_when_line_given(self):
        item = _prepare_entry_fields(
            {
                "quote": "每天多补近1000吨水，相当于半台水炉的出力。",
                "golden_line": "每天多补近1000吨水，相当于半台水炉的出力。",
                "topics": ["供热运行", "降本算账"],
                "units": ["全集团"],
            }
        )
        self.assertEqual(item["speaker"], "王总")
        self.assertTrue(item["is_golden"])
        self.assertEqual(item["topics"], ["供热运行", "降本算账"])

    def test_parse_import_sessions_supports_object_and_auto_seq(self):
        sessions = parse_import_sessions(
            {
                "meeting_date": "2026-12-25",
                "meeting_title": "测试专题会",
                "entries": [
                    {"quote": "第一句原话", "topics": "作风管理"},
                    {"seq": 2, "speaker": "张总", "quote": "第二句原话", "is_golden": True, "golden_line": "金句"},
                ],
            }
        )
        self.assertEqual(len(sessions), 1)
        self.assertEqual([e["seq"] for e in sessions[0]["entries"]], [1, 2])
        self.assertEqual(sessions[0]["entries"][1]["speaker"], "张总")


if __name__ == "__main__":
    unittest.main()
