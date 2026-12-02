# -*- coding: utf-8 -*-
"""
monthly_data_pull 导表引擎核心单元测试。
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Dict, List

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from backend.projects.monthly_data_pull.api.workspace import router as workspace_router
from backend.projects.monthly_data_pull.services.engine import (
    StoredFileInfo,
    execute_mapping,
)


def _create_mapping_excel(path: Path, rows: List[List[Any]]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.append(
        [
            "子公司",
            "子公司月报表指标名称",
            "子公司月报表源文件",
            "源sheet",
            "源本月",
            "源累计",
            "目标文件",
            "目标sheet",
            "目标本月",
            "目标累计",
            "推荐动作",
        ]
    )
    for row in rows:
        ws.append(row)
    wb.save(str(path))
    wb.close()


def _prepare_buckets(tmp_path: Path) -> Dict[str, Path]:
    buckets = {
        "mapping_rules": tmp_path / "mapping_rules",
        "source_reports": tmp_path / "source_reports",
        "target_templates": tmp_path / "target_templates",
        "outputs": tmp_path / "outputs",
    }
    for dir_path in buckets.values():
        dir_path.mkdir(parents=True, exist_ok=True)
    return buckets


def test_keep_formula_and_preserve_original_and_tolerance_and_sum_fallback(tmp_path: Path):
    """验证公式保留、保留公式动作不改死数、0.01容差、SUM与无缓存公式兜底重算。"""
    buckets = _prepare_buckets(tmp_path)

    # 1) 构造源文件：
    #    - B2/B3 有数值，B4 为无缓存的 =SUM(B2:B3)（openpyxl 保存时 data_only=True 读取为 None）
    #    - B5 为跨页引用无缓存公式 ='明细'!A1+B2
    #    - B6 为真正空单元格
    #    - B7 为不支持函数公式 =VLOOKUP(1,A1:B2,2,0)
    #    - C2 为累计值 100.005（用于测试 0.01 容差）
    #    - C3 为固定容量 10（用于测试“只粘贴本月(累计保留公式)”不覆盖目标静态数）
    src_wb = Workbook()
    ws_src = src_wb.active
    ws_src.title = "本月"
    ws_src["B2"] = 12.5
    ws_src["B3"] = 7.5
    ws_src["B4"] = "=SUM(B2:B3)"
    ws_src["B5"] = "='明细'!A1+B2"
    ws_src["B7"] = "=VLOOKUP(1,A1:B2,2,0)"
    ws_src["C2"] = 100.005
    ws_src["C3"] = 99
    ws_src["C4"] = 200
    ws_detail = src_wb.create_sheet("明细")
    ws_detail["A1"] = 5
    src_path = buckets["source_reports"] / "src.xlsx"
    src_wb.save(str(src_path))
    src_wb.close()

    # 2) 构造目标底表：
    #    - D2 本月写入 12.5，E2 为累计公式 =D2+'上月'!E2（=12.5+87.5=100.0，与 100.005 差 0.005 <= 0.01）
    #    - D3 本月写入，E3 原先是静态死数 10（规则为只粘贴本月累计保留公式 -> 不应被 99 覆盖）
    #    - D4 本来就是公式 =D2+1，且规则为“保持当前公式，自动计算” -> 不应被 B4 覆盖
    #    - D5 接收 B5 兜底重算值 (5+12.5=17.5)
    #    - D6 对应源空单元 B6
    #    - D7 对应不支持函数的无缓存公式 B7
    #    - D8 本来就是公式 =D2*2，但规则误写为只粘贴本月 -> 安全兜底同样不覆盖目标公式
    tgt_wb = Workbook()
    ws_tgt = tgt_wb.active
    ws_tgt.title = "26.11"
    ws_tgt["E2"] = "=D2+'上月'!E2"
    ws_tgt["E3"] = 10
    ws_tgt["D4"] = "=D2+1"
    ws_tgt["D8"] = "=D2*2"
    ws_prev = tgt_wb.create_sheet("上月")
    ws_prev["E2"] = 87.5
    tgt_path = buckets["target_templates"] / "tgt.xlsx"
    tgt_wb.save(str(tgt_path))
    tgt_wb.close()

    # 3) 构造映射规则
    mapping_path = buckets["mapping_rules"] / "map.xlsx"
    _create_mapping_excel(
        mapping_path,
        [
            ["单位A", "指标1-本月+公式累计", "src.xlsx", "本月", "B2", "C2", "tgt.xlsx", "26.11", "D2", "E2", "只粘贴本月(累计保留公式)"],
            ["单位A", "指标2-静态累计不改", "src.xlsx", "本月", "B3", "C3", "tgt.xlsx", "26.11", "D3", "E3", "只粘贴本月(累计保留公式)"],
            ["单位A", "指标3-保持当前公式", "src.xlsx", "本月", "B4", "C4", "tgt.xlsx", "26.11", "D4", "E4", "保持当前公式，自动计算"],
            ["单位A", "指标4-SUM无缓存兜底", "src.xlsx", "本月", "B4", "", "tgt.xlsx", "26.11", "D5", "", "只粘贴本月(累计保留公式)"],
            ["单位A", "指标5-跨页无缓存兜底", "src.xlsx", "本月", "B5", "", "tgt.xlsx", "26.11", "D9", "", "只粘贴本月(累计保留公式)"],
            ["单位A", "指标6-源真为空", "src.xlsx", "本月", "B6", "", "tgt.xlsx", "26.11", "D6", "", "只粘贴本月(累计保留公式)"],
            ["单位A", "指标7-不支持函数公式", "src.xlsx", "本月", "B7", "", "tgt.xlsx", "26.11", "D7", "", "只粘贴本月(累计保留公式)"],
            ["单位A", "指标8-目标本月公式保护", "src.xlsx", "本月", "B2", "", "tgt.xlsx", "26.11", "D8", "", "只粘贴本月(累计保留公式)"],
        ],
    )

    outputs = execute_mapping(
        mapping_path,
        {"src.xlsx": StoredFileInfo(bucket="source_reports", stored_name="src.xlsx", sheet="本月")},
        {"tgt.xlsx": StoredFileInfo(bucket="target_templates", stored_name="tgt.xlsx", sheet="26.11")},
        buckets,
    )

    xlsx_out = [p for p in outputs if p.suffix == ".xlsx"][0]
    log_out = [p for p in outputs if p.suffix == ".json"][0]

    wb_res = load_workbook(filename=str(xlsx_out), data_only=False)
    ws_res = wb_res["26.11"]
    assert ws_res["D2"].value == 12.5
    assert ws_res["E2"].value == "=D2+'上月'!E2"
    assert ws_res["D3"].value == 7.5
    assert ws_res["E3"].value == 10  # 死数字也不能被改写
    assert ws_res["D4"].value == "=D2+1"  # 保持当前公式，自动计算，绝不覆盖
    assert ws_res["D5"].value == 20.0  # =SUM(B2:B3) 兜底重算结果
    assert ws_res["D9"].value == 17.5  # ='明细'!A1+B2 兜底重算结果
    assert ws_res["D8"].value == "=D2*2"  # 目标本月已是公式也不覆盖
    wb_res.close()

    log_data = json.loads(log_out.read_text(encoding="utf-8"))
    stats = log_data["acc_compare_stats"]
    assert stats["skipped_target_formula"] == 2  # E2(公式) + E3(静态保留)
    logs = log_data["logs"]

    # 指标1：容差 0.005 <= 0.01 应判定 ok
    assert logs[0]["acc_compare_status"] == "ok"
    # 指标2：E3(10) vs C3(99) 应保留原值并报 mismatch
    assert logs[1]["acc_action"] == "preserve_original"
    assert logs[1]["acc_compare_status"] == "mismatch"
    # 指标3：跳过写入
    assert logs[2]["month_action"] == "skip_keep_formula"
    # 指标4/5：触发兜底重算
    assert logs[3]["status"] == "ok"
    assert logs[3]["src_recalc_month"]
    assert logs[4]["status"] == "ok"
    assert logs[4]["src_recalc_month"]
    # 指标6：真正空单元
    assert logs[5]["status"] == "warn_source_empty"
    # 指标7：无缓存且不支持的函数公式提示
    assert logs[6]["status"] == "warn_source_formula_uncached"
    # 指标8：目标本月公式保护
    assert logs[7]["month_action"] == "preserve_formula"


def test_download_outputs_zip_selected_files_only(tmp_path: Path, monkeypatch):
    """验证打包下载接口在传入 files 参数时仅打包指定文件，不混入旧文件。"""
    from fastapi import FastAPI
    from backend.projects.monthly_data_pull.api import workspace as ws_mod

    outputs_dir = tmp_path / "outputs"
    outputs_dir.mkdir(parents=True, exist_ok=True)
    (outputs_dir / "old_20260401.xlsx").write_bytes(b"old-data")
    (outputs_dir / "new_20261201.xlsx").write_bytes(b"new-data")
    (outputs_dir / "execution_log_20261201.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr(ws_mod, "_resolve_bucket_dir", lambda bucket: tmp_path / bucket)

    app = FastAPI()
    app.include_router(workspace_router)
    client = TestClient(app)

    resp = client.get(
        "/monthly-data-pull/download-outputs-zip",
        params=[("files", "new_20261201.xlsx"), ("files", "execution_log_20261201.json")],
    )
    assert resp.status_code == 200
    zip_path = tmp_path / "resp.zip"
    zip_path.write_bytes(resp.content)
    import zipfile

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = sorted(zf.namelist())
    assert names == ["execution_log_20261201.json", "new_20261201.xlsx"]


def test_clear_workspace_preserves_mapping_rules_by_default(tmp_path: Path, monkeypatch):
    """验证清空工作目录默认保留 mapping_rules，仅清理源表/底表/输出文件。"""
    from fastapi import FastAPI
    from backend.projects.monthly_data_pull.api import workspace as ws_mod

    buckets = _prepare_buckets(tmp_path)
    (buckets["mapping_rules"] / "rule.xlsx").write_bytes(b"rule")
    (buckets["source_reports"] / "src.xlsx").write_bytes(b"src")
    (buckets["target_templates"] / "tgt.xlsx").write_bytes(b"tgt")
    (buckets["outputs"] / "out.xlsx").write_bytes(b"out")

    monkeypatch.setattr(ws_mod, "_default_directories", lambda: {
        "root": tmp_path,
        "mapping_rules_dir": buckets["mapping_rules"],
        "source_reports_dir": buckets["source_reports"],
        "target_templates_dir": buckets["target_templates"],
        "outputs_dir": buckets["outputs"],
    })

    app = FastAPI()
    app.include_router(workspace_router)
    client = TestClient(app)

    resp = client.post("/monthly-data-pull/clear-workspace")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["cleared"] == {
        "mapping_rules": 0,
        "source_reports": 1,
        "target_templates": 1,
        "outputs": 1,
    }
    assert (buckets["mapping_rules"] / "rule.xlsx").exists()
    assert not (buckets["source_reports"] / "src.xlsx").exists()
    assert not (buckets["target_templates"] / "tgt.xlsx").exists()
    assert not (buckets["outputs"] / "out.xlsx").exists()
