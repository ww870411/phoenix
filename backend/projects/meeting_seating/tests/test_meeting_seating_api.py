# -*- coding: utf-8 -*-
"""会议排座助手数据库存储（含 saved_by 账号记录）与权限单测。"""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, Dict, List

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from backend.projects.meeting_seating.api.router import router as meeting_seating_router
from backend.projects.meeting_seating.services import profile_store
from backend.services.auth_manager import get_current_session


def _make_session(group: str, groups=None, username: str = "tester"):
    return SimpleNamespace(
        username=username,
        group=group,
        groups=groups if groups is not None else [group],
    )


class _FakeCursor:
    """仅服务于单测的轻量内存 psycopg2 游标，模拟 meeting.seating_profiles 常用 SQL。"""

    def __init__(self, rows: Dict[str, Dict[str, Any]], dict_mode: bool = False):
        self._rows = rows
        self._dict_mode = dict_mode
        self._result: List[Any] = []
        self._one: Any = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def _wrap(self, row: Dict[str, Any]):
        if self._dict_mode:
            return copy.deepcopy(row)
        return (row["id"], row["is_active"])

    def execute(self, sql: str, params=None):
        s = " ".join(sql.split())
        params = list(params or [])
        self._result = []
        self._one = None

        if "to_regclass('meeting.seating_profiles')" in s:
            self._one = ("meeting.seating_profiles",)
            return
        if s.startswith("SELECT COUNT(*) FROM meeting.seating_profiles"):
            self._one = (len(self._rows),)
            return
        if s.startswith("SELECT id, name, layout, is_active, saved_by, created_at, updated_at FROM meeting.seating_profiles WHERE id = %s"):
            row = self._rows.get(params[0])
            self._one = self._wrap(row) if row else None
            return
        if s.startswith("SELECT id, name, is_active, saved_by, created_at, updated_at FROM meeting.seating_profiles ORDER BY"):
            ordered = sorted(self._rows.values(), key=lambda r: (r["created_at"], r["id"]))
            self._result = [self._wrap(r) for r in ordered]
            return
        if s.startswith("SELECT id, name, layout, is_active, saved_by, created_at, updated_at FROM meeting.seating_profiles ORDER BY"):
            ordered = sorted(self._rows.values(), key=lambda r: (r["created_at"], r["id"]))
            self._result = [self._wrap(r) for r in ordered]
            return
        if s.startswith("SELECT id, is_active FROM meeting.seating_profiles ORDER BY"):
            ordered = sorted(self._rows.values(), key=lambda r: (r["created_at"], r["id"]))
            self._result = [self._wrap(r) for r in ordered]
            return
        if s.startswith("SELECT id FROM meeting.seating_profiles WHERE id = %s"):
            row = self._rows.get(params[0])
            self._one = ({"id": row["id"]} if self._dict_mode else (row["id"],)) if row else None
            return
        if s.startswith("SELECT layout FROM meeting.seating_profiles WHERE id = %s"):
            row = self._rows.get(params[0])
            self._one = {"layout": copy.deepcopy(row["layout"])} if row else None
            return
        if s.startswith("UPDATE meeting.seating_profiles SET is_active = FALSE"):
            for r in self._rows.values():
                r["is_active"] = False
            return
        if s.startswith("UPDATE meeting.seating_profiles SET is_active = TRUE"):
            pid = params[0]
            if pid in self._rows:
                self._rows[pid]["is_active"] = True
                self._one = self._wrap(self._rows[pid])
            return
        if s.startswith("INSERT INTO meeting.seating_profiles"):
            now = datetime.now(timezone.utc)
            if "ON CONFLICT" in s:
                pid, name, layout, is_active, saved_by, created_at, updated_at = params
                if pid not in self._rows:
                    self._rows[pid] = {
                        "id": pid,
                        "name": name,
                        "layout": copy.deepcopy(layout.adapted),
                        "is_active": bool(is_active),
                        "saved_by": saved_by,
                        "created_at": now,
                        "updated_at": now,
                    }
            else:
                pid, name, layout, is_active, saved_by = params
                row = {
                    "id": pid,
                    "name": name,
                    "layout": copy.deepcopy(layout.adapted),
                    "is_active": bool(is_active),
                    "saved_by": saved_by,
                    "created_at": now,
                    "updated_at": now,
                }
                self._rows[pid] = row
                self._one = self._wrap(row)
            return
        if s.startswith("UPDATE meeting.seating_profiles SET") and "WHERE id = %s" in s:
            pid = params[-1]
            row = self._rows.get(pid)
            if row is None:
                self._one = None
                return
            set_clause = s.split("SET ", 1)[1].split(" WHERE id = %s", 1)[0]
            idx = 0
            for part in [p.strip() for p in set_clause.split(",")]:
                if part.startswith("updated_at"):
                    row["updated_at"] = datetime.now(timezone.utc)
                elif part.startswith("name = %s"):
                    row["name"] = params[idx]
                    idx += 1
                elif part.startswith("layout = %s"):
                    row["layout"] = copy.deepcopy(params[idx].adapted)
                    idx += 1
                elif part.startswith("saved_by = %s"):
                    row["saved_by"] = params[idx]
                    idx += 1
            self._one = self._wrap(row)
            return
        if s.startswith("DELETE FROM meeting.seating_profiles WHERE id = %s"):
            self._rows.pop(params[0], None)
            return
        raise AssertionError(f"Unexpected SQL in test fake: {s}")

    def fetchone(self):
        return self._one

    def fetchall(self):
        return list(self._result)


