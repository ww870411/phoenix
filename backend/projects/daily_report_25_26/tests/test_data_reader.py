# -*- coding: utf-8 -*-
"""日报数据只读读取接口（data-reader）单元测试。"""

from __future__ import annotations

import json
from datetime import date
from types import SimpleNamespace
from typing import Any, Dict

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from backend.projects.daily_report_25_26.api import data_reader


def _build_test_app() -> FastAPI:
    app = FastAPI()
    app.include_router(data_reader.public_router, prefix="/api/v1/projects/daily_report_25_26")
    return app


def _sample_schema() -> Dict[str, Any]:
    return {
        "ok": True,
        "config_path": "projects/daily_report_25_26/config/数据结构_数据分析表.json",
        "unit_dict": {
            "Group": "集团全口径",
            "BeiHai": "北海热电厂",
            "XiangHai": "香海热电厂",
        },
        "unit_options": [
            {"value": "Group", "label": "集团全口径"},
            {"value": "BeiHai", "label": "北海热电厂"},
            {"value": "XiangHai", "label": "香海热电厂"},
        ],
        "display_unit_keys": ["Group", "BeiHai", "XiangHai"],
        "display_unit_options": [
            {"value": "Group", "label": "集团全口径"},
            {"value": "BeiHai", "label": "北海热电厂"},
            {"value": "XiangHai", "label": "香海热电厂"},
        ],
        "metric_groups": [
            {
                "key": "primary",
                "label": "主要指标",
                "options": [
                    {"value": "amount_heat_supply", "label": "供热量"},
                    {"value": "consumption_std_coal", "label": "标煤耗量"},
                ],
            }
        ],
        "metric_decimals": {"amount_heat_supply": 2, "consumption_std_coal": 2},
        "analysis_modes": [
            {"value": "daily", "label": "单日数据"},
            {"value": "range", "label": "累计数据"},
        ],
    }


def _mock_policy() -> SimpleNamespace:
    return SimpleNamespace(mode="comparable", cutoff_date=date(2026, 12, 1))


