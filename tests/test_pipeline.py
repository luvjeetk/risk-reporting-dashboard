# Imports
from __future__ import annotations
from pathlib import Path
import xml.etree.ElementTree as ET
from fastapi.testclient import TestClient
import openpyxl
from app.server import app
from run_pipeline import execute_full_run
from src.pipeline import run_etl_pipeline

ROOT = Path(__file__).resolve().parent.parent


# XML checks
def test_xml_files() -> None:
    yx = ROOT / "alteryx" / "Risk_Reporting_ETL_Workflow.yxmd"
    tw = ROOT / "tableau" / "Risk_Reporting_Dashboard.twb"
    assert yx.exists() and tw.exists()
    assert ET.parse(yx).getroot().tag == "AlteryxDocument"
    assert ET.parse(tw).getroot().tag == "workbook"


# Pipeline checks
def test_q1_dq(tmp_path: Path) -> None:
    res = run_etl_pipeline(
        ROOT / "data" / "raw" / "loans_portfolio_q1.csv",
        ROOT / "data" / "raw" / "segment_thresholds.csv",
        tmp_path,
        "Q1",
    )
    dq = res["dq_summary"]
    assert dq["raw_rows"] == 24000
    assert dq["conservation_ok"] is True
    assert dq["raw_rows"] == dq["clean_rows"] + dq["quarantine_rows"]
    assert dq["duplicate_rows"] > 0
    assert dq["validation_fail_rows"] > 0
    assert res["clean_loans"]["loan_id"].is_unique


# Threshold checks
def test_thresholds(tmp_path: Path) -> None:
    res = run_etl_pipeline(
        ROOT / "data" / "raw" / "loans_portfolio_q1.csv",
        ROOT / "data" / "raw" / "segment_thresholds.csv",
        tmp_path,
        "Q1",
    )
    seg = res["segment_summary"]
    assert "BREACH" in set(seg["threshold_status"].unique())
    assert "NORMAL" in set(seg["threshold_status"].unique())
    for _, r in seg[seg["threshold_status"] == "BREACH"].iterrows():
        assert "BREACH:" in r["commentary"]


# Excel export
def test_refresh_and_excel() -> None:
    q1 = execute_full_run("q1")
    q2 = execute_full_run("q2")
    assert q1["dq_summary"]["raw_rows"] == 24000
    assert q2["dq_summary"]["raw_rows"] == 32581
    assert q2["metadata"]["kpis"]["total_exposure"] > q1["metadata"]["kpis"]["total_exposure"]

    wb = openpyxl.load_workbook(q2["excel_path"])
    assert len(wb.sheetnames) == 4
    execute_full_run("q1")


# API checks
def test_api() -> None:
    c = TestClient(app)
    r = c.get("/api/dashboard")
    assert r.status_code == 200
    assert r.json()["kpis"]["total_clean_loans"] > 20000
    assert len(r.json()["segments"]) == 6

    r2 = c.get("/api/dashboard", params={"segment": "Debt Consolidation"})
    assert r2.status_code == 200
    assert len(r2.json()["segments"]) == 1

    r3 = c.post("/api/refresh", params={"dataset": "q2"})
    assert r3.status_code == 200
    assert r3.json()["dq_summary"]["raw_rows"] == 32581

    c.post("/api/refresh", params={"dataset": "q1"})
    assert c.get("/api/export/excel").status_code == 200