class _FakeConn:
    def __init__(self, rows: Dict[str, Dict[str, Any]]):
        self._rows = rows

    def cursor(self, cursor_factory=None):
        return _FakeCursor(self._rows, dict_mode=cursor_factory is not None)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def _install_fake_db(monkeypatch: pytest.MonkeyPatch):
    rows: Dict[str, Dict[str, Any]] = {}
    monkeypatch.setattr(profile_store, "_SCHEMA_READY", False)
    monkeypatch.setattr(profile_store, "_load_legacy_json_seed", lambda: None)
    monkeypatch.setattr(profile_store, "_get_db_connection", lambda: _FakeConn(rows))
    return rows


def test_profile_store_crud_and_saved_by(monkeypatch: pytest.MonkeyPatch):
    _install_fake_db(monkeypatch)

    initial = profile_store.list_profiles()
    assert initial["config_path"] == "meeting.seating_profiles"
    assert initial["profiles"]
    active = initial["active_profile"]
    layout = active["layout"]

    # 默认按边/排管理：共8排，屏幕席6席、主席席7席、其余6排各8席（共61席）
    assert len(layout["rows"]) == 8
    expected_counts = {"A": 6, "B": 7, "C": 8, "D": 8, "E": 8, "F": 8, "G": 8, "H": 8}
    for r in layout["rows"]:
        assert len(r["seats"]) == expected_counts[r["id"]]
        assert r["tableCount"] == (4 if r["zone"] == "rear" else 3)
    assert len(layout["plants"]) == 4
    assert layout["paper"] == "portrait"

    # 新建存档记录 saved_by
    created = profile_store.create_profile("班子会方案", source_profile_id=active["id"], saved_by="ww870411")
    new_id = created["profile"]["id"]
    assert created["active_id"] == new_id
    assert created["profile"]["saved_by"] == "ww870411"
    assert len(created["profiles"]) == 2

    # 修改并保存（仅原保存账号允许修改，其他账号抛出 PermissionError）
    edited_layout = created["profile"]["layout"]
    edited_layout["rows"][0]["seats"][0]["name"] = "张主任"
    edited_layout["rows"][0]["seats"][1]["hidden"] = True
    edited_layout["rows"][-1]["hidden"] = True
    edited_layout["plants"][0]["x"] = 410
    edited_layout["plants"][0]["y"] = 360
    edited_layout["emptySeatDisplay"] = "dash"
    with pytest.raises(PermissionError, match="无权修改"):
        profile_store.update_profile(new_id, layout=edited_layout, saved_by="admin_b")
    updated = profile_store.update_profile(new_id, layout=edited_layout, saved_by="ww870411")
    assert updated["profile"]["saved_by"] == "ww870411"
    saved_layout = updated["profile"]["layout"]
    assert saved_layout["rows"][0]["seats"][0]["name"] == "张主任"
    assert saved_layout["rows"][0]["seats"][1]["hidden"] is True
    assert saved_layout["rows"][-1]["hidden"] is True
    assert saved_layout["plants"][0]["x"] == 410
    assert saved_layout["emptySeatDisplay"] == "dash"

    # 仅切换激活不覆盖原 saved_by
    profile_store.activate_profile(active["id"], viewer_username="ww870411")
    reactivated = profile_store.activate_profile(new_id, viewer_username="ww870411")
    assert reactivated["profile"]["saved_by"] == "ww870411"

    # 重命名存档更新 saved_by
    renamed = profile_store.rename_profile(new_id, "年度扩大会议方案", saved_by="ww870411")
    assert renamed["profile"]["name"] == "年度扩大会议方案"
    assert renamed["profile"]["saved_by"] == "ww870411"

    # 删除存档（公共模板不可删除，至少保留 1 个）
    deleted = profile_store.delete_profile(new_id, viewer_username="ww870411")
    assert len(deleted["profiles"]) == 1
    with pytest.raises(ValueError, match="至少保留一个布局存档"):
        profile_store.delete_profile(deleted["active_id"], viewer_username="ww870411")


