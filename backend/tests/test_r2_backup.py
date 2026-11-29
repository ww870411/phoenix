# -*- coding: utf-8 -*-
"""Cloudflare R2 云端备份服务与管理后台接口单元测试。"""
from __future__ import annotations

import json
import tarfile
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from fastapi import HTTPException

from backend.api.v1 import admin_console
from backend.services import r2_backup


class R2BackupServiceTests(unittest.TestCase):
    """验证 R2 配置管理、SigV4 签名、分片上传、目录打包排除与后台接口。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_config_save_load_and_mask(self) -> None:
        cfg = {
            "account_id": "acc123456",
            "endpoint_url": "",
            "bucket_name": "phoenix-bk",
            "access_key_id": "ak_test_001",
            "secret_access_key": "sk_super_secret_987654",
            "region": "auto",
            "prefix": "/phoenix/prod/",
        }
        r2_backup.save_r2_config(self.tmp_dir, cfg)
        loaded = r2_backup.load_r2_config(self.tmp_dir)
        self.assertEqual(loaded["bucket_name"], "phoenix-bk")
        self.assertEqual(
            r2_backup.resolve_endpoint_url(loaded),
            "https://acc123456.r2.cloudflarestorage.com",
        )

        masked = r2_backup.mask_r2_config(loaded)
        self.assertNotIn("secret_access_key", masked)
        self.assertTrue(masked["has_secret_access_key"])
        self.assertEqual(masked["secret_access_key_masked"], "sk_s...7654")
        self.assertEqual(masked["prefix"], "phoenix/prod")
        self.assertEqual(masked["resolved_endpoint_url"], "https://acc123456.r2.cloudflarestorage.com")

    def test_sigv4_signing_deterministic(self) -> None:
        client = r2_backup.R2S3Client(
            endpoint_url="https://acc123.r2.cloudflarestorage.com",
            bucket_name="my-bucket",
            access_key_id="AKIAEXAMPLE",
            secret_access_key="SECRETKEYEXAMPLE",
            region="auto",
        )
        fixed_now = datetime(2026, 11, 29, 2, 0, 0, tzinfo=timezone.utc)
        url, headers = client._build_signed_request(
            method="POST",
            object_key="phoenix/20261129_100000/test 文件.dump",
            query_params={"uploads": ""},
            body=b"",
            now_utc=fixed_now,
        )
        self.assertEqual(
            url,
            "https://acc123.r2.cloudflarestorage.com/my-bucket/phoenix/20261129_100000/test%20%E6%96%87%E4%BB%B6.dump?uploads=",
        )
        self.assertEqual(headers["x-amz-date"], "20261129T020000Z")
        self.assertIn("Credential=AKIAEXAMPLE/20261129/auto/s3/aws4_request", headers["Authorization"])
        self.assertIn("SignedHeaders=host;x-amz-content-sha256;x-amz-date", headers["Authorization"])

    def test_package_backend_data_excludes_db_backup_and_temp(self) -> None:
        (self.tmp_dir / "shared" / "auth").mkdir(parents=True)
        (self.tmp_dir / "shared" / "db_backup").mkdir(parents=True)
        (self.tmp_dir / "shared" / r2_backup.R2_STAGING_DIRNAME).mkdir(parents=True)
        (self.tmp_dir / "projects" / "daily_report_25_26" / "__pycache__").mkdir(parents=True)

        (self.tmp_dir / "shared" / "auth" / "accounts.json").write_text('{"ok":true}', encoding="utf-8")
        (self.tmp_dir / "shared" / "db_backup" / "old.dump").write_bytes(b"BIGDUMP" * 100)
        (self.tmp_dir / "shared" / r2_backup.R2_STAGING_DIRNAME / "tmp.tar.gz").write_bytes(b"TMP")
        (self.tmp_dir / "projects" / "daily_report_25_26" / "cfg.json").write_text("{}", encoding="utf-8")
        (self.tmp_dir / "projects" / "daily_report_25_26" / "__pycache__" / "a.pyc").write_bytes(b"PYC")
        (self.tmp_dir / "projects" / "daily_report_25_26" / "part.downloading_123").write_bytes(b"DL")

        out_tar = self.tmp_dir / "shared" / r2_backup.R2_STAGING_DIRNAME / "out.tar.gz"
        info = r2_backup.package_backend_data(self.tmp_dir, out_tar)
        self.assertEqual(info["file_count"], 2)

        with tarfile.open(out_tar, "r:gz") as tar:
            names = set(tar.getnames())
        self.assertEqual(
            names,
            {
                "backend_data/shared/auth/accounts.json",
                "backend_data/projects/daily_report_25_26/cfg.json",
            },
        )

    def test_list_objects_with_pagination(self) -> None:
        client = r2_backup.R2S3Client(
            endpoint_url="https://acc123.r2.cloudflarestorage.com",
            bucket_name="my-bucket",
            access_key_id="AK",
            secret_access_key="SK",
        )
        page1_xml = """<?xml version="1.0" encoding="UTF-8"?>
        <ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
          <IsTruncated>true</IsTruncated>
          <NextContinuationToken>tok2</NextContinuationToken>
          <Contents>
            <Key>phoenix-backups/20261129_090000/a.dump</Key>
            <LastModified>2026-11-29T01:00:00.000Z</LastModified>
            <ETag>"etag1"</ETag>
            <Size>1024</Size>
          </Contents>
        </ListBucketResult>"""
        page2_xml = """<?xml version="1.0" encoding="UTF-8"?>
        <ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
          <IsTruncated>false</IsTruncated>
          <Contents>
            <Key>phoenix-backups/20261129_100000/b.tar.gz</Key>
            <LastModified>2026-11-29T02:00:00.000Z</LastModified>
            <ETag>"etag2"</ETag>
            <Size>2048</Size>
          </Contents>
        </ListBucketResult>"""

        calls = []

        def _fake_request(_self, _http_client, method, object_key="", query_params=None, **_kwargs):
            calls.append((method, query_params))
            text = page1_xml if "continuation-token" not in (query_params or {}) else page2_xml
            return httpx.Response(200, text=text)

        with patch.object(r2_backup.R2S3Client, "_request", _fake_request):
            objs = client.list_objects(prefix="phoenix-backups")

        self.assertEqual(len(calls), 2)
        self.assertEqual(len(objs), 2)
        self.assertEqual(objs[0]["key"], "phoenix-backups/20261129_100000/b.tar.gz")
        self.assertEqual(objs[1]["size"], 1024)

    def test_multipart_upload_and_abort_on_failure(self) -> None:
        client = r2_backup.R2S3Client(
            endpoint_url="https://acc123.r2.cloudflarestorage.com",
            bucket_name="my-bucket",
            access_key_id="AK",
            secret_access_key="SK",
        )
        sample = self.tmp_dir / "large.dump"
        sample.write_bytes(b"X" * 150)

        seen_calls = []

        def _fake_req_ok(_self, _http_client, method, object_key="", query_params=None, body=b"", **_kwargs):
            seen_calls.append((method, dict(query_params or {}), len(body)))
            qp = query_params or {}
            if method == "POST" and "uploads" in qp:
                return httpx.Response(200, text="<InitiateMultipartUploadResult><UploadId>up_1</UploadId></InitiateMultipartUploadResult>")
            if method == "PUT" and "partNumber" in qp:
                return httpx.Response(200, headers={"ETag": f'"e{qp["partNumber"]}"'})
            if method == "POST" and "uploadId" in qp:
                return httpx.Response(200, text='<CompleteMultipartUploadResult><ETag>"final-2"</ETag></CompleteMultipartUploadResult>')
            raise AssertionError(f"Unexpected call: {method} {qp}")

        progress_events = []
        with (
            patch.object(r2_backup, "MULTIPART_THRESHOLD_BYTES", 100),
            patch.object(r2_backup, "MULTIPART_PART_SIZE_BYTES", 60),
            patch.object(r2_backup.R2S3Client, "_request", _fake_req_ok),
        ):
            res = client.upload_file(
                sample,
                "bk/large.dump",
                progress_cb=lambda done, total: progress_events.append((done, total)),
            )

        self.assertEqual(res["etag"], "final-2")
        self.assertEqual(progress_events[-1], (150, 150))
        self.assertEqual([c[0] for c in seen_calls], ["POST", "PUT", "PUT", "PUT", "POST"])

        # 测试中途失败时自动触发 AbortMultipartUpload
        abort_calls = []

        def _fake_req_fail(_self, _http_client, method, object_key="", query_params=None, **_kwargs):
            qp = query_params or {}
            if method == "POST" and "uploads" in qp:
                return httpx.Response(200, text="<InitiateMultipartUploadResult><UploadId>up_fail</UploadId></InitiateMultipartUploadResult>")
            if method == "PUT" and qp.get("partNumber") == "1":
                raise r2_backup.R2StorageError(502, "BadGateway", "part failed")
            if method == "DELETE" and qp.get("uploadId") == "up_fail":
                abort_calls.append(qp)
                return httpx.Response(204)
            raise AssertionError(f"Unexpected fail-path call: {method} {qp}")

        with (
            patch.object(r2_backup, "MULTIPART_THRESHOLD_BYTES", 100),
            patch.object(r2_backup, "MULTIPART_PART_SIZE_BYTES", 60),
            patch.object(r2_backup.R2S3Client, "_request", _fake_req_fail),
        ):
            with self.assertRaises(r2_backup.R2StorageError):
                client.upload_file(sample, "bk/large.dump")
        self.assertEqual(len(abort_calls), 1)

    def test_admin_console_r2_endpoints_and_upload_execution(self) -> None:
        fake_session = SimpleNamespace(username="admin", unit="系统管理员", group="Global_admin")
        db_dir = self.tmp_dir / "shared" / "db_backup"
        db_dir.mkdir(parents=True)
        (self.tmp_dir / "shared" / "auth").mkdir(parents=True)
        (self.tmp_dir / "shared" / "auth" / "users.json").write_text('{"u":1}', encoding="utf-8")

        fake_dump = db_dir / "phoenix_backup_20261129_100000.dump"
        fake_dump.write_bytes(b"PGDMP-DATA")

        uploaded_map = {}

        def _fake_upload_file(_self, local_path: Path, object_key: str, **_kwargs):
            uploaded_map[object_key] = local_path.read_bytes()
            return {"key": object_key, "size": local_path.stat().st_size, "etag": "etag-file"}

        def _fake_put_bytes(_self, object_key: str, data: bytes, **_kwargs):
            uploaded_map[object_key] = data
            return {"key": object_key, "size": len(data), "etag": "etag-json"}

        with (
            patch.object(admin_console, "DATA_ROOT", self.tmp_dir),
            patch.object(admin_console, "DB_BACKUP_DIR", db_dir),
            patch.object(admin_console, "_ensure_admin_console_access", return_value=None),
            patch.object(admin_console.audit_log, "append_events", return_value=None),
        ):
            save_res = admin_console.update_r2_backup_config(
                admin_console.R2ConfigPayload(
                    account_id="acc999",
                    bucket_name="prod-r2",
                    access_key_id="ak999",
                    secret_access_key="sk999_secret",
                    prefix="phoenix-prod",
                ),
                session=fake_session,
            )
            self.assertTrue(save_res["ok"])

            # 留空 secret_access_key 更新其他字段时应保留旧密钥
            admin_console.update_r2_backup_config(
                admin_console.R2ConfigPayload(prefix="phoenix-osaka"),
                session=fake_session,
            )
            cfg_loaded = r2_backup.load_r2_config(self.tmp_dir)
            self.assertEqual(cfg_loaded["secret_access_key"], "sk999_secret")
            self.assertEqual(cfg_loaded["prefix"], "phoenix-osaka")

            # 非法 db_mode=none 且不打包 backend_data 时应拒绝
            with self.assertRaises(HTTPException) as ctx:
                admin_console.start_r2_backup_upload(
                    admin_console.R2UploadStartPayload(db_mode="none", include_backend_data=False),
                    session=fake_session,
                )
            self.assertEqual(ctx.exception.status_code, 400)

            job = r2_backup.R2UploadJob("r2_test01", "prod-r2", "phoenix-osaka/20261129_100000")
            client = r2_backup.R2S3Client.from_config(cfg_loaded)
            with (
                patch.object(admin_console, "_create_pg_dump_archive", return_value=(fake_dump, fake_dump.name, fake_dump.stat().st_size, "10 B")),
                patch.object(admin_console, "_verify_pg_dump_archive", return_value=(True, None)),
                patch.object(r2_backup.R2S3Client, "upload_file", _fake_upload_file),
                patch.object(r2_backup.R2S3Client, "put_bytes", _fake_put_bytes),
            ):
                admin_console._execute_r2_upload_job(
                    job=job,
                    payload=admin_console.R2UploadStartPayload(db_mode="fresh", include_backend_data=True, note="测试上传"),
                    cfg=cfg_loaded,
                    client=client,
                    existing_db_path=None,
                    batch_stamp="20261129_100000",
                    session=fake_session,
                )

            snap = job.snapshot()
            self.assertEqual(snap["status"], "completed")
            self.assertIn("phoenix-osaka/20261129_100000/phoenix_backup_20261129_100000.dump", uploaded_map)
            self.assertIn("phoenix-osaka/20261129_100000/backend_data_20261129_100000.tar.gz", uploaded_map)
            manifest_raw = uploaded_map["phoenix-osaka/20261129_100000/manifest.json"].decode("utf-8")
            manifest_obj = json.loads(manifest_raw)
            self.assertEqual(manifest_obj["note"], "测试上传")
            self.assertEqual(manifest_obj["database"]["filename"], "phoenix_backup_20261129_100000.dump")
            self.assertEqual(manifest_obj["backend_data"]["file_count"], 2)

    def test_batch_grouping_download_manifest_and_batch_delete(self) -> None:
        objects = [
            {"key": "phoenix-osaka/20261129_110000/manifest.json", "size": 120, "last_modified": "2026-11-29T03:00:05.000Z"},
            {"key": "phoenix-osaka/20261129_110000/db.dump", "size": 1000, "last_modified": "2026-11-29T03:00:02.000Z"},
            {"key": "phoenix-osaka/20261129_110000/backend_data_20261129_110000.tar.gz", "size": 2000, "last_modified": "2026-11-29T03:00:04.000Z"},
            {"key": "phoenix-osaka/orphan.txt", "size": 50, "last_modified": "2026-11-29T04:00:00.000Z"},
        ]
        batches = r2_backup.group_objects_into_batches(objects, base_prefix="phoenix-osaka")
        self.assertEqual(len(batches), 2)
        self.assertEqual(batches[0]["batch_id"], "20261129_110000")
        self.assertEqual(batches[0]["file_count"], 3)
        self.assertEqual(batches[0]["total_size"], 3120)
        self.assertTrue(batches[0]["has_database"])
        self.assertTrue(batches[0]["has_backend_data"])
        self.assertEqual(batches[0]["manifest_key"], "phoenix-osaka/20261129_110000/manifest.json")
        self.assertEqual(batches[1]["batch_id"], "_ungrouped")

        r2_backup.save_r2_config(self.tmp_dir, {
            "account_id": "acc123",
            "bucket_name": "prod-r2",
            "access_key_id": "ak",
            "secret_access_key": "sk",
            "prefix": "phoenix-osaka",
        })
        fake_session = SimpleNamespace(username="admin", unit="系统管理员", group="Global_admin")
        deleted_batches = []

        with (
            patch.object(admin_console, "DATA_ROOT", self.tmp_dir),
            patch.object(admin_console.auth_manager, "require_session", return_value=fake_session),
            patch.object(admin_console, "_ensure_admin_console_access", return_value=None),
            patch.object(admin_console.audit_log, "append_events", return_value=None),
        ):
            with self.assertRaises(HTTPException) as ctx401:
                admin_console.download_r2_backup_object(key="phoenix-osaka/20261129_110000/db.dump", authorization=None, token=None)
            self.assertEqual(ctx401.exception.status_code, 401)

            with (
                patch.object(r2_backup.R2S3Client, "head_object", return_value={"key": "phoenix-osaka/20261129_110000/db.dump", "size": 6, "content_type": "application/octet-stream"}),
                patch.object(r2_backup.R2S3Client, "iter_object_chunks", return_value=iter([b"ABC", b"DEF"])),
            ):
                resp = admin_console.download_r2_backup_object(
                    key="phoenix-osaka/20261129_110000/db.dump",
                    authorization=None,
                    token="tok-1",
                )
                self.assertEqual(resp.headers.get("content-length"), "6")
                self.assertIn("attachment;", resp.headers.get("content-disposition", ""))

            with patch.object(r2_backup.R2S3Client, "get_object_bytes", return_value=b'{"note":"hello","total_bytes":3120}'):
                m_res = admin_console.get_r2_backup_manifest(
                    key="phoenix-osaka/20261129_110000/manifest.json",
                    session=fake_session,
                )
                self.assertTrue(m_res["ok"])
                self.assertEqual(m_res["manifest"]["note"], "hello")

            def _fake_delete_objects(_self, keys):
                deleted_batches.append(list(keys))
                return {"deleted": list(keys), "deleted_count": len(keys)}

            with patch.object(r2_backup.R2S3Client, "delete_objects", _fake_delete_objects):
                d_res = admin_console.delete_r2_backup_batch(
                    admin_console.R2BatchDeletePayload(keys=["phoenix-osaka/20261129_110000/db.dump", "phoenix-osaka/20261129_110000/manifest.json"]),
                    session=fake_session,
                )
                self.assertTrue(d_res["ok"])
                self.assertEqual(d_res["deleted_count"], 2)
                self.assertEqual(len(deleted_batches), 1)


if __name__ == "__main__":
    unittest.main()
