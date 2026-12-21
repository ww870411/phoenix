# -*- coding: utf-8 -*-
"""Cloudflare R2 对象存储备份服务（纯 Python S3 SigV4 实现 + 分片上传 + 业务目录打包）。"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import tarfile
import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple
from urllib.parse import quote, urlparse

import httpx

logger = logging.getLogger(__name__)
EAST_8 = timezone(timedelta(hours=8))

R2_CONFIG_FILENAME = "r2_backup_config.json"
R2_STAGING_DIRNAME = ".r2_staging"
MULTIPART_THRESHOLD_BYTES = 16 * 1024 * 1024  # 超过 16 MiB 自动启用分片上传
MULTIPART_PART_SIZE_BYTES = 8 * 1024 * 1024   # 单片 8 MiB（满足 S3/R2 最小 5 MiB 要求）
RANGE_DOWNLOAD_THRESHOLD_BYTES = 8 * 1024 * 1024  # 超过 8 MiB 自动启用并发 Range 分片下载
RANGE_DOWNLOAD_WORKERS = 12                       # 默认 12 路并发连接跑满 Cloudflare R2 链路
RANGE_DOWNLOAD_MIN_PART_BYTES = 2 * 1024 * 1024   # 单片最小 2 MiB
RANGE_DOWNLOAD_MAX_PART_BYTES = 8 * 1024 * 1024   # 单片最大 8 MiB
STREAM_CHUNK_BYTES = 1024 * 1024                  # 流式读写块大小 1 MiB


class R2CancelledError(Exception):
    """用户主动取消 R2 上传任务时抛出。"""


class R2StorageError(Exception):
    """Cloudflare R2 S3 接口调用异常。"""

    def __init__(self, status_code: int, code: str, message: str):
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(f"R2 请求失败 (HTTP {status_code}, {code}): {message}")


def get_r2_config_path(data_root: Path) -> Path:
    """获取 R2 备份配置文件路径。"""
    return data_root / "shared" / R2_CONFIG_FILENAME


def get_r2_staging_dir(data_root: Path) -> Path:
    """获取 R2 临时打包暂存目录路径。"""
    return data_root / "shared" / R2_STAGING_DIRNAME


def default_r2_config() -> Dict[str, Any]:
    """返回默认 R2 配置结构。"""
    return {
        "account_id": "",
        "endpoint_url": "",
        "bucket_name": "",
        "access_key_id": "",
        "secret_access_key": "",
        "region": "auto",
        "prefix": "phoenix-backups",
        "last_backup_at": "",
        "last_backup_status": "",
        "last_backup_message": "",
        "last_backup_prefix": "",
    }


def load_r2_config(data_root: Path) -> Dict[str, Any]:
    """从磁盘加载 R2 备份配置。"""
    cfg = default_r2_config()
    cfg_path = get_r2_config_path(data_root)
    if cfg_path.exists():
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                saved = json.load(f)
                if isinstance(saved, dict):
                    cfg.update(saved)
        except Exception as exc:
            logger.warning("读取 R2 配置文件失败 (%s): %s", cfg_path, exc)
    return cfg


def save_r2_config(data_root: Path, cfg: Dict[str, Any]) -> None:
    """持久化保存 R2 备份配置到磁盘。"""
    cfg_path = get_r2_config_path(data_root)
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def resolve_endpoint_url(cfg: Dict[str, Any]) -> str:
    """解析并校验 R2 S3 API Endpoint URL。"""
    raw_endpoint = str(cfg.get("endpoint_url") or "").strip().rstrip("/")
    account_id = str(cfg.get("account_id") or "").strip()
    if not raw_endpoint and account_id:
        raw_endpoint = f"https://{account_id}.r2.cloudflarestorage.com"
    if not raw_endpoint:
        raise ValueError("请填写 Cloudflare R2 Endpoint URL 或 Account ID")

    parsed = urlparse(raw_endpoint)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Endpoint URL 格式无效: {raw_endpoint}")
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path.rstrip('/')}"


def normalize_prefix(prefix: str) -> str:
    """规范化 R2 对象目录前缀（去除首尾斜杠）。"""
    return "/".join(seg for seg in str(prefix or "").strip().split("/") if seg)


def mask_r2_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """生成脱敏后的前端展示配置（不返回完整 Secret Access Key）。"""
    secret = str(cfg.get("secret_access_key") or "")
    secret_masked = (
        f"{secret[:4]}...{secret[-4:]}"
        if len(secret) > 10
        else ("已配置" if secret else "")
    )
    resolved_endpoint = ""
    try:
        resolved_endpoint = resolve_endpoint_url(cfg)
    except ValueError:
        resolved_endpoint = str(cfg.get("endpoint_url") or "").strip()

    return {
        "account_id": str(cfg.get("account_id") or ""),
        "endpoint_url": str(cfg.get("endpoint_url") or ""),
        "resolved_endpoint_url": resolved_endpoint,
        "bucket_name": str(cfg.get("bucket_name") or ""),
        "access_key_id": str(cfg.get("access_key_id") or ""),
        "has_secret_access_key": bool(secret),
        "secret_access_key_masked": secret_masked,
        "region": str(cfg.get("region") or "auto") or "auto",
        "prefix": normalize_prefix(str(cfg.get("prefix") or "phoenix-backups")) or "phoenix-backups",
        "last_backup_at": str(cfg.get("last_backup_at") or ""),
        "last_backup_status": str(cfg.get("last_backup_status") or ""),
        "last_backup_message": str(cfg.get("last_backup_message") or ""),
        "last_backup_prefix": str(cfg.get("last_backup_prefix") or ""),
    }


def format_size_human(size_bytes: int) -> str:
    """将字节数格式化为可读字符串。"""
    if size_bytes >= 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"
    if size_bytes >= 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.2f} MB"
    if size_bytes >= 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes} B"


def format_timestamp_east8(raw_value: str) -> str:
    """将 S3/R2 返回的 UTC ISO-8601 或 HTTP-date 时间字符串转换为东八区 YYYY-MM-DD HH:MM:SS。"""
    text = str(raw_value or "").strip()
    if not text:
        return ""
    parsed: Optional[datetime] = None
    try:
        iso_text = text[:-1] + "+00:00" if text.endswith("Z") else text
        parsed = datetime.fromisoformat(iso_text)
    except ValueError:
        try:
            parsed = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            parsed = None
    if parsed is None:
        return text
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(EAST_8).strftime("%Y-%m-%d %H:%M:%S")


def compute_file_sha256(file_path: Path) -> str:
    """计算本地文件 SHA-256 摘要。"""
    digest = hashlib.sha256()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _hmac_sha256(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _derive_sigv4_key(secret_key: str, date_stamp: str, region: str, service: str) -> bytes:
    k_date = _hmac_sha256(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, service)
    return _hmac_sha256(k_service, "aws4_request")


def _parse_s3_error(status_code: int, body_text: str) -> R2StorageError:
    code = f"HTTP_{status_code}"
    message = (body_text or "").strip()[:400] or f"HTTP 状态码 {status_code}"
    if body_text and "<" in body_text:
        try:
            root = ET.fromstring(body_text)
            c_el = root.find("Code")
            m_el = root.find("Message")
            if c_el is not None and c_el.text:
                code = c_el.text.strip()
            if m_el is not None and m_el.text:
                message = m_el.text.strip()
        except ET.ParseError:
            pass
    return R2StorageError(status_code=status_code, code=code, message=message)


def _strip_xml_ns(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


class R2S3Client:
    """基于 httpx 与 AWS SigV4 的 Cloudflare R2 S3 兼容客户端。"""

    def __init__(
        self,
        endpoint_url: str,
        bucket_name: str,
        access_key_id: str,
        secret_access_key: str,
        region: str = "auto",
        timeout_seconds: float = 120.0,
    ):
        self.endpoint_url = endpoint_url.rstrip("/")
        self.bucket_name = bucket_name.strip()
        self.access_key_id = access_key_id.strip()
        self.secret_access_key = secret_access_key.strip()
        self.region = (region or "auto").strip()
        self.timeout_seconds = timeout_seconds

        if not self.bucket_name:
            raise ValueError("请填写 R2 Bucket 名称")
        if not self.access_key_id or not self.secret_access_key:
            raise ValueError("请填写 R2 Access Key ID 与 Secret Access Key")

        parsed = urlparse(self.endpoint_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(f"Endpoint URL 格式无效: {self.endpoint_url}")
        self._base_path = parsed.path.rstrip("/")
        self._host_header = parsed.netloc

    @classmethod
    def from_config(cls, cfg: Dict[str, Any], timeout_seconds: float = 120.0) -> "R2S3Client":
        """从配置字典构造客户端实例。"""
        endpoint = resolve_endpoint_url(cfg)
        return cls(
            endpoint_url=endpoint,
            bucket_name=str(cfg.get("bucket_name") or ""),
            access_key_id=str(cfg.get("access_key_id") or ""),
            secret_access_key=str(cfg.get("secret_access_key") or ""),
            region=str(cfg.get("region") or "auto"),
            timeout_seconds=timeout_seconds,
        )

    def _build_signed_request(
        self,
        method: str,
        object_key: str = "",
        query_params: Optional[Dict[str, str]] = None,
        body: bytes = b"",
        extra_headers: Optional[Dict[str, str]] = None,
        now_utc: Optional[datetime] = None,
    ) -> Tuple[str, Dict[str, str]]:
        now = now_utc or datetime.now(timezone.utc)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = now.strftime("%Y%m%d")

        clean_key = object_key.lstrip("/")
        raw_path = f"{self._base_path}/{self.bucket_name}"
        if clean_key:
            raw_path = f"{raw_path}/{clean_key}"
        canonical_uri = quote(raw_path, safe="/-_.~")

        params = query_params or {}
        sorted_items = sorted(
            (quote(str(k), safe="-_.~"), quote(str(v), safe="-_.~"))
            for k, v in params.items()
        )
        canonical_querystring = "&".join(f"{k}={v}" for k, v in sorted_items)

        payload_hash = hashlib.sha256(body).hexdigest()
        signed_header_map = {
            "host": self._host_header,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amz_date,
        }
        canonical_headers = "".join(
            f"{k}:{signed_header_map[k]}\n" for k in sorted(signed_header_map.keys())
        )
        signed_headers = ";".join(sorted(signed_header_map.keys()))

        canonical_request = "\n".join([
            method.upper(),
            canonical_uri,
            canonical_querystring,
            canonical_headers,
            signed_headers,
            payload_hash,
        ])

        credential_scope = f"{date_stamp}/{self.region}/s3/aws4_request"
        string_to_sign = "\n".join([
            "AWS4-HMAC-SHA256",
            amz_date,
            credential_scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ])

        signing_key = _derive_sigv4_key(self.secret_access_key, date_stamp, self.region, "s3")
        signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

        authorization = (
            f"AWS4-HMAC-SHA256 Credential={self.access_key_id}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )

        url = f"{self.endpoint_url.split(self._base_path)[0] if self._base_path else self.endpoint_url}{canonical_uri}"
        if canonical_querystring:
            url = f"{url}?{canonical_querystring}"

        headers = {
            "Host": self._host_header,
            "x-amz-date": amz_date,
            "x-amz-content-sha256": payload_hash,
            "Authorization": authorization,
        }
        if extra_headers:
            headers.update(extra_headers)
        return url, headers

    def _request(
        self,
        client: httpx.Client,
        method: str,
        object_key: str = "",
        query_params: Optional[Dict[str, str]] = None,
        body: bytes = b"",
        extra_headers: Optional[Dict[str, str]] = None,
        max_retries: int = 3,
    ) -> httpx.Response:
        last_exc: Optional[Exception] = None
        for attempt in range(1, max_retries + 1):
            url, headers = self._build_signed_request(
                method=method,
                object_key=object_key,
                query_params=query_params,
                body=body,
                extra_headers=extra_headers,
            )
            try:
                resp = client.request(method=method.upper(), url=url, headers=headers, content=body)
                if resp.status_code in (408, 429, 500, 502, 503, 504) and attempt < max_retries:
                    time.sleep(min(2 ** (attempt - 1), 6))
                    continue
                if resp.status_code >= 400:
                    raise _parse_s3_error(resp.status_code, resp.text)
                return resp
            except R2StorageError:
                raise
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                if attempt < max_retries:
                    time.sleep(min(2 ** (attempt - 1), 6))
                    continue
                raise R2StorageError(504, "NetworkError", str(exc)) from exc
        raise R2StorageError(500, "UnknownError", str(last_exc or "请求失败"))

    def list_objects(self, prefix: str = "", max_objects: int = 1000) -> List[Dict[str, Any]]:
        """列举 R2 存储桶指定前缀下的对象列表。"""
        items: List[Dict[str, Any]] = []
        continuation_token: Optional[str] = None
        clean_prefix = prefix.lstrip("/")

        with httpx.Client(timeout=httpx.Timeout(self.timeout_seconds)) as client:
            while len(items) < max_objects:
                batch_limit = min(1000, max_objects - len(items))
                params: Dict[str, str] = {
                    "list-type": "2",
                    "max-keys": str(batch_limit),
                }
                if clean_prefix:
                    params["prefix"] = clean_prefix
                if continuation_token:
                    params["continuation-token"] = continuation_token

                resp = self._request(client, "GET", query_params=params, max_retries=2)
                root = ET.fromstring(resp.text)

                is_truncated = False
                next_token = ""
                for child in root:
                    tag = _strip_xml_ns(child.tag)
                    if tag == "IsTruncated" and (child.text or "").strip().lower() == "true":
                        is_truncated = True
                    elif tag == "NextContinuationToken" and child.text:
                        next_token = child.text.strip()
                    elif tag == "Contents":
                        obj: Dict[str, Any] = {}
                        for field in child:
                            ftag = _strip_xml_ns(field.tag)
                            if ftag == "Key":
                                obj["key"] = field.text or ""
                            elif ftag == "LastModified":
                                raw_lm = (field.text or "").strip()
                                obj["last_modified_utc"] = raw_lm
                                obj["last_modified"] = format_timestamp_east8(raw_lm)
                            elif ftag == "Size":
                                obj["size"] = int(field.text or 0)
                            elif ftag == "ETag":
                                obj["etag"] = (field.text or "").strip('"')
                        if obj.get("key"):
                            obj["size_h"] = format_size_human(int(obj.get("size", 0)))
                            items.append(obj)

                if not is_truncated or not next_token:
                    break
                continuation_token = next_token

        items.sort(key=lambda x: x.get("last_modified_utc") or x.get("last_modified", ""), reverse=True)
        return items

    def test_connection(self, prefix: str = "") -> Dict[str, Any]:
        """测试 Bucket 连通性与列举权限。"""
        objs = self.list_objects(prefix=prefix, max_objects=20)
        return {
            "ok": True,
            "bucket_name": self.bucket_name,
            "endpoint_url": self.endpoint_url,
            "sample_count": len(objs),
            "latest_object": objs[0] if objs else None,
        }

    def put_bytes(
        self,
        object_key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> Dict[str, Any]:
        """直接上传内存字节对象到 R2。"""
        with httpx.Client(timeout=httpx.Timeout(self.timeout_seconds)) as client:
            resp = self._request(
                client,
                "PUT",
                object_key=object_key,
                body=data,
                extra_headers={"Content-Type": content_type},
                max_retries=3,
            )
            return {
                "key": object_key.lstrip("/"),
                "size": len(data),
                "etag": (resp.headers.get("etag") or "").strip('"'),
            }

    def delete_object(self, object_key: str) -> None:
        """删除 R2 中指定对象。"""
        with httpx.Client(timeout=httpx.Timeout(self.timeout_seconds)) as client:
            self._request(client, "DELETE", object_key=object_key, max_retries=2)

    def delete_objects(self, object_keys: List[str]) -> Dict[str, Any]:
        """批量删除 R2 中的多个对象。"""
        clean_keys = [k.strip().lstrip("/") for k in object_keys if k and k.strip().lstrip("/")]
        deleted: List[str] = []
        with httpx.Client(timeout=httpx.Timeout(self.timeout_seconds)) as client:
            for key in clean_keys:
                self._request(client, "DELETE", object_key=key, max_retries=2)
                deleted.append(key)
        return {"deleted": deleted, "deleted_count": len(deleted)}

    def head_object(self, object_key: str) -> Dict[str, Any]:
        """获取 R2 对象元数据（大小、Content-Type、ETag）。"""
        clean_key = object_key.strip().lstrip("/")
        with httpx.Client(timeout=httpx.Timeout(self.timeout_seconds)) as client:
            resp = self._request(client, "HEAD", object_key=clean_key, max_retries=2)
            raw_len = resp.headers.get("content-length")
            raw_lm = (resp.headers.get("last-modified") or "").strip()
            return {
                "key": clean_key,
                "size": int(raw_len) if raw_len and raw_len.isdigit() else None,
                "content_type": resp.headers.get("content-type") or "application/octet-stream",
                "etag": (resp.headers.get("etag") or "").strip('"'),
                "last_modified_utc": raw_lm,
                "last_modified": format_timestamp_east8(raw_lm),
            }

    def get_object_bytes(self, object_key: str) -> bytes:
        """读取 R2 中小型对象（如 manifest.json）的全部字节。"""
        clean_key = object_key.strip().lstrip("/")
        with httpx.Client(timeout=httpx.Timeout(self.timeout_seconds)) as client:
            resp = self._request(client, "GET", object_key=clean_key, max_retries=2)
            return resp.content

    def iter_object_chunks(
        self,
        object_key: str,
        chunk_size: int = STREAM_CHUNK_BYTES,
    ) -> Iterator[bytes]:
        """流式分块读取 R2 对象字节，用于后端代理向浏览器下载大文件。"""
        clean_key = object_key.strip().lstrip("/")
        url, headers = self._build_signed_request(method="GET", object_key=clean_key)
        with httpx.Client(timeout=httpx.Timeout(max(self.timeout_seconds, 300.0))) as client:
            with client.stream("GET", url, headers=headers) as resp:
                if resp.status_code >= 400:
                    body_text = resp.read().decode("utf-8", errors="ignore")
                    raise _parse_s3_error(resp.status_code, body_text)
                for chunk in resp.iter_bytes(chunk_size=chunk_size):
                    if chunk:
                        yield chunk

    @staticmethod
    def _parse_content_range(value: Optional[str]) -> Optional[Tuple[int, int, Optional[int]]]:
        if not value:
            return None
        parts = str(value).strip().split()
        if len(parts) != 2 or parts[0].lower() != "bytes" or "/" not in parts[1]:
            return None
        span, total_str = parts[1].split("/", 1)
        if "-" not in span:
            return None
        start_str, end_str = span.split("-", 1)
        if not (start_str.isdigit() and end_str.isdigit()):
            return None
        total = int(total_str) if total_str.isdigit() else None
        return int(start_str), int(end_str), total

    @staticmethod
    def _compute_range_part_size(total_size: int, workers: int) -> int:
        if total_size <= 0 or workers <= 0:
            return RANGE_DOWNLOAD_MAX_PART_BYTES
        target = total_size // max(1, workers)
        return max(RANGE_DOWNLOAD_MIN_PART_BYTES, min(RANGE_DOWNLOAD_MAX_PART_BYTES, target))

    def download_file(
        self,
        object_key: str,
        dest_path: Path,
        total_size: int = 0,
        chunk_size: int = STREAM_CHUNK_BYTES,
        range_workers: int = RANGE_DOWNLOAD_WORKERS,
        max_retries: int = 3,
        progress_cb: Optional[Callable[[int, int], None]] = None,
        cancel_cb: Optional[Callable[[], bool]] = None,
        log_cb: Optional[Callable[[str], None]] = None,
    ) -> Dict[str, Any]:
        """
        从 R2 下载对象到本地文件，同步返回 SHA-256 摘要。

        大于 `RANGE_DOWNLOAD_THRESHOLD_BYTES` 且已知总大小时，自动启用多线程并发 HTTP Range
        分片下载（每线程独立 Keep-Alive 连接 + 单分片断点重试），显著提升跨境链路吞吐。
        """
        clean_key = object_key.strip().lstrip("/")
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        if cancel_cb and cancel_cb():
            raise R2CancelledError("用户主动取消下载任务")

        expected_total = max(0, int(total_size or 0))
        effective_workers = max(1, int(range_workers or 1))
        timeout_cfg = httpx.Timeout(connect=30.0, read=max(60.0, self.timeout_seconds), write=60.0, pool=30.0)

        def _check_cancel() -> None:
            if cancel_cb and cancel_cb():
                raise R2CancelledError("用户主动取消下载任务")

        def _single_stream_download() -> Dict[str, Any]:
            url, headers = self._build_signed_request(method="GET", object_key=clean_key)
            digest = hashlib.sha256()
            downloaded = 0
            known_total = expected_total
            last_emit = 0.0
            with httpx.Client(timeout=timeout_cfg) as client:
                with client.stream("GET", url, headers=headers) as resp:
                    if resp.status_code >= 400:
                        body_text = resp.read().decode("utf-8", errors="ignore")
                        raise _parse_s3_error(resp.status_code, body_text)
                    if known_total <= 0:
                        raw_len = resp.headers.get("content-length")
                        if raw_len and raw_len.isdigit():
                            known_total = int(raw_len)
                    with open(dest_path, "wb") as f:
                        for chunk in resp.iter_bytes(chunk_size=chunk_size):
                            _check_cancel()
                            if not chunk:
                                continue
                            f.write(chunk)
                            digest.update(chunk)
                            downloaded += len(chunk)
                            now_t = time.monotonic()
                            if progress_cb and (now_t - last_emit >= 0.15 or (known_total > 0 and downloaded >= known_total)):
                                last_emit = now_t
                                progress_cb(downloaded, known_total)
            if progress_cb:
                progress_cb(downloaded, known_total or downloaded)
            return {
                "key": clean_key,
                "size": downloaded,
                "sha256": digest.hexdigest(),
            }

        if expected_total <= RANGE_DOWNLOAD_THRESHOLD_BYTES or effective_workers <= 1:
            return _single_stream_download()

        part_size = self._compute_range_part_size(expected_total, effective_workers)
        slices: List[Tuple[int, int]] = []
        cursor = 0
        while cursor < expected_total:
            s_end = min(cursor + part_size - 1, expected_total - 1)
            slices.append((cursor, s_end))
            cursor = s_end + 1

        if len(slices) <= 1:
            return _single_stream_download()

        workers = min(effective_workers, len(slices))
        if log_cb:
            log_cb(
                f"已启用 R2 并发分片下载（{workers} 路并发，共 {len(slices)} 片，单片 {format_size_human(part_size)}）"
            )

        with open(dest_path, "wb") as f:
            f.truncate(expected_total)

        file_lock = threading.Lock()
        progress_lock = threading.Lock()
        clients_lock = threading.Lock()
        thread_local = threading.local()
        worker_clients: List[httpx.Client] = []
        total_downloaded = 0
        last_emit = 0.0
        fallback_to_single = threading.Event()

        def _get_worker_client() -> httpx.Client:
            wc = getattr(thread_local, "client", None)
            if wc is None:
                wc = httpx.Client(
                    timeout=timeout_cfg,
                    limits=httpx.Limits(max_connections=4, max_keepalive_connections=2),
                )
                thread_local.client = wc
                with clients_lock:
                    worker_clients.append(wc)
            return wc

        def _add_progress(delta: int, force_emit: bool = False) -> None:
            nonlocal total_downloaded, last_emit
            if delta == 0 and not force_emit:
                return
            with progress_lock:
                total_downloaded = max(0, total_downloaded + delta)
                cur = total_downloaded
                now_t = time.monotonic()
                emit = progress_cb is not None and (
                    force_emit or now_t - last_emit >= 0.15 or cur >= expected_total
                )
                if emit:
                    last_emit = now_t
            if emit and progress_cb:
                progress_cb(cur, expected_total)

        def _fetch_slice(s_start: int, s_end: int) -> int:
            part_expected = s_end - s_start + 1
            buf = bytearray()
            live_reported = 0
            last_err: Optional[Exception] = None
            for attempt in range(1, max_retries + 1):
                _check_cancel()
                if fallback_to_single.is_set():
                    return 0
                if len(buf) < 64 * 1024:
                    if live_reported > 0:
                        _add_progress(-live_reported)
                        live_reported = 0
                    buf.clear()
                req_start = s_start + len(buf)
                url, headers = self._build_signed_request(method="GET", object_key=clean_key)
                headers["Range"] = f"bytes={req_start}-{s_end}"
                wc = _get_worker_client()
                try:
                    with wc.stream("GET", url, headers=headers) as resp:
                        if resp.status_code == 200:
                            # 服务端未返回 206 时标记回退单连接模式
                            fallback_to_single.set()
                            return 0
                        if resp.status_code in (408, 429, 500, 502, 503, 504):
                            body_text = resp.read().decode("utf-8", errors="ignore")
                            raise _parse_s3_error(resp.status_code, body_text)
                        if resp.status_code >= 400:
                            body_text = resp.read().decode("utf-8", errors="ignore")
                            raise _parse_s3_error(resp.status_code, body_text)
                        if resp.status_code != 206:
                            raise R2StorageError(resp.status_code, "UnexpectedStatus", f"分片期望 206，实际 {resp.status_code}")
                        cr = self._parse_content_range(resp.headers.get("Content-Range"))
                        if not cr or cr[0] != req_start or cr[1] != s_end:
                            raise R2StorageError(502, "InvalidContentRange", f"分片范围错位: {resp.headers.get('Content-Range')}")
                        for data in resp.iter_bytes(chunk_size=min(chunk_size, 512 * 1024)):
                            _check_cancel()
                            if fallback_to_single.is_set():
                                return 0
                            if not data:
                                continue
                            buf.extend(data)
                            live_reported += len(data)
                            _add_progress(len(data))
                    if len(buf) != part_expected:
                        raise R2StorageError(502, "TruncatedPart", f"分片截断: 期望 {part_expected}，实际 {len(buf)}")
                    with file_lock:
                        with open(dest_path, "r+b") as f:
                            f.seek(s_start)
                            f.write(buf)
                    buf.clear()
                    _add_progress(0, force_emit=True)
                    return part_expected
                except R2CancelledError:
                    raise
                except R2StorageError as exc:
                    if exc.status_code in (400, 401, 403, 404):
                        raise
                    last_err = exc
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_err = exc
                if log_cb:
                    log_cb(f"分片 [{s_start}-{s_end}] 第 {attempt}/{max_retries} 次重试: {last_err}")
                if attempt < max_retries:
                    time.sleep(min(2 ** (attempt - 1), 6))
            raise R2StorageError(502, "PartDownloadFailed", f"分片 [{s_start}-{s_end}] 重试失败: {last_err}")

        try:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [pool.submit(_fetch_slice, s0, s1) for s0, s1 in slices]
                for fut in as_completed(futures):
                    fut.result()
        finally:
            for wc in worker_clients:
                try:
                    wc.close()
                except Exception:
                    pass

        if fallback_to_single.is_set():
            if log_cb:
                log_cb("R2 未返回 206 分片响应，已自动回退单连接流式下载")
            return _single_stream_download()

        actual_size = dest_path.stat().st_size
        if actual_size != expected_total:
            raise R2StorageError(502, "SizeMismatch", f"下载总大小不一致: 期望 {expected_total}，实际 {actual_size}")
        if progress_cb:
            progress_cb(actual_size, expected_total)
        return {
            "key": clean_key,
            "size": actual_size,
            "sha256": compute_file_sha256(dest_path),
        }

    def upload_file(
        self,
        local_path: Path,
        object_key: str,
        content_type: str = "application/octet-stream",
        progress_cb: Optional[Callable[[int, int], None]] = None,
        cancel_cb: Optional[Callable[[], bool]] = None,
    ) -> Dict[str, Any]:
        """上传本地文件至 R2，大文件自动采用 Multipart 分片上传并回调进度。"""
        file_size = local_path.stat().st_size
        clean_key = object_key.lstrip("/")

        if cancel_cb and cancel_cb():
            raise R2CancelledError("用户主动取消上传任务")

        if file_size <= MULTIPART_THRESHOLD_BYTES:
            data = local_path.read_bytes()
            res = self.put_bytes(clean_key, data, content_type=content_type)
            if progress_cb:
                progress_cb(file_size, file_size)
            return res

        upload_id = ""
        uploaded_total = 0
        parts: List[Tuple[int, str]] = []

        with httpx.Client(timeout=httpx.Timeout(max(self.timeout_seconds, 180.0))) as client:
            init_resp = self._request(
                client,
                "POST",
                object_key=clean_key,
                query_params={"uploads": ""},
                extra_headers={"Content-Type": content_type},
                max_retries=3,
            )
            init_root = ET.fromstring(init_resp.text)
            for child in init_root:
                if _strip_xml_ns(child.tag) == "UploadId" and child.text:
                    upload_id = child.text.strip()
                    break
            if not upload_id:
                raise R2StorageError(500, "InvalidInitiateResponse", "R2 未返回分片 UploadId")

            try:
                with open(local_path, "rb") as f:
                    part_number = 1
                    while True:
                        if cancel_cb and cancel_cb():
                            raise R2CancelledError("用户主动取消分片上传任务")
                        chunk = f.read(MULTIPART_PART_SIZE_BYTES)
                        if not chunk:
                            break
                        part_resp = self._request(
                            client,
                            "PUT",
                            object_key=clean_key,
                            query_params={
                                "partNumber": str(part_number),
                                "uploadId": upload_id,
                            },
                            body=chunk,
                            max_retries=3,
                        )
                        etag = (part_resp.headers.get("etag") or "").strip('"')
                        if not etag:
                            raise R2StorageError(500, "MissingETag", f"分片 #{part_number} 未返回 ETag")
                        parts.append((part_number, etag))
                        uploaded_total += len(chunk)
                        if progress_cb:
                            progress_cb(uploaded_total, file_size)
                        part_number += 1

                parts_xml = "".join(
                    f"<Part><PartNumber>{num}</PartNumber><ETag>\"{etag}\"</ETag></Part>"
                    for num, etag in parts
                )
                complete_body = f"<CompleteMultipartUpload>{parts_xml}</CompleteMultipartUpload>".encode("utf-8")
                comp_resp = self._request(
                    client,
                    "POST",
                    object_key=clean_key,
                    query_params={"uploadId": upload_id},
                    body=complete_body,
                    extra_headers={"Content-Type": "application/xml"},
                    max_retries=3,
                )
                comp_etag = ""
                try:
                    comp_root = ET.fromstring(comp_resp.text)
                    for child in comp_root:
                        if _strip_xml_ns(child.tag) == "ETag" and child.text:
                            comp_etag = child.text.strip().strip('"')
                            break
                except ET.ParseError:
                    pass
                return {
                    "key": clean_key,
                    "size": file_size,
                    "etag": comp_etag,
                }
            except Exception:
                # 上传失败或被取消时清理未完成的分片，防止 R2 残留孤立碎片计费
                try:
                    self._request(
                        client,
                        "DELETE",
                        object_key=clean_key,
                        query_params={"uploadId": upload_id},
                        max_retries=1,
                    )
                except Exception as abort_exc:
                    logger.warning("清理失败分片 uploadId=%s 时出错: %s", upload_id, abort_exc)
                raise


def _classify_r2_object_kind(filename: str) -> str:
    lower = filename.lower()
    if lower == "manifest.json":
        return "manifest"
    if lower.endswith(ALLOWED_RESTORE_DB_SUFFIXES):
        return "database"
    if lower.endswith((".tar.gz", ".tgz", ".zip")):
        return "backend_data"
    return "other"


ALLOWED_RESTORE_DB_SUFFIXES: Tuple[str, ...] = (".dump", ".sql", ".bak", ".custom")


def is_database_backup_key(key: str) -> bool:
    """判断 R2 对象 Key 是否为受支持的数据库备份文件。"""
    filename = Path(str(key or "").strip()).name.lower()
    return bool(filename) and filename.endswith(ALLOWED_RESTORE_DB_SUFFIXES)


def group_objects_into_batches(objects: List[Dict[str, Any]], base_prefix: str = "") -> List[Dict[str, Any]]:
    """
    将扁平的 R2 对象列表按 `<base_prefix>/<batch_stamp>/...` 聚合为备份批次。
    """
    clean_prefix = normalize_prefix(base_prefix)
    prefix_head = f"{clean_prefix}/" if clean_prefix else ""
    batches_map: Dict[str, Dict[str, Any]] = {}

    for obj in objects:
        key = str(obj.get("key") or "").lstrip("/")
        if not key:
            continue
        rel = key[len(prefix_head):] if prefix_head and key.startswith(prefix_head) else key
        parts = [p for p in rel.split("/") if p]
        if len(parts) >= 2:
            batch_id = parts[0]
            batch_prefix = f"{clean_prefix}/{batch_id}" if clean_prefix else batch_id
            filename = parts[-1]
        else:
            batch_id = "_ungrouped"
            batch_prefix = clean_prefix
            filename = parts[0] if parts else key

        kind = _classify_r2_object_kind(filename)
        enriched = {
            **obj,
            "filename": filename,
            "kind": kind,
        }

        if batch_id not in batches_map:
            batches_map[batch_id] = {
                "batch_id": batch_id,
                "batch_label": "未分组文件" if batch_id == "_ungrouped" else batch_id,
                "batch_prefix": batch_prefix,
                "files": [],
                "keys": [],
                "file_count": 0,
                "total_size": 0,
                "latest_modified": "",
                "has_database": False,
                "has_backend_data": False,
                "manifest_key": "",
            }
        entry = batches_map[batch_id]
        entry["files"].append(enriched)
        entry["keys"].append(key)
        entry["file_count"] += 1
        entry["total_size"] += int(obj.get("size") or 0)
        lm = str(obj.get("last_modified") or "")
        if lm > entry["latest_modified"]:
            entry["latest_modified"] = lm
        if kind == "database":
            entry["has_database"] = True
        elif kind == "backend_data":
            entry["has_backend_data"] = True
        elif kind == "manifest":
            entry["manifest_key"] = key

    kind_rank = {"database": 0, "backend_data": 1, "manifest": 2, "other": 3}
    batches = list(batches_map.values())
    for b in batches:
        b["total_size_h"] = format_size_human(int(b["total_size"]))
        b["files"].sort(key=lambda item: (kind_rank.get(item.get("kind", "other"), 9), item.get("filename", "")))

    grouped = [b for b in batches if b["batch_id"] != "_ungrouped"]
    ungrouped = [b for b in batches if b["batch_id"] == "_ungrouped"]
    grouped.sort(key=lambda b: (b.get("latest_modified") or "", b["batch_id"]), reverse=True)
    return grouped + ungrouped


def package_backend_data(
    data_root: Path,
    output_tar_path: Path,
    cancel_cb: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    """
    将 backend_data 目录打包为 .tar.gz（自动排除 shared/db_backup 与临时目录）。

    说明：排除 `shared/db_backup` 是为了避免把历史数据库全量备份反复打进业务数据压缩包。
    """
    output_tar_path.parent.mkdir(parents=True, exist_ok=True)
    file_count = 0
    source_bytes = 0

    def _should_skip_rel(rel_parts: Tuple[str, ...]) -> bool:
        if not rel_parts:
            return False
        if len(rel_parts) >= 2 and rel_parts[0] == "shared" and rel_parts[1] in ("db_backup", R2_STAGING_DIRNAME):
            return True
        for part in rel_parts:
            if part == "__pycache__" or part.endswith(".pyc") or ".downloading_" in part:
                return True
        return False

    with tarfile.open(output_tar_path, "w:gz", compresslevel=6) as tar:
        for root_dir, dirnames, filenames in os.walk(data_root):
            if cancel_cb and cancel_cb():
                raise R2CancelledError("打包 backend_data 时任务被取消")

            root_path = Path(root_dir)
            rel_dir = root_path.relative_to(data_root)
            rel_parts = tuple(rel_dir.parts) if str(rel_dir) != "." else ()

            # 原地剪枝，避免递归进入被排除的目录
            kept_dirs = []
            for dname in dirnames:
                if not _should_skip_rel(rel_parts + (dname,)):
                    kept_dirs.append(dname)
            dirnames[:] = kept_dirs

            for fname in sorted(filenames):
                if cancel_cb and cancel_cb():
                    raise R2CancelledError("打包 backend_data 时任务被取消")
                f_rel = rel_parts + (fname,)
                if _should_skip_rel(f_rel):
                    continue
                full_file = root_path / fname
                if full_file.resolve() == output_tar_path.resolve():
                    continue
                if not full_file.is_file():
                    continue
                arcname = Path("backend_data").joinpath(*f_rel).as_posix()
                tar.add(full_file, arcname=arcname, recursive=False)
                file_count += 1
                try:
                    source_bytes += full_file.stat().st_size
                except OSError:
                    pass

    archive_bytes = output_tar_path.stat().st_size
    return {
        "file_count": file_count,
        "source_bytes": source_bytes,
        "archive_bytes": archive_bytes,
        "archive_size_h": format_size_human(archive_bytes),
    }


class R2UploadJob:
    """异步 R2 云端备份上传任务状态与实时进度容器。"""

    def __init__(self, job_id: str, bucket_name: str, batch_prefix: str):
        self.job_id = job_id
        self.status = "running"
        self.phase = "init"
        self.message = "正在初始化 R2 云端备份任务..."
        self.bucket_name = bucket_name
        self.batch_prefix = batch_prefix
        self.current_file = ""
        self.uploaded_bytes = 0
        self.total_bytes = 0
        self.speed_bps = 0.0
        self.logs: List[str] = []
        self.result: Optional[Dict[str, Any]] = None
        self.error: Optional[str] = None
        self.cancel_requested = False
        self.created_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
        self.finished_at: Optional[str] = None
        self._upload_started_mono: Optional[float] = None
        self.lock = threading.Lock()

    def append_log(self, line: str) -> None:
        ts = datetime.now(tz=EAST_8).strftime("%H:%M:%S")
        with self.lock:
            self.logs.append(f"[{ts}] {line}")
            if len(self.logs) > 200:
                del self.logs[:-200]

    def set_phase(self, phase: str, message: str, current_file: str = "") -> None:
        with self.lock:
            self.phase = phase
            self.message = message
            if current_file:
                self.current_file = current_file

    def update_upload_progress(self, completed_before: int, current_uploaded: int, total_all: int) -> None:
        now = time.monotonic()
        with self.lock:
            if self._upload_started_mono is None:
                self._upload_started_mono = now
            total_uploaded = completed_before + current_uploaded
            elapsed = max(0.2, now - self._upload_started_mono)
            self.uploaded_bytes = total_uploaded
            self.total_bytes = total_all
            self.speed_bps = total_uploaded / elapsed

    def snapshot(self) -> Dict[str, Any]:
        with self.lock:
            percent: Optional[float] = None
            eta_seconds: Optional[int] = None
            if self.total_bytes > 0:
                percent = round(min(100.0, (self.uploaded_bytes / self.total_bytes) * 100.0), 2)
                if self.speed_bps > 1.0 and self.uploaded_bytes < self.total_bytes:
                    eta_seconds = int((self.total_bytes - self.uploaded_bytes) / self.speed_bps)
            return {
                "ok": True,
                "job_id": self.job_id,
                "status": self.status,
                "phase": self.phase,
                "message": self.message,
                "bucket_name": self.bucket_name,
                "batch_prefix": self.batch_prefix,
                "current_file": self.current_file,
                "uploaded_bytes": self.uploaded_bytes,
                "total_bytes": self.total_bytes,
                "percent": percent,
                "speed_bps": round(self.speed_bps, 1),
                "eta_seconds": eta_seconds,
                "logs": list(self.logs),
                "result": self.result,
                "error": self.error,
                "created_at": self.created_at,
                "finished_at": self.finished_at,
            }


class R2PullJob:
    """异步 R2 云端数据库备份拉取与完整性校验任务状态容器。"""

    def __init__(self, job_id: str, bucket_name: str, object_key: str, filename: str):
        self.job_id = job_id
        self.status = "running"
        self.phase = "init"
        self.message = "正在初始化 R2 数据库备份拉取任务..."
        self.bucket_name = bucket_name
        self.object_key = object_key
        self.filename = filename
        self.downloaded_bytes = 0
        self.total_bytes = 0
        self.speed_bps = 0.0
        self.logs: List[str] = []
        self.result: Optional[Dict[str, Any]] = None
        self.error: Optional[str] = None
        self.cancel_requested = False
        self.created_at = datetime.now(tz=EAST_8).strftime("%Y-%m-%d %H:%M:%S")
        self.finished_at: Optional[str] = None
        self._download_started_mono: Optional[float] = None
        self.lock = threading.Lock()

    def append_log(self, line: str) -> None:
        ts = datetime.now(tz=EAST_8).strftime("%H:%M:%S")
        with self.lock:
            self.logs.append(f"[{ts}] {line}")
            if len(self.logs) > 200:
                del self.logs[:-200]

    def set_phase(self, phase: str, message: str) -> None:
        with self.lock:
            self.phase = phase
            self.message = message

    def update_download_progress(self, downloaded: int, total: int) -> None:
        now = time.monotonic()
        with self.lock:
            if self._download_started_mono is None:
                self._download_started_mono = now
            elapsed = max(0.2, now - self._download_started_mono)
            self.downloaded_bytes = downloaded
            self.total_bytes = total
            self.speed_bps = downloaded / elapsed

    def snapshot(self) -> Dict[str, Any]:
        with self.lock:
            percent: Optional[float] = None
            eta_seconds: Optional[int] = None
            if self.total_bytes > 0:
                percent = round(min(100.0, (self.downloaded_bytes / self.total_bytes) * 100.0), 2)
                if self.speed_bps > 1.0 and self.downloaded_bytes < self.total_bytes:
                    eta_seconds = int((self.total_bytes - self.downloaded_bytes) / self.speed_bps)
            return {
                "ok": True,
                "job_id": self.job_id,
                "status": self.status,
                "phase": self.phase,
                "message": self.message,
                "bucket_name": self.bucket_name,
                "object_key": self.object_key,
                "filename": self.filename,
                "downloaded_bytes": self.downloaded_bytes,
                "total_bytes": self.total_bytes,
                "percent": percent,
                "speed_bps": round(self.speed_bps, 1),
                "eta_seconds": eta_seconds,
                "logs": list(self.logs),
                "result": self.result,
                "error": self.error,
                "created_at": self.created_at,
                "finished_at": self.finished_at,
            }