def test_global_admin_only_guard_and_api_records_username(monkeypatch: pytest.MonkeyPatch):
    from backend.projects.meeting_seating.api.router import _require_global_admin

    _require_global_admin(_make_session("Global_admin"))
    _require_global_admin(_make_session("Group_admin", groups=["Group_admin", "Global_admin"]))

    for role in ("Group_admin", "ZhuChengQu_admin", "Unit_admin", "unit_filler", "Group_viewer"):
        with pytest.raises(HTTPException) as exc_info:
            _require_global_admin(_make_session(role))
        assert exc_info.value.status_code == 403

    _install_fake_db(monkeypatch)

    app = FastAPI()
    app.include_router(meeting_seating_router, prefix="/api/v1/projects/meeting_seating")

    current_user = {"session": _make_session("Unit_admin", username="normal_user")}
    app.dependency_overrides[get_current_session] = lambda: current_user["session"]
    client = TestClient(app)

    assert client.get("/api/v1/projects/meeting_seating/profiles").status_code == 403

    current_user["session"] = _make_session("Global_admin", username="ww870411")
    resp_ok = client.get("/api/v1/projects/meeting_seating/profiles")
    assert resp_ok.status_code == 200
    assert resp_ok.json()["ok"] is True

    resp_create = client.post(
        "/api/v1/projects/meeting_seating/profiles",
        json={"name": "测试方案A"},
    )
    assert resp_create.status_code == 200
    pid = resp_create.json()["profile"]["id"]
    assert resp_create.json()["profile"]["saved_by"] == "ww870411"

    resp_rename = client.patch(
        f"/api/v1/projects/meeting_seating/profiles/{pid}/rename",
        json={"name": "测试方案B"},
    )
    assert resp_rename.status_code == 200
    assert resp_rename.json()["profile"]["name"] == "测试方案B"
    assert resp_rename.json()["profile"]["saved_by"] == "ww870411"

    resp_del = client.delete(f"/api/v1/projects/meeting_seating/profiles/{pid}")
    assert resp_del.status_code == 200


def test_public_template_and_per_user_isolation(monkeypatch: pytest.MonkeyPatch):
    _install_fake_db(monkeypatch)
    # 模拟真实场景：先用 ww870411 初始化默认公共模板名称
    initial = profile_store.list_profiles()
    pub_id = initial["active_id"]
    profile_store._get_db_connection().cursor(cursor_factory=object)
    # 直接在假库里把默认记录设为线上真实的公共名称和 saved_by=ww870411
    with profile_store._get_db_connection().cursor(cursor_factory=object) as cur:
        cur._rows[pub_id]["name"] = "默认实景回字布局"
        cur._rows[pub_id]["saved_by"] = "ww870411"

    # ww870411 创建私有布局
    created = profile_store.create_profile("第七次周生产调度会", source_profile_id=pub_id, saved_by="ww870411")
    priv_id = created["profile"]["id"]

    # 另一个 Global_admin 账号只能看到公共模板，且可直接修改保存公共模板，但看不到 ww870411 的私有布局
    other_list = profile_store.list_profiles(viewer_username="other_admin", viewer_is_global_admin=True)
    assert [p["id"] for p in other_list["profiles"]] == [pub_id]
    assert other_list["active_id"] == pub_id
    assert other_list["profiles"][0]["is_public"] is True
    assert other_list["profiles"][0]["can_edit"] is True

    # 其他账号不可读取、修改、重命名、激活或删除别人的私有布局
    with pytest.raises(PermissionError):
        profile_store.get_profile(priv_id, viewer_username="other_admin")
    with pytest.raises(PermissionError):
        profile_store.update_profile(priv_id, name="篡改", saved_by="other_admin")
    with pytest.raises(PermissionError):
        profile_store.activate_profile(priv_id, viewer_username="other_admin")
    with pytest.raises(PermissionError):
        profile_store.delete_profile(priv_id, viewer_username="other_admin")

    # 任何人不能新建或重命名为「默认实景回字布局」，且公共模板不可删除/重命名
    with pytest.raises(ValueError, match="公共模板名称"):
        profile_store.create_profile("默认实景回字布局", saved_by="other_admin")
    with pytest.raises(ValueError, match="不可重命名"):
        profile_store.rename_profile(pub_id, "改名后的默认布局", saved_by="other_admin")
    with pytest.raises(ValueError, match="不可删除"):
        profile_store.delete_profile(pub_id, viewer_username="ww870411")

    # Global_admin 可以直接修改并保存公共模板内容，且 saved_by 始终保持为 "common"
    pub_updated = profile_store.update_profile(
        pub_id, layout=created["profile"]["layout"], saved_by="other_admin", viewer_is_global_admin=True
    )
    assert pub_updated["profile"]["saved_by"] == "common"
    # 非 Global_admin 不能覆盖公共模板
    with pytest.raises(PermissionError, match="Global_admin"):
        profile_store.update_profile(
            pub_id, layout=created["profile"]["layout"], saved_by="normal_user", viewer_is_global_admin=False
        )

    # 其他账号基于公共模板另存为自己的私有布局后，两个账号互不可见对方的私有布局
    other_priv = profile_store.create_profile("其他账号方案", source_profile_id=pub_id, saved_by="other_admin")
    ww_list = profile_store.list_profiles(viewer_username="ww870411")
    assert {p["id"] for p in ww_list["profiles"]} == {pub_id, priv_id}
    other_list2 = profile_store.list_profiles(viewer_username="other_admin")
    assert {p["id"] for p in other_list2["profiles"]} == {pub_id, other_priv["profile"]["id"]}
    with pytest.raises(ValueError, match="公共模板名称"):
        profile_store.rename_profile(other_priv["profile"]["id"], "默认实景回字布局", saved_by="other_admin")