def test_data_reader_auth_modes(monkeypatch):
    monkeypatch.setenv(data_reader.API_KEY_ENV_VAR, "secret-readonly-key")
    monkeypatch.setattr(data_reader, "_load_schema_or_raise", lambda _cfg: _sample_schema())
    monkeypatch.setattr(
        data_reader,
        "get_unit_scope_config",
        lambda _pk: {"mode": "comparable", "cutoff_date": "2026-12-01"},
    )
    monkeypatch.setattr(
        data_reader,
        "_query_available_date_bounds",
        lambda: {"min_date": "2025-11-01", "max_date": "2026-12-23", "latest_published_date": "2026-12-22"},
    )
    monkeypatch.setattr(data_reader, "resolve_scope_policy", lambda *_args, **_kwargs: _mock_policy())

    client = TestClient(_build_test_app())
    url = "/api/v1/projects/daily_report_25_26/data-reader/schema"

    # 未提供凭证 -> 401
    assert client.get(url).status_code == 401

    # 错误 API Key -> 401
    def _deny_header(_auth):
        raise HTTPException(status_code=401, detail="无效令牌")

    monkeypatch.setattr(data_reader.auth_manager, "require_session_from_header", _deny_header)
    assert client.get(url, headers={"X-API-Key": "wrong-key"}).status_code == 401
    assert client.get(url, headers={"Authorization": "Bearer wrong-key"}).status_code == 401

    # 正确 X-API-Key -> 200
    resp = client.get(url, headers={"X-API-Key": "secret-readonly-key"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["display_unit_keys"] == ["Group", "BeiHai", "XiangHai"]
    assert data["available_dates"]["max_date"] == "2026-12-23"
    assert data["reader_meta"]["auth_type"] == "api_key"
    assert data["reader_meta"]["read_only"] is True

    # 正确 Bearer API Key -> 200
    resp_bearer = client.get(url, headers={"Authorization": "Bearer secret-readonly-key"})
    assert resp_bearer.status_code == 200
    assert resp_bearer.json()["reader_meta"]["auth_type"] == "api_key"

    # 有效登录会话但无项目权限 -> 403
    monkeypatch.setattr(
        data_reader.auth_manager,
        "require_session_from_header",
        lambda _auth: SimpleNamespace(username="guest", has_project_access=lambda _pk: False),
    )
    assert client.get(url, headers={"Authorization": "Bearer valid-session-no-perm"}).status_code == 403

    # 有效登录会话且有项目权限 -> 200
    monkeypatch.setattr(
        data_reader.auth_manager,
        "require_session_from_header",
        lambda _auth: SimpleNamespace(username="analyst", has_project_access=lambda _pk: True),
    )
    resp_session = client.get(url, headers={"Authorization": "Bearer valid-session-ok"})
    assert resp_session.status_code == 200
    assert resp_session.json()["reader_meta"]["auth_type"] == "session"


def test_data_reader_query_guardrails_and_timeline_strip(monkeypatch):
    monkeypatch.setenv(data_reader.API_KEY_ENV_VAR, "secret-readonly-key")
    monkeypatch.setattr(data_reader, "_load_schema_or_raise", lambda _cfg: _sample_schema())
    monkeypatch.setattr(data_reader, "resolve_scope_policy", lambda *_args, **_kwargs: _mock_policy())

    captured: Dict[str, Any] = {}

    def _fake_legacy_query(payload, _schema, session):
        captured["request_ai_report"] = payload.request_ai_report
        captured["north_three_scope"] = payload.north_three_scope
        captured["session"] = session
        return JSONResponse(
            status_code=200,
            content={
                "ok": True,
                "unit_key": payload.unit_key,
                "rows": [
                    {
                        "key": "amount_heat_supply",
                        "label": "供热量",
                        "current": 123.4,
                        "timeline": [{"date": "2026-12-20", "current": 123.4}],
                    }
                ],
            },
        )

    monkeypatch.setattr(data_reader.legacy_full, "_execute_data_analysis_query_legacy", _fake_legacy_query)

    client = TestClient(_build_test_app())
    headers = {"X-API-Key": "secret-readonly-key"}
    url = "/api/v1/projects/daily_report_25_26/data-reader/query"

    # 日期倒挂 -> 422
    assert (
        client.post(
            url,
            headers=headers,
            json={
                "unit_key": "BeiHai",
                "metrics": ["amount_heat_supply"],
                "start_date": "2026-12-20",
                "end_date": "2026-12-10",
            },
        ).status_code
        == 422
    )

    # 超出 180 天跨度 -> 422
    assert (
        client.post(
            url,
            headers=headers,
            json={
                "unit_key": "BeiHai",
                "metrics": ["amount_heat_supply"],
                "start_date": "2026-01-01",
                "end_date": "2026-08-01",
            },
        ).status_code
        == 422
    )

    # 未知单位 -> 400
    assert (
        client.post(
            url,
            headers=headers,
            json={
                "unit_key": "UnknownPlant",
                "metrics": ["amount_heat_supply"],
                "start_date": "2026-12-20",
            },
        ).status_code
        == 400
    )

    # 正常查询且关闭 timeline -> 移除逐日明细并强制只读
    resp = client.post(
        url,
        headers=headers,
        json={
            "unit_key": "BeiHai",
            "metrics": ["amount_heat_supply", "amount_heat_supply"],
            "analysis_mode": "daily",
            "start_date": "2026-12-18",
            "end_date": "2026-12-20",
            "north_three_scope": "exclude",
            "include_timeline": False,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert captured["request_ai_report"] is False
    assert captured["north_three_scope"] == "exclude"
    assert captured["session"] is None
    assert "timeline" not in body["rows"][0]
    assert body["reader_meta"]["include_timeline"] is False


def test_data_reader_batch_query(monkeypatch):
    monkeypatch.setenv(data_reader.API_KEY_ENV_VAR, "secret-readonly-key")
    monkeypatch.setattr(data_reader, "_load_schema_or_raise", lambda _cfg: _sample_schema())
    monkeypatch.setattr(data_reader, "resolve_scope_policy", lambda *_args, **_kwargs: _mock_policy())

    def _fake_batch_query(payload, _schema):
        results = {
            unit: {
                "ok": True,
                "unit_key": unit,
                "rows": [
                    {
                        "key": "amount_heat_supply",
                        "current": 100.0,
                        "timeline": [{"date": "2026-12-20", "current": 100.0}],
                    }
                ],
            }
            for unit in payload.unit_keys
        }
        return JSONResponse(status_code=200, content={"ok": True, "results": results, "errors": []})

    monkeypatch.setattr(data_reader.legacy_full, "_execute_data_analysis_batch_query", _fake_batch_query)

    client = TestClient(_build_test_app())
    headers = {"X-API-Key": "secret-readonly-key"}
    url = "/api/v1/projects/daily_report_25_26/data-reader/query-batch"

    # 未知单位 -> 400
    assert (
        client.post(
            url,
            headers=headers,
            json={
                "unit_keys": ["BeiHai", "NoSuchUnit"],
                "metrics": ["amount_heat_supply"],
                "start_date": "2026-12-20",
            },
        ).status_code
        == 400
    )

    # 批量默认 include_timeline=False
    resp = client.post(
        url,
        headers=headers,
        json={
            "unit_keys": ["BeiHai", "XiangHai", "BeiHai"],
            "metrics": ["amount_heat_supply"],
            "start_date": "2026-12-19",
            "end_date": "2026-12-20",
        },
    )
    assert resp.status_code == 200
    body = json.loads(resp.text)
    assert list(body["results"].keys()) == ["BeiHai", "XiangHai"]
    assert "timeline" not in body["results"]["BeiHai"]["rows"][0]
    assert body["reader_meta"]["include_timeline"] is False
