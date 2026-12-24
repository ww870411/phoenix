# -*- coding: utf-8 -*-
"""
Phoenix 日报数据只读 MCP Server（基于官方 FastMCP）。

职责：
- 作为极薄的协议适配层，将 Phoenix 后端 `/api/v1/projects/daily_report_25_26/data-reader/*`
  三个只读 HTTP 接口翻译为标准 MCP Tools；
- 不包含任何数据库直连或写操作，严格遵循后端已封装的业务口径与护栏；
- 支持两种运行方式：
  1. 本地 stdio（默认）：配合 PHOENIX_DATA_READER_API_KEY 或 PHOENIX_AUTH_TOKEN，
     适合 Codex CLI / 桌面端本地直连；
  2. 生产 streamable-http（开启 PHOENIX_MCP_OAUTH_ENABLED=true）：
     启用内置 OAuth 2.1 授权（对接 Phoenix 账号密码登录），挂在公网 HTTPS 下供 ChatGPT 直接连接。

环境变量：
- PHOENIX_API_BASE_URL          后端服务地址，默认 http://localhost:8001
- PHOENIX_DATA_READER_API_KEY   只读 API Key（stdio 模式推荐）
- PHOENIX_AUTH_TOKEN            可选，平台登录态 Bearer Token
- PHOENIX_MCP_TIMEOUT_SECONDS   HTTP 请求超时秒数，默认 60
- PHOENIX_MCP_HOST              streamable-http 监听地址，默认 127.0.0.1（容器内请设为 0.0.0.0）
- PHOENIX_MCP_PORT              streamable-http 监听端口，默认 8765
- PHOENIX_MCP_OAUTH_ENABLED     是否启用 OAuth 2.1（true/1 开启）
- PHOENIX_MCP_PUBLIC_URL        对外公网基础地址，如 https://platform.smartview.top
- PHOENIX_MCP_ALLOWED_HOSTS     逗号分隔允许的 Host 列表（防 DNS Rebinding）
- PHOENIX_MCP_STATE_FILE        OAuth 状态持久化路径，如 /app/mcp_data/oauth_state.json
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Dict, List, Literal, Optional
from urllib.parse import urlparse

import httpx
from pydantic import AnyHttpUrl
from starlette.requests import Request
from starlette.responses import JSONResponse

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

# 兼容直接脚本运行（python mcp_server/phoenix_daily_report_mcp.py）与包导入
if __package__ in (None, ""):
    from oauth_provider import LOGIN_PAGE_PATH, READ_SCOPE, PhoenixOAuthProvider
else:
    from .oauth_provider import LOGIN_PAGE_PATH, READ_SCOPE, PhoenixOAuthProvider

DATA_READER_PREFIX = "/api/v1/projects/daily_report_25_26/data-reader"
DEFAULT_API_BASE_URL = "http://localhost:8001"
DEFAULT_TIMEOUT_SECONDS = 60.0
DEFAULT_PUBLIC_URL = "https://platform.smartview.top"


def _is_truthy(raw: Optional[str]) -> bool:
    return str(raw or "").strip().lower() in ("1", "true", "yes", "on")


def _get_api_base_url() -> str:
    return os.getenv("PHOENIX_API_BASE_URL", DEFAULT_API_BASE_URL).strip().rstrip("/")


def _get_timeout_seconds() -> float:
    raw = os.getenv("PHOENIX_MCP_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return DEFAULT_TIMEOUT_SECONDS
    try:
        value = float(raw)
        return value if value > 0 else DEFAULT_TIMEOUT_SECONDS
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS


def _get_allowed_hosts(public_url: str, port: int) -> List[str]:
    configured = os.getenv("PHOENIX_MCP_ALLOWED_HOSTS", "").strip()
    if configured:
        return [item.strip() for item in configured.split(",") if item.strip()]
    hosts = [f"127.0.0.1:{port}", f"localhost:{port}", f"mcp:{port}", "127.0.0.1", "localhost", "mcp"]
    parsed = urlparse(public_url)
    if parsed.hostname:
        hosts.append(parsed.hostname)
        if parsed.port:
            hosts.append(f"{parsed.hostname}:{parsed.port}")
        elif parsed.scheme == "https":
            hosts.append(f"{parsed.hostname}:443")
    # 保序去重
    return list(dict.fromkeys(hosts))


def _build_auth_headers() -> Dict[str, str]:
    headers: Dict[str, str] = {"Accept": "application/json"}

    # 1. 若处于 OAuth 授权上下文，优先使用该用户绑定的 Phoenix session_token
    if oauth_provider is not None:
        access_info = get_access_token()
        if access_info is not None:
            session_token = oauth_provider.get_phoenix_session_token(access_info.token)
            if session_token:
                headers["Authorization"] = f"Bearer {session_token}"
                return headers

    # 2. 本地 stdio / 非 OAuth 模式：回退只读 API Key 或登录态 Token
    api_key = os.getenv("PHOENIX_DATA_READER_API_KEY", "").strip()
    if api_key:
        headers["X-API-Key"] = api_key
        return headers
    auth_token = os.getenv("PHOENIX_AUTH_TOKEN", "").strip()
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"
    return headers


def _extract_error_message(response: httpx.Response) -> str:
    try:
        data = response.json()
        if isinstance(data, dict):
            return str(data.get("detail") or data.get("message") or data)
    except Exception:
        pass
    text = (response.text or "").strip()
    return text[:500] if text else f"HTTP {response.status_code}"


def _call_data_reader(
    method: str,
    path: str,
    *,
    params: Optional[Dict[str, Any]] = None,
    json_body: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """统一转发请求至 Phoenix 日报只读接口并返回 JSON 字典。"""
    url = f"{_get_api_base_url()}{DATA_READER_PREFIX}{path}"
    headers = _build_auth_headers()
    timeout = _get_timeout_seconds()

    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.request(
                method=method.upper(),
                url=url,
                params=params,
                json=json_body,
                headers=headers,
            )
    except httpx.ConnectError as exc:
        return {
            "ok": False,
            "error": f"无法连接到 Phoenix 后端 ({url})，请确认后端服务已启动且 PHOENIX_API_BASE_URL 配置正确。",
            "detail": str(exc),
        }
    except httpx.TimeoutException as exc:
        return {
            "ok": False,
            "error": f"请求 Phoenix 后端超时（{timeout}s）：{url}，可缩小日期范围或关闭 include_timeline 后重试。",
            "detail": str(exc),
        }
    except httpx.HTTPError as exc:
        return {
            "ok": False,
            "error": f"请求 Phoenix 后端异常：{exc}",
        }

    if response.status_code >= 400:
        return {
            "ok": False,
            "status_code": response.status_code,
            "error": _extract_error_message(response),
            "url": url,
        }

    try:
        payload = response.json()
    except ValueError:
        return {
            "ok": False,
            "status_code": response.status_code,
            "error": "Phoenix 后端返回了非 JSON 响应",
        }

    return payload if isinstance(payload, dict) else {"ok": True, "data": payload}


def _create_mcp_server(
    *,
    host: str,
    port: int,
    oauth_enabled: bool,
    public_url: str,
    state_file: Optional[str],
) -> tuple[FastMCP, Optional[PhoenixOAuthProvider]]:
    provider: Optional[PhoenixOAuthProvider] = None
    auth_settings: Optional[AuthSettings] = None
    transport_security: Optional[TransportSecuritySettings] = None

    if oauth_enabled:
        clean_public = public_url.strip().rstrip("/")
        resource_url = f"{clean_public}/mcp"
        provider = PhoenixOAuthProvider(
            api_base_url=_get_api_base_url(),
            resource_server_url=resource_url,
            state_file=state_file,
            timeout_seconds=_get_timeout_seconds(),
        )
        auth_settings = AuthSettings(
            issuer_url=AnyHttpUrl(clean_public),
            resource_server_url=AnyHttpUrl(resource_url),
            validate_token_resource=True,
            required_scopes=[READ_SCOPE],
            client_registration_options=ClientRegistrationOptions(
                enabled=True,
                valid_scopes=[READ_SCOPE],
                default_scopes=[READ_SCOPE],
            ),
            revocation_options=RevocationOptions(enabled=True),
        )
        transport_security = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=_get_allowed_hosts(clean_public, port),
        )

    server = FastMCP(
        name="phoenix-daily-report",
        instructions=(
            "凤凰计划（Phoenix）供热集团生产日报只读分析工具集。"
            "在查询具体指标前，若不确定单位键名、指标键名、最新业务日期或北部三家口径状态，"
            "请先调用 get_daily_report_schema。"
            "回答分析结论时请务必标明：业务日期范围、计量单位以及生效的北部三家口径。"
        ),
        host=host,
        port=port,
        stateless_http=oauth_enabled,
        auth_server_provider=provider,
        auth=auth_settings,
        transport_security=transport_security,
    )

    @server.custom_route("/healthz", methods=["GET"])
    async def healthz(_request: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "oauth_enabled": oauth_enabled})

    if provider is not None:
        @server.custom_route(LOGIN_PAGE_PATH, methods=["GET"])
        async def oauth_login_get(request: Request):
            return await provider.handle_login_get(request)

        @server.custom_route(LOGIN_PAGE_PATH, methods=["POST"])
        async def oauth_login_post(request: Request):
            return await provider.handle_login_post(request)

    return server, provider


_HOST = os.getenv("PHOENIX_MCP_HOST", "127.0.0.1").strip() or "127.0.0.1"
_PORT = int(os.getenv("PHOENIX_MCP_PORT", "8765") or "8765")
_OAUTH_ENABLED = _is_truthy(os.getenv("PHOENIX_MCP_OAUTH_ENABLED"))
_PUBLIC_URL = os.getenv("PHOENIX_MCP_PUBLIC_URL", DEFAULT_PUBLIC_URL).strip() or DEFAULT_PUBLIC_URL
_STATE_FILE = os.getenv("PHOENIX_MCP_STATE_FILE", "").strip() or None

mcp, oauth_provider = _create_mcp_server(
    host=_HOST,
    port=_PORT,
    oauth_enabled=_OAUTH_ENABLED,
    public_url=_PUBLIC_URL,
    state_file=_STATE_FILE,
)


@mcp.tool()
def get_daily_report_schema() -> Dict[str, Any]:
    """获取 Phoenix 生产日报数据分析目录（只读）。

    返回内容包括：
    - unit_options / display_unit_keys：全部可用单位键名及中文名称（如 Group、ZhuChengQu、BeiHai 等）；
    - metric_groups：主要指标、调整指标、常量指标、气温指标的键名与中文标签；
    - metric_decimals：指标展示小数位；
    - analysis_modes：daily（单日逐日趋势）与 range（区间累计）；
    - unit_scope：北部三家单位口径三态运行模式配置（normal / stop_report / comparable）；
    - available_dates：库内可用业务日期范围（min_date、max_date、latest_published_date）。
    """
    return _call_data_reader("GET", "/schema")


@mcp.tool()
def query_daily_report_metrics(
    unit_key: str,
    metrics: List[str],
    start_date: str,
    end_date: Optional[str] = None,
    analysis_mode: Literal["daily", "range"] = "daily",
    north_three_scope: Optional[Literal["include", "exclude"]] = None,
    include_timeline: bool = True,
    scope_key: Optional[str] = None,
) -> Dict[str, Any]:
    """查询单个单位的生产日报数据分析指标（严格只读，含同期对比与同自然月计划对比）。

    参数说明：
    - unit_key：单位键名（来自 get_daily_report_schema，如 "Group"、"ZhuChengQu"、"BeiHai"、"XiangHai"、"GongRe"）；
    - metrics：指标键名列表（最多 50 个，如 ["amount_heat_supply", "consumption_std_coal", "aver_temp"]）；
    - start_date：起始业务日期，格式 YYYY-MM-DD；
    - end_date：结束业务日期，格式 YYYY-MM-DD，留空则等于 start_date（单次跨度不超过 180 天）；
    - analysis_mode："daily"（单日趋势及累计）或 "range"（区间累计）；
    - north_three_scope：可选局部覆盖北部三家单位口径（"include" 含 / "exclude" 不含 / 留空沿用全局）；
    - include_timeline：是否返回逐日明细 timeline 数组，仅看汇总时设为 False 可显著节省上下文；
    - scope_key：可选子口径键名（如北海热电联产或水炉细分表）。
    """
    body: Dict[str, Any] = {
        "unit_key": unit_key,
        "metrics": metrics,
        "start_date": start_date,
        "analysis_mode": analysis_mode,
        "include_timeline": include_timeline,
    }
    if end_date:
        body["end_date"] = end_date
    if north_three_scope:
        body["north_three_scope"] = north_three_scope
    if scope_key:
        body["scope_key"] = scope_key
    return _call_data_reader("POST", "/query", json_body=body)


@mcp.tool()
def query_daily_report_batch(
    unit_keys: List[str],
    metrics: List[str],
    start_date: str,
    end_date: Optional[str] = None,
    analysis_mode: Literal["daily", "range"] = "daily",
    north_three_scope: Optional[Literal["include", "exclude"]] = None,
    include_timeline: bool = False,
    scope_key: Optional[str] = None,
) -> Dict[str, Any]:
    """批量查询多个单位的生产日报数据分析指标（严格只读，适合横向对比）。

    参数说明：
    - unit_keys：单位键名列表（最多 20 个，如 ["BeiHai", "XiangHai", "GongRe"]）；
    - metrics：指标键名列表（最多 50 个）；
    - start_date / end_date：业务日期范围 YYYY-MM-DD（跨度不超过 180 天）；
    - analysis_mode："daily" 或 "range"；
    - north_three_scope：可选 "include" | "exclude"；
    - include_timeline：批量查询默认 False 以控制返回体积，需要逐日曲线时再传 True；
    - scope_key：可选子口径键名。
    """
    body: Dict[str, Any] = {
        "unit_keys": unit_keys,
        "metrics": metrics,
        "start_date": start_date,
        "analysis_mode": analysis_mode,
        "include_timeline": include_timeline,
    }
    if end_date:
        body["end_date"] = end_date
    if north_three_scope:
        body["north_three_scope"] = north_three_scope
    if scope_key:
        body["scope_key"] = scope_key
    return _call_data_reader("POST", "/query-batch", json_body=body)


def main() -> None:
    parser = argparse.ArgumentParser(description="Phoenix 日报数据只读 MCP Server")
    parser.add_argument(
        "--transport",
        choices=("stdio", "streamable-http"),
        default=os.getenv("PHOENIX_MCP_TRANSPORT", "stdio"),
        help="MCP 传输协议（默认 stdio，生产容器设为 streamable-http）",
    )
    args = parser.parse_args()

    # stdio 模式下严禁向 stdout 打印日志，避免破坏 JSON-RPC 通信
    print(
        f"[phoenix-daily-report-mcp] transport={args.transport} oauth={_OAUTH_ENABLED} "
        f"api_base={_get_api_base_url()} public_url={_PUBLIC_URL}",
        file=sys.stderr,
    )
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
