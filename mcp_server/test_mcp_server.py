# -*- coding: utf-8 -*-
"""Phoenix 日报只读 MCP Server 与 OAuth 2.1 全链路单元测试（不依赖真实后端进程）。"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import re
from pathlib import Path
from typing import Any, Dict
from urllib.parse import parse_qs, urlparse

import httpx
from starlette.testclient import TestClient

from mcp_server import phoenix_daily_report_mcp as srv
from mcp_server.oauth_provider import PhoenixOAuthProvider


class _FakeResponse:
    def __init__(self, status_code: int, payload: Dict[str, Any]):
        self.status_code = status_code
        self._payload = payload
        self.text = str(payload)

    def json(self) -> Dict[str, Any]:
        return self._payload


def test_tools_registered():
    tools = asyncio.run(srv.mcp.list_tools())
    names = sorted(t.name for t in tools)
    assert names == [
        "get_daily_report_schema",
        "query_daily_report_batch",
        "query_daily_report_metrics",
    ]


def test_tool_calls_forward_headers_and_payload(monkeypatch):
    monkeypatch.setenv("PHOENIX_API_BASE_URL", "http://127.0.0.1:9999/")
    monkeypatch.setenv("PHOENIX_DATA_READER_API_KEY", "test-mcp-key")
    recorded = []

    class _FakeClient:
        def __init__(self, timeout):
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def request(self, method, url, params=None, json=None, headers=None):
            recorded.append({"method": method, "url": url, "json": json, "headers": headers})
            return _FakeResponse(200, {"ok": True, "echo_url": url})

    monkeypatch.setattr(srv.httpx, "Client", _FakeClient)

    schema_res = srv.get_daily_report_schema()
    assert schema_res["ok"] is True
    assert recorded[-1]["method"] == "GET"
    assert recorded[-1]["url"] == "http://127.0.0.1:9999/api/v1/projects/daily_report_25_26/data-reader/schema"
    assert recorded[-1]["headers"]["X-API-Key"] == "test-mcp-key"

    query_res = srv.query_daily_report_metrics(
        unit_key="BeiHai",
        metrics=["amount_heat_supply", "aver_temp"],
        start_date="2026-12-15",
        end_date="2026-12-20",
        analysis_mode="daily",
        north_three_scope="exclude",
        include_timeline=False,
    )
    assert query_res["ok"] is True
    assert recorded[-1]["method"] == "POST"
    assert recorded[-1]["url"].endswith("/query")
    assert recorded[-1]["json"] == {
        "unit_key": "BeiHai",
        "metrics": ["amount_heat_supply", "aver_temp"],
        "start_date": "2026-12-15",
        "end_date": "2026-12-20",
        "analysis_mode": "daily",
        "north_three_scope": "exclude",
        "include_timeline": False,
    }

    batch_res = srv.query_daily_report_batch(
        unit_keys=["BeiHai", "XiangHai"],
        metrics=["amount_heat_supply"],
        start_date="2026-12-20",
    )
    assert batch_res["ok"] is True
    assert recorded[-1]["url"].endswith("/query-batch")
    assert recorded[-1]["json"]["include_timeline"] is False


def test_http_and_connect_errors_return_structured_dict(monkeypatch):
    monkeypatch.setenv("PHOENIX_API_BASE_URL", "http://127.0.0.1:9999")

    class _ErrStatusClient:
        def __init__(self, timeout):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def request(self, **_kwargs):
            return _FakeResponse(401, {"detail": "缺少有效凭证"})

    monkeypatch.setattr(srv.httpx, "Client", _ErrStatusClient)
    err_res = srv.get_daily_report_schema()
    assert err_res["ok"] is False
    assert err_res["status_code"] == 401
    assert "缺少有效凭证" in err_res["error"]

    class _ConnErrClient:
        def __init__(self, timeout):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def request(self, **_kwargs):
            raise httpx.ConnectError("refused")

    monkeypatch.setattr(srv.httpx, "Client", _ConnErrClient)
    conn_res = srv.get_daily_report_schema()
    assert conn_res["ok"] is False
    assert "无法连接到 Phoenix 后端" in conn_res["error"]


def _make_pkce_pair():
    verifier = "phoenix-pkce-verifier-0123456789abcdef0123456789abcdef"
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def test_oauth_full_lifecycle_and_persistence(tmp_path: Path, monkeypatch):
    state_file = tmp_path / "oauth_state.json"
    server, provider = srv._create_mcp_server(
        host="0.0.0.0",
        port=8765,
        oauth_enabled=True,
        public_url="https://platform.smartview.top",
        state_file=str(state_file),
    )
    assert provider is not None

    # 模拟后端登录和权限检查
    def _fake_auth(username: str, password: str):
        if username == "ww" and password == "correct-pass":
            return "phoenix-real-session-token", None
        return None, "用户名或密码不正确。"

    monkeypatch.setattr(provider, "_authenticate_phoenix_user", _fake_auth)

    app = server.streamable_http_app()
    base_headers = {"host": "platform.smartview.top"}

    with TestClient(app) as client:
        # 1. 健康检查
        assert client.get("/healthz", headers=base_headers).status_code == 200

        # 2. RFC 9728 Protected Resource Metadata & OAuth Authorization Server Metadata
        prm = client.get("/.well-known/oauth-protected-resource/mcp", headers=base_headers)
        assert prm.status_code == 200
        assert prm.json()["resource"] == "https://platform.smartview.top/mcp"

        asm = client.get("/.well-known/oauth-authorization-server", headers=base_headers)
        assert asm.status_code == 200
        asm_data = asm.json()
        assert asm_data["authorization_endpoint"].endswith("/authorize")
        assert asm_data["token_endpoint"].endswith("/token")
        assert asm_data["registration_endpoint"].endswith("/register")

        # 3. 未授权访问 /mcp -> 401
        unauth = client.post(
            "/mcp",
            headers={**base_headers, "Accept": "application/json, text/event-stream"},
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert unauth.status_code == 401
        assert "resource_metadata" in unauth.headers.get("www-authenticate", "")

        # 4. 动态客户端注册 (DCR)
        reg = client.post(
            "/register",
            headers=base_headers,
            json={
                "client_name": "ChatGPT",
                "redirect_uris": ["https://chatgpt.com/connector_platform_oauth_redirect"],
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "token_endpoint_auth_method": "none",
            },
        )
        assert reg.status_code == 201, reg.text
        client_id = reg.json()["client_id"]

        # 5. 发起 /authorize（带 PKCE S256 与 resource）
        verifier, challenge = _make_pkce_pair()
        auth_resp = client.get(
            "/authorize",
            headers=base_headers,
            params={
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": "https://chatgpt.com/connector_platform_oauth_redirect",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "xyz-state",
                "scope": "phoenix:read",
                "resource": "https://platform.smartview.top/mcp",
            },
            follow_redirects=False,
        )
        assert auth_resp.status_code == 302
        login_loc = auth_resp.headers["location"]
        assert "/mcp-oauth/login?req=" in login_loc

        # 6. 打开授权页并提取 CSRF 与 req
        page = client.get(login_loc, headers=base_headers)
        assert page.status_code == 200
        assert "Phoenix 日报数据只读授权" in page.text
        req_match = re.search(r'name="req" value="([^"]+)"', page.text)
        csrf_match = re.search(r'name="csrf" value="([^"]+)"', page.text)
        assert req_match and csrf_match
        req_id, csrf = req_match.group(1), csrf_match.group(1)

        # 7. 错误密码 -> 401 且提示重试次数
        bad_login = client.post(
            "/mcp-oauth/login",
            headers=base_headers,
            data={"req": req_id, "csrf": csrf, "username": "ww", "password": "wrong"},
            follow_redirects=False,
        )
        assert bad_login.status_code == 401
        assert "还可重试 4 次" in bad_login.text

        # 8. 正确密码 -> 302 重定向携带 code & state
        ok_login = client.post(
            "/mcp-oauth/login",
            headers=base_headers,
            data={"req": req_id, "csrf": csrf, "username": "ww", "password": "correct-pass"},
            follow_redirects=False,
        )
        assert ok_login.status_code == 302
        cb = urlparse(ok_login.headers["location"])
        assert cb.hostname == "chatgpt.com"
        cb_qs = parse_qs(cb.query)
        assert cb_qs["state"] == ["xyz-state"]
        code = cb_qs["code"][0]

        # 9. /token 换取 access_token 与 refresh_token
        tok = client.post(
            "/token",
            headers=base_headers,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": "https://chatgpt.com/connector_platform_oauth_redirect",
                "client_id": client_id,
                "code_verifier": verifier,
                "resource": "https://platform.smartview.top/mcp",
            },
        )
        assert tok.status_code == 200, tok.text
        tok_data = tok.json()
        access_token = tok_data["access_token"]
        refresh_token = tok_data["refresh_token"]
        assert provider.get_phoenix_session_token(access_token) == "phoenix-real-session-token"

        # 10. 携带 Bearer access_token 访问 /mcp（initialize）
        mcp_init = client.post(
            "/mcp",
            headers={
                **base_headers,
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/json, text/event-stream",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest-client", "version": "1.0"},
                },
            },
        )
        assert mcp_init.status_code == 200, mcp_init.text
        assert "phoenix-daily-report" in mcp_init.text

        # 11. 持久化验证：新建 provider 可读回 client 与 access_token
        reloaded = PhoenixOAuthProvider(
            api_base_url="http://backend:8000",
            resource_server_url="https://platform.smartview.top/mcp",
            state_file=str(state_file),
        )
        assert reloaded.get_phoenix_session_token(access_token) == "phoenix-real-session-token"
        assert asyncio.run(reloaded.get_client(client_id)) is not None

        # 12. 刷新令牌轮换：旧 access_token 失效
        ref = client.post(
            "/token",
            headers=base_headers,
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id,
                "resource": "https://platform.smartview.top/mcp",
            },
        )
        assert ref.status_code == 200, ref.text
        new_access = ref.json()["access_token"]
        assert new_access != access_token

        old_call = client.post(
            "/mcp",
            headers={
                **base_headers,
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/json, text/event-stream",
            },
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        assert old_call.status_code == 401

        # 13. 撤销新令牌 -> 再次调用 401（mcp 1.30 RevocationRequest 校验 client_secret 字段存在）
        rev = client.post(
            "/revoke",
            headers=base_headers,
            data={
                "token": new_access,
                "token_type_hint": "access_token",
                "client_id": client_id,
                "client_secret": "",
            },
        )
        assert rev.status_code == 200, rev.text

        after_rev = client.post(
            "/mcp",
            headers={
                **base_headers,
                "Authorization": f"Bearer {new_access}",
                "Accept": "application/json, text/event-stream",
            },
            json={"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}},
        )
        assert after_rev.status_code == 401
