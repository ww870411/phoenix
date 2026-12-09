# -*- coding: utf-8 -*-
"""操作审计终端设备特征采集、设备去重统计与同设备多账号预警测试。"""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from sqlalchemy import text

from backend.api.v1 import admin_console
from backend.db.database_daily_report_25_26 import SessionLocal
from backend.services import audit_log


class AuditDeviceProfilesTests(unittest.TestCase):
    """验证终端特征写入、5 项特征指纹去重（不含分辨率）、时间边界及同 IP 多账号告警。"""

    TEST_USERS = ("__pytest_dev_u1__", "__pytest_dev_u2__")

    def setUp(self) -> None:
        self._cleanup_test_rows()

    def tearDown(self) -> None:
        self._cleanup_test_rows()

    def _cleanup_test_rows(self) -> None:
        audit_log.ensure_audit_log_table()
        session = SessionLocal()
        try:
            session.execute(
                text("DELETE FROM logs.user_device_profiles WHERE username IN :users"),
                {"users": self.TEST_USERS},
            )
            session.execute(
                text("DELETE FROM logs.system_audit_logs WHERE username IN :users"),
                {"users": self.TEST_USERS},
            )
            session.commit()
        finally:
            session.close()

    def test_device_hash_sensitivity_and_resolution_exclusion(self) -> None:
        base = audit_log._compute_device_hash("Windows 11", "Edge 131", "ANGLE (Intel UHD)", 8, 8.0)
        same_int_mem = audit_log._compute_device_hash("Windows 11", "Edge 131", "ANGLE (Intel UHD)", 8, 8)
        diff_os = audit_log._compute_device_hash("Windows 10", "Edge 131", "ANGLE (Intel UHD)", 8, 8)
        diff_browser = audit_log._compute_device_hash("Windows 11", "Chrome 131", "ANGLE (Intel UHD)", 8, 8)
        diff_gpu = audit_log._compute_device_hash("Windows 11", "Edge 131", "ANGLE (NVIDIA RTX 4060)", 8, 8)
        diff_cpu = audit_log._compute_device_hash("Windows 11", "Edge 131", "ANGLE (Intel UHD)", 16, 8)
        diff_mem = audit_log._compute_device_hash("Windows 11", "Edge 131", "ANGLE (Intel UHD)", 8, 4)

        self.assertEqual(base, same_int_mem)
        self.assertEqual(len({base, diff_os, diff_browser, diff_gpu, diff_cpu, diff_mem}), 6)

    def test_device_dedup_time_cutoff_and_shared_ip_alert(self) -> None:
        events = [
            # 早于 2026-12-09 00:00:00+08:00 的记录不应计入设备统计
            {
                "ts": "2026-12-08T23:59:59+08:00",
                "category": "navigation",
                "action": "page_open",
                "page": "/projects",
                "target": "/projects",
                "username": "__pytest_dev_u1__",
                "group": "Global_admin",
                "unit": "测试单位A",
                "client_ip": "10.10.10.88",
                "os_name": "Windows 11",
                "browser_info": "Edge 131",
                "gpu_renderer": "ANGLE (Intel UHD 770)",
                "screen_resolution": "1920x1080",
                "cpu_cores": 12,
                "device_memory": 8,
            },
            # u1 设备1，分辨率 1920x1080
            {
                "ts": "2026-12-09T08:00:00+08:00",
                "category": "navigation",
                "action": "page_open",
                "page": "/projects",
                "target": "/projects",
                "username": "__pytest_dev_u1__",
                "group": "Global_admin",
                "unit": "测试单位A",
                "client_ip": "10.10.10.88",
                "os_name": "Windows 11",
                "browser_info": "Edge 131",
                "gpu_renderer": "ANGLE (Intel UHD 770)",
                "screen_resolution": "1920x1080",
                "cpu_cores": 12,
                "device_memory": 8,
            },
            # u1 同一台设备仅外接显示器切换了分辨率 2560x1440，不应算新设备
            {
                "ts": "2026-12-09T08:05:00+08:00",
                "category": "ui",
                "action": "click",
                "page": "/projects",
                "target": "进入后台",
                "username": "__pytest_dev_u1__",
                "group": "Global_admin",
                "unit": "测试单位A",
                "client_ip": "10.10.10.88",
                "os_name": "Windows 11",
                "browser_info": "Edge 131",
                "gpu_renderer": "ANGLE (Intel UHD 770)",
                "screen_resolution": "2560x1440",
                "cpu_cores": 12,
                "device_memory": 8,
            },
            # u1 更换了浏览器 Chrome 131，应算第 2 台设备
            {
                "ts": "2026-12-09T08:10:00+08:00",
                "category": "ui",
                "action": "click",
                "page": "/projects",
                "target": "操作日志",
                "username": "__pytest_dev_u1__",
                "group": "Global_admin",
                "unit": "测试单位A",
                "client_ip": "10.10.10.89",
                "os_name": "Windows 11",
                "browser_info": "Chrome 131",
                "gpu_renderer": "ANGLE (Intel UHD 770)",
                "screen_resolution": "1920x1080",
                "cpu_cores": 12,
                "device_memory": 8,
            },
            # u2 使用与 u1 设备1 相同的 5 项特征 + 相同 IP (10.10.10.88)，应触发同设备多账号告警
            {
                "ts": "2026-12-09T08:15:00+08:00",
                "category": "navigation",
                "action": "page_open",
                "page": "/projects",
                "target": "/projects",
                "username": "__pytest_dev_u2__",
                "group": "Unit_user",
                "unit": "测试单位B",
                "client_ip": "10.10.10.88",
                "os_name": "Windows 11",
                "browser_info": "Edge 131",
                "gpu_renderer": "ANGLE (Intel UHD 770)",
                "screen_resolution": "1920x1080",
                "cpu_cores": 12,
                "device_memory": 8,
            },
        ]

        written = audit_log.append_events(events)
        self.assertEqual(written, 5)

        # 验证主审计表确实返回 6 个新字段
        queried = audit_log.query_events(days=7, username="__pytest_dev_u1__", limit=20)
        self.assertEqual(len(queried), 4)
        self.assertEqual(queried[0]["os_name"], "Windows 11")
        self.assertEqual(queried[0]["cpu_cores"], 12)
        self.assertEqual(queried[0]["device_memory"], 8.0)

        # 验证账号设备数统计：u1=2 台，u2=1 台
        fake_session = SimpleNamespace(username="admin", group="Global_admin", unit="系统管理员")
        with unittest.mock.patch.object(admin_console, "_ensure_admin_console_access", return_value=None):
            overview = admin_console.get_audit_devices_overview(session=fake_session)
            acc_map = {a["username"]: a for a in overview["accounts"]}
            self.assertIn("__pytest_dev_u1__", acc_map)
            self.assertIn("__pytest_dev_u2__", acc_map)
            self.assertEqual(acc_map["__pytest_dev_u1__"]["device_count"], 2)
            self.assertEqual(acc_map["__pytest_dev_u1__"]["event_count"], 3)
            self.assertEqual(acc_map["__pytest_dev_u2__"]["device_count"], 1)

            # 验证同 IP 同设备多账号告警
            matching_alerts = [
                a for a in overview["shared_devices"]
                if a["client_ip"] == "10.10.10.88"
                and {u["username"] for u in a["accounts"]} >= {"__pytest_dev_u1__", "__pytest_dev_u2__"}
            ]
            self.assertEqual(len(matching_alerts), 1)
            self.assertEqual(matching_alerts[0]["os_name"], "Windows 11")
            self.assertEqual(matching_alerts[0]["browser_info"], "Edge 131")

            # 验证单账号设备明细接口（u1 的设备1 记录了两种分辨率）
            u1_res = admin_console.get_audit_account_devices(username="__pytest_dev_u1__", session=fake_session)
            self.assertEqual(len(u1_res["devices"]), 2)
            edge_dev = [d for d in u1_res["devices"] if d["browser_info"] == "Edge 131"][0]
            self.assertEqual(set(edge_dev["observed_resolutions"]), {"1920x1080", "2560x1440"})
            self.assertEqual(edge_dev["event_count"], 2)


if __name__ == "__main__":
    unittest.main()
