# -*- coding: utf-8 -*-
"""
Phoenix 日报只读 MCP 的 OAuth 2.1 授权服务实现（对接平台现有账号密码登录）。

特点：
- 基于 mcp SDK 内置 OAuthAuthorizationServerProvider，提供标准 DCR、PKCE S256、
  RFC 9728 Protected Resource Metadata 与 Token 轮换/撤销能力；
- 授权页直接复用 Phoenix 后端 `POST /api/v1/auth/login` 校验用户名密码，
  并调用 `GET /api/v1/projects/daily_report_25_26/data-reader/schema` 确认项目访问权限；
- 不落盘明文密码：仅将签发的 OAuth Token 与用户 Phoenix session_token 绑定并持久化到本地 JSON，
  容器重启后 ChatGPT 无需频繁重新授权；一旦用户在 Phoenix 端修改密码、退出或被收回权限，
  后端会即时拒绝该 session_token；
- 仅签发只读 scope（默认 `phoenix:read`）。
"""

from __future__ import annotations

import html
import json
import os
import secrets
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
from pydantic import AnyHttpUrl, ValidationError
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    OAuthAuthorizationServerProvider,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

READ_SCOPE = "phoenix:read"
PROJECT_KEY = "daily_report_25_26"
LOGIN_PAGE_PATH = "/mcp-oauth/login"

AUTH_CODE_TTL_SECONDS = 300
PENDING_REQUEST_TTL_SECONDS = 600
ACCESS_TOKEN_TTL_SECONDS = int(os.getenv("PHOENIX_MCP_ACCESS_TOKEN_TTL", "3600") or "3600")
REFRESH_TOKEN_TTL_SECONDS = int(os.getenv("PHOENIX_MCP_REFRESH_TOKEN_TTL", str(90 * 24 * 3600)) or str(90 * 24 * 3600))
MAX_LOGIN_ATTEMPTS = 5


def _canonical_resource(url: str) -> str:
    return str(AnyHttpUrl(url)).removesuffix("/")


def _render_login_page(
    *,
    request_id: str,
    csrf_token: str,
    client_name: str,
    error_message: str = "",
    username_value: str = "",
    disabled: bool = False,
) -> str:
    safe_client = html.escape(client_name or "ChatGPT / MCP 客户端")
    safe_error = html.escape(error_message)
    safe_username = html.escape(username_value)
    safe_req_id = html.escape(request_id)
    safe_csrf = html.escape(csrf_token)

    error_html = (
        f'<div class="error" role="alert">{safe_error}</div>'
        if error_message
        else ""
    )
    form_html = (
        '<p class="muted">请回到 ChatGPT 重新发起授权连接。</p>'
        if disabled
        else f"""
        <form method="post" action="{LOGIN_PAGE_PATH}" autocomplete="on">
          <input type="hidden" name="req" value="{safe_req_id}" />
          <input type="hidden" name="csrf" value="{safe_csrf}" />
          <label for="username">Phoenix 账号</label>
          <input id="username" name="username" type="text" value="{safe_username}" required autofocus placeholder="请输入用户名" />
          <label for="password">登录密码</label>
          <input id="password" name="password" type="password" required placeholder="请输入密码" />
          <button type="submit">验证并授予只读权限</button>
        </form>
        """
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>授权访问 Phoenix 日报数据</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center;
      background: #f4f6fa; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
      color: #1f2937; padding: 16px;
    }}
    .card {{
      width: 100%; max-width: 420px; background: #ffffff; border-radius: 14px;
      padding: 28px 24px; box-shadow: 0 12px 36px rgba(15, 23, 42, 0.08); border: 1px solid #e5e7eb;
    }}
    h1 {{ font-size: 20px; margin: 0 0 8px; color: #0f172a; }}
    .sub {{ font-size: 13px; color: #475569; line-height: 1.6; margin: 0 0 18px; }}
    .scope {{
      background: #eff6ff; border: 1px solid #bfdbfe; color: #1e40af; border-radius: 8px;
      padding: 10px 12px; font-size: 12.5px; line-height: 1.5; margin-bottom: 18px;
    }}
    .error {{
      background: #fef2f2; border: 1px solid #fecaca; color: #991b1b; border-radius: 8px;
      padding: 10px 12px; font-size: 13px; margin-bottom: 14px;
    }}
    label {{ display: block; font-size: 13px; font-weight: 600; margin: 12px 0 6px; color: #334155; }}
    input[type="text"], input[type="password"] {{
      width: 100%; padding: 10px 12px; border: 1px solid #cbd5e1; border-radius: 8px; font-size: 14px;
      outline: none; transition: border-color 0.15s;
    }}
    input[type="text"]:focus, input[type="password"]:focus {{ border-color: #2563eb; }}
    button {{
      width: 100%; margin-top: 20px; padding: 11px; border: none; border-radius: 8px;
      background: #2563eb; color: #fff; font-size: 15px; font-weight: 600; cursor: pointer;
    }}
    button:hover {{ background: #1d4ed8; }}
    .muted {{ font-size: 13px; color: #64748b; text-align: center; margin: 18px 0 6px; }}
    .footer {{ margin-top: 16px; font-size: 12px; color: #64748b; line-height: 1.5; text-align: center; }}
  </style>
</head>
<body>
  <main class="card">
    <h1>Phoenix 日报数据只读授权</h1>
    <p class="sub">客户端 <strong>{safe_client}</strong> 请求接入您的凤凰计划（Phoenix）生产日报数据分析工具。</p>
    <div class="scope">
      <strong>授权范围（仅只读）：</strong><br />
      • 读取单位与指标目录、可用日期范围及口径配置<br />
      • 查询生产日报指标数据（含同期/计划对比）<br />
      • <strong>不会</strong>授予任何填报、审批、修改或后台管理权限
    </div>
    {error_html}
    {form_html}
    <div class="footer">本服务不保存您的登录密码；若在 Phoenix 修改密码或退出登录，授权会自动失效。</div>
  </main>
</body>
</html>"""


class PhoenixOAuthProvider(OAuthAuthorizationServerProvider[AuthorizationCode, RefreshToken, AccessToken]):
    """面向 Phoenix 日报只读 MCP 的 OAuth 2.1 Provider。"""

    def __init__(
        self,
        *,
        api_base_url: str,
        resource_server_url: str,
        state_file: Optional[str] = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        self.api_base_url = api_base_url.strip().rstrip("/")
        self.resource_server_url = _canonical_resource(resource_server_url)
        self.state_file = Path(state_file).expanduser() if state_file else None
        self.timeout_seconds = timeout_seconds

        self._lock = threading.Lock()
        self._clients: Dict[str, Dict[str, Any]] = {}
        self._pending: Dict[str, Dict[str, Any]] = {}
        self._auth_codes: Dict[str, Dict[str, Any]] = {}
        self._access_tokens: Dict[str, Dict[str, Any]] = {}
        self._refresh_tokens: Dict[str, Dict[str, Any]] = {}

        self._load_state()

    def _load_state(self) -> None:
        if not self.state_file or not self.state_file.exists():
            return
        try:
            raw = json.loads(self.state_file.read_text(encoding="utf-8"))
        except Exception:
            return
        if not isinstance(raw, dict):
            return
        with self._lock:
            self._clients = raw.get("clients") if isinstance(raw.get("clients"), dict) else {}
            self._access_tokens = raw.get("access_tokens") if isinstance(raw.get("access_tokens"), dict) else {}
            self._refresh_tokens = raw.get("refresh_tokens") if isinstance(raw.get("refresh_tokens"), dict) else {}
            self._purge_expired_locked()

    def _save_state_locked(self) -> None:
        if not self.state_file:
            return
        self._purge_expired_locked()
        payload = {
            "clients": self._clients,
            "access_tokens": self._access_tokens,
            "refresh_tokens": self._refresh_tokens,
        }
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(prefix=".oauth_state_", suffix=".tmp", dir=str(self.state_file.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(payload, fh, ensure_ascii=False)
                os.replace(tmp_path, self.state_file)
                try:
                    os.chmod(self.state_file, 0o600)
                except OSError:
                    pass
            except Exception:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
                raise
        except Exception:
            pass

    def _purge_expired_locked(self) -> None:
        now = time.time()
        self._pending = {k: v for k, v in self._pending.items() if float(v.get("expires_at", 0)) > now}
        self._auth_codes = {k: v for k, v in self._auth_codes.items() if float(v.get("expires_at", 0)) > now}
        self._access_tokens = {k: v for k, v in self._access_tokens.items() if float(v.get("expires_at", 0)) > now}
        self._refresh_tokens = {k: v for k, v in self._refresh_tokens.items() if float(v.get("expires_at", 0)) > now}

    def _normalize_resource_param(self, requested_resource: Optional[str]) -> str:
        if not requested_resource or not str(requested_resource).strip():
            return self.resource_server_url
        try:
            normalized = _canonical_resource(str(requested_resource).strip())
        except ValidationError as exc:
            raise AuthorizeError(error="invalid_target", error_description="resource 参数不是合法的 URL") from exc
        if normalized != self.resource_server_url:
            raise AuthorizeError(
                error="invalid_target",
                error_description=f"不支持的 resource：{normalized}，期望 {self.resource_server_url}",
            )
        return normalized

    async def get_client(self, client_id: str) -> Optional[OAuthClientInformationFull]:
        with self._lock:
            raw = self._clients.get(client_id)
        if not raw:
            return None
        try:
            return OAuthClientInformationFull.model_validate(raw)
        except ValidationError:
            return None

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        if not client_info.client_id:
            raise RegistrationError(error="invalid_client_metadata", error_description="缺少 client_id")
        if not client_info.redirect_uris:
            raise RegistrationError(error="invalid_redirect_uri", error_description="必须提供至少一个 redirect_uri")
        for uri in client_info.redirect_uris:
            parsed = urlparse(str(uri))
            if parsed.scheme not in ("https", "http"):
                raise RegistrationError(error="invalid_redirect_uri", error_description=f"不支持的回调协议: {uri}")
        with self._lock:
            self._clients[client_info.client_id] = client_info.model_dump(mode="json")
            self._save_state_locked()

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        resource = self._normalize_resource_param(params.resource)
        scopes = [READ_SCOPE]

        req_id = secrets.token_urlsafe(24)
        csrf_token = secrets.token_urlsafe(24)
        with self._lock:
            self._purge_expired_locked()
            self._pending[req_id] = {
                "client_id": client.client_id,
                "client_name": client.client_name or client.client_id or "MCP 客户端",
                "redirect_uri": str(params.redirect_uri),
                "redirect_uri_provided_explicitly": bool(params.redirect_uri_provided_explicitly),
                "state": params.state,
                "code_challenge": params.code_challenge,
                "scopes": scopes,
                "resource": resource,
                "csrf_token": csrf_token,
                "attempts": 0,
                "expires_at": time.time() + PENDING_REQUEST_TTL_SECONDS,
            }
        return f"{LOGIN_PAGE_PATH}?req={req_id}"

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> Optional[AuthorizationCode]:
        with self._lock:
            self._purge_expired_locked()
            raw = self._auth_codes.get(authorization_code)
        if not raw or raw.get("client_id") != client.client_id:
            return None
        return AuthorizationCode(
            code=authorization_code,
            scopes=list(raw.get("scopes") or [READ_SCOPE]),
            expires_at=float(raw["expires_at"]),
            client_id=str(raw["client_id"]),
            code_challenge=str(raw["code_challenge"]),
            redirect_uri=AnyHttpUrl(str(raw["redirect_uri"])),
            redirect_uri_provided_explicitly=bool(raw.get("redirect_uri_provided_explicitly", True)),
            resource=str(raw.get("resource") or self.resource_server_url),
            subject=str(raw.get("subject") or ""),
        )

    def _issue_token_pair_locked(
        self,
        *,
        client_id: str,
        scopes: List[str],
        resource: str,
        subject: str,
        phoenix_session_token: str,
    ) -> OAuthToken:
        now = time.time()
        access_token = secrets.token_urlsafe(32)
        refresh_token = secrets.token_urlsafe(32)
        access_expires = int(now + ACCESS_TOKEN_TTL_SECONDS)
        refresh_expires = int(now + REFRESH_TOKEN_TTL_SECONDS)

        self._access_tokens[access_token] = {
            "client_id": client_id,
            "scopes": scopes,
            "expires_at": access_expires,
            "resource": resource,
            "subject": subject,
            "phoenix_session_token": phoenix_session_token,
            "paired_refresh_token": refresh_token,
        }
        self._refresh_tokens[refresh_token] = {
            "client_id": client_id,
            "scopes": scopes,
            "expires_at": refresh_expires,
            "resource": resource,
            "subject": subject,
            "phoenix_session_token": phoenix_session_token,
            "paired_access_token": access_token,
        }
        self._save_state_locked()
        return OAuthToken(
            access_token=access_token,
            token_type="bearer",
            expires_in=ACCESS_TOKEN_TTL_SECONDS,
            scope=" ".join(scopes),
            refresh_token=refresh_token,
        )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        with self._lock:
            self._purge_expired_locked()
            raw = self._auth_codes.pop(authorization_code.code, None)
            if not raw or raw.get("client_id") != client.client_id:
                raise TokenError(error="invalid_grant", error_description="授权码无效或已过期")
            phoenix_token = str(raw.get("phoenix_session_token") or "")
            if not phoenix_token:
                raise TokenError(error="invalid_grant", error_description="授权码缺少关联会话")
            return self._issue_token_pair_locked(
                client_id=str(client.client_id),
                scopes=list(raw.get("scopes") or [READ_SCOPE]),
                resource=str(raw.get("resource") or self.resource_server_url),
                subject=str(raw.get("subject") or ""),
                phoenix_session_token=phoenix_token,
            )

    async def load_refresh_token(self, client: OAuthClientInformationFull, refresh_token: str) -> Optional[RefreshToken]:
        with self._lock:
            self._purge_expired_locked()
            raw = self._refresh_tokens.get(refresh_token)
        if not raw or raw.get("client_id") != client.client_id:
            return None
        return RefreshToken(
            token=refresh_token,
            client_id=str(raw["client_id"]),
            scopes=list(raw.get("scopes") or [READ_SCOPE]),
            expires_at=int(raw["expires_at"]) if raw.get("expires_at") else None,
            resource=str(raw.get("resource") or self.resource_server_url),
            subject=str(raw.get("subject") or ""),
        )

    async def exchange_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: RefreshToken,
        scopes: List[str],
    ) -> OAuthToken:
        with self._lock:
            self._purge_expired_locked()
            raw = self._refresh_tokens.pop(refresh_token.token, None)
            if not raw or raw.get("client_id") != client.client_id:
                raise TokenError(error="invalid_grant", error_description="刷新令牌无效或已过期")
            paired_access = raw.get("paired_access_token")
            if isinstance(paired_access, str):
                self._access_tokens.pop(paired_access, None)
            phoenix_token = str(raw.get("phoenix_session_token") or "")
            if not phoenix_token:
                raise TokenError(error="invalid_grant", error_description="刷新令牌缺少关联会话")
            return self._issue_token_pair_locked(
                client_id=str(client.client_id),
                scopes=[READ_SCOPE],
                resource=str(raw.get("resource") or self.resource_server_url),
                subject=str(raw.get("subject") or ""),
                phoenix_session_token=phoenix_token,
            )

    async def load_access_token(self, token: str) -> Optional[AccessToken]:
        with self._lock:
            self._purge_expired_locked()
            raw = self._access_tokens.get(token)
        if not raw:
            return None
        return AccessToken(
            token=token,
            client_id=str(raw["client_id"]),
            scopes=list(raw.get("scopes") or [READ_SCOPE]),
            expires_at=int(raw["expires_at"]) if raw.get("expires_at") else None,
            resource=str(raw.get("resource") or self.resource_server_url),
            subject=str(raw.get("subject") or ""),
        )

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        with self._lock:
            if isinstance(token, AccessToken):
                removed = self._access_tokens.pop(token.token, None)
                if removed and removed.get("paired_refresh_token"):
                    self._refresh_tokens.pop(removed["paired_refresh_token"], None)
            elif isinstance(token, RefreshToken):
                removed = self._refresh_tokens.pop(token.token, None)
                if removed and removed.get("paired_access_token"):
                    self._access_tokens.pop(removed["paired_access_token"], None)
            self._save_state_locked()

    def get_phoenix_session_token(self, access_token: str) -> Optional[str]:
        with self._lock:
            raw = self._access_tokens.get(access_token)
            if not raw:
                return None
            value = raw.get("phoenix_session_token")
            return str(value) if value else None

    def _authenticate_phoenix_user(self, username: str, password: str) -> Tuple[Optional[str], Optional[str]]:
        """调用内网 Phoenix 登录与权限接口校验账号密码与日报项目权限。"""
        login_url = f"{self.api_base_url}/api/v1/auth/login"
        schema_url = f"{self.api_base_url}/api/v1/projects/{PROJECT_KEY}/data-reader/schema"

        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                login_resp = client.post(
                    login_url,
                    json={"username": username, "password": password, "remember_me": True},
                )
                if login_resp.status_code in (401, 403, 422):
                    return None, "用户名或密码不正确。"
                if login_resp.status_code >= 400:
                    return None, f"Phoenix 登录服务异常（HTTP {login_resp.status_code}）。"

                login_data = login_resp.json()
                session_token = str((login_data or {}).get("access_token") or "").strip()
                if not session_token:
                    return None, "Phoenix 登录未返回有效令牌。"

                perm_resp = client.get(
                    schema_url,
                    headers={"Authorization": f"Bearer {session_token}"},
                )
                if perm_resp.status_code == 403:
                    return None, f"该账号暂无 {PROJECT_KEY} 项目访问权限，请联系管理员开通。"
                if perm_resp.status_code >= 400:
                    return None, f"权限校验失败（HTTP {perm_resp.status_code}）。"
                return session_token, None
        except httpx.HTTPError as exc:
            return None, f"无法连接 Phoenix 后端认证服务：{exc}"

    async def handle_login_get(self, request: Request) -> Response:
        req_id = str(request.query_params.get("req") or "").strip()
        with self._lock:
            self._purge_expired_locked()
            pending = self._pending.get(req_id)
        if not pending:
            return HTMLResponse(
                _render_login_page(
                    request_id="",
                    csrf_token="",
                    client_name="",
                    error_message="授权请求已过期或无效。",
                    disabled=True,
                ),
                status_code=400,
            )
        return HTMLResponse(
            _render_login_page(
                request_id=req_id,
                csrf_token=str(pending["csrf_token"]),
                client_name=str(pending["client_name"]),
            )
        )

    async def handle_login_post(self, request: Request) -> Response:
        form = await request.form()
        req_id = str(form.get("req") or "").strip()
        csrf = str(form.get("csrf") or "").strip()
        username = str(form.get("username") or "").strip()
        password = str(form.get("password") or "")

        with self._lock:
            self._purge_expired_locked()
            pending = self._pending.get(req_id)
            if not pending or not secrets.compare_digest(str(pending["csrf_token"]), csrf):
                return HTMLResponse(
                    _render_login_page(
                        request_id="",
                        csrf_token="",
                        client_name="",
                        error_message="授权请求已过期或校验失败。",
                        disabled=True,
                    ),
                    status_code=400,
                )
            if not username or not password:
                return HTMLResponse(
                    _render_login_page(
                        request_id=req_id,
                        csrf_token=str(pending["csrf_token"]),
                        client_name=str(pending["client_name"]),
                        error_message="请输入完整的用户名和密码。",
                        username_value=username,
                    ),
                    status_code=400,
                )

        session_token, err = self._authenticate_phoenix_user(username, password)
        if err or not session_token:
            with self._lock:
                pending_now = self._pending.get(req_id)
                if pending_now:
                    pending_now["attempts"] = int(pending_now.get("attempts", 0)) + 1
                    remaining = MAX_LOGIN_ATTEMPTS - pending_now["attempts"]
                    if remaining <= 0:
                        self._pending.pop(req_id, None)
                        return HTMLResponse(
                            _render_login_page(
                                request_id="",
                                csrf_token="",
                                client_name=str(pending_now["client_name"]),
                                error_message="密码错误次数过多，本次授权已作废，请重新发起。",
                                disabled=True,
                            ),
                            status_code=403,
                        )
                    return HTMLResponse(
                        _render_login_page(
                            request_id=req_id,
                            csrf_token=str(pending_now["csrf_token"]),
                            client_name=str(pending_now["client_name"]),
                            error_message=f"{err}（还可重试 {remaining} 次）",
                            username_value=username,
                        ),
                        status_code=401,
                    )
            return HTMLResponse(
                _render_login_page(
                    request_id="",
                    csrf_token="",
                    client_name="",
                    error_message="授权请求已过期。",
                    disabled=True,
                ),
                status_code=400,
            )

        auth_code = secrets.token_urlsafe(32)
        with self._lock:
            pending_done = self._pending.pop(req_id, None)
            if not pending_done:
                return HTMLResponse(
                    _render_login_page(
                        request_id="",
                        csrf_token="",
                        client_name="",
                        error_message="授权请求已失效，请重新发起。",
                        disabled=True,
                    ),
                    status_code=400,
                )
            self._auth_codes[auth_code] = {
                "client_id": pending_done["client_id"],
                "redirect_uri": pending_done["redirect_uri"],
                "redirect_uri_provided_explicitly": pending_done["redirect_uri_provided_explicitly"],
                "code_challenge": pending_done["code_challenge"],
                "scopes": pending_done["scopes"],
                "resource": pending_done["resource"],
                "subject": username,
                "phoenix_session_token": session_token,
                "expires_at": time.time() + AUTH_CODE_TTL_SECONDS,
            }

        redirect_url = construct_redirect_uri(
            str(pending_done["redirect_uri"]),
            code=auth_code,
            state=pending_done.get("state"),
        )
        return RedirectResponse(url=redirect_url, status_code=302)
