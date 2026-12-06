# Imports
from __future__ import annotations
import json
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import numpy as np
import pandas as pd
from run_pipeline import OUTPUT_XLSX, PROCESSED_DIR, execute_full_run
from src.commentary import evaluate_segment_thresholds

# App setup
ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
LIMITS_CSV = ROOT / "data" / "raw" / "segment_thresholds.csv"

app = FastAPI(title="Credit Risk Dashboard")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# Data helper
def ensure_data() -> None:
    if not (PROCESSED_DIR / "clean_loans.csv").exists():
        execute_full_run("q1")


# Routes
@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/dashboard")
def dashboard(
    segment: Optional[str] = Query(None),
    grade: Optional[str] = Query(None),
    vintage: Optional[str] = Query(None),
    home_ownership: Optional[str] = Query(None),
    breaches_only: bool = Query(False),
) -> dict:
    ensure_data()

    df = pd.read_csv(PROCESSED_DIR / "clean_loans.csv")
    lim = pd.read_csv(LIMITS_CSV)
    lim["segment"] = lim["segment"].astype(str).str.strip()
    bad = pd.read_csv(PROCESSED_DIR / "dq_quarantine.csv")

    with open(PROCESSED_DIR / "pipeline_run_metadata.json", encoding="utf-8") as f:
        meta = json.load(f)

    opts = {
        "segments": sorted(df["segment"].dropna().unique().tolist()),
        "grades": sorted(df["grade"].dropna().unique().tolist()),
        "vintages": sorted(df["vintage_month"].dropna().unique().tolist()),
        "home_ownerships": sorted(df["home_ownership"].dropna().unique().tolist()),
    }

    sub = df.copy()
    if segment and segment != "ALL":
        sub = sub[sub["segment"] == segment]
    if grade and grade != "ALL":
        sub = sub[sub["grade"] == grade]
    if vintage and vintage != "ALL":
        sub = sub[sub["vintage_month"] == vintage]
    if home_ownership and home_ownership != "ALL":
        sub = sub[sub["home_ownership"] == home_ownership]

    if sub.empty:
        return {
            "metadata": meta,
            "filter_options": opts,
            "kpis": {
                "total_clean_loans": 0,
                "total_exposure": 0.0,
                "portfolio_default_rate_pct": 0.0,
                "portfolio_avg_int_rate": 0.0,
                "portfolio_avg_dti": 0.0,
                "portfolio_prior_default_pct": 0.0,
                "breach_count": 0,
                "watch_count": 0,
            },
            "segments": [],
            "vintage_trends": [],
            "quarantine_sample": bad.head(50).fillna("").to_dict(orient="records"),
        }

    act_lim = lim[lim["segment"] == segment].copy() if segment and segment != "ALL" else lim.copy()
    seg_df, _ = evaluate_segment_thresholds(sub, act_lim)
    seg_df = seg_df[seg_df["loan_count"] > 0].copy()

    if breaches_only:
        seg_df = seg_df[seg_df["threshold_status"].isin(["BREACH", "WATCH"])].copy()
        keep = set(seg_df["segment"].tolist())
        t_df = sub[sub["segment"].isin(keep)].copy()
    else:
        t_df = sub

    if t_df.empty:
        trends: list[dict] = []
    else:
        v = t_df.groupby(["vintage_month", "segment"], as_index=False).agg(
            loan_count=("loan_id", "count"),
            total_exposure=("exposure_amnt", "sum"),
            default_count=("is_default", "sum"),
        ).sort_values(["vintage_month", "segment"])
        v["default_rate_pct"] = (v["default_count"] / v["loan_count"] * 100.0).round(2)
        v["total_exposure"] = v["total_exposure"].round(2)
        trends = v.to_dict(orient="records")

    b_cnt = int((seg_df["threshold_status"] == "BREACH").sum()) if not seg_df.empty else 0
    w_cnt = int((seg_df["threshold_status"] == "WATCH").sum()) if not seg_df.empty else 0

    kpis = {
        "total_clean_loans": int(len(sub)),
        "total_exposure": round(float(sub["exposure_amnt"].sum()), 2),
        "portfolio_default_rate_pct": round(float(sub["is_default"].mean() * 100.0), 2),
        "portfolio_avg_int_rate": round(float(sub["int_rate"].mean()), 2),
        "portfolio_avg_dti": round(float(sub["dti_pct"].mean()), 2),
        "portfolio_prior_default_pct": round(float((sub["prior_default_on_file"] == "Y").mean() * 100.0), 2),
        "breach_count": b_cnt,
        "watch_count": w_cnt,
    }

    return {
        "metadata": meta,
        "filter_options": opts,
        "kpis": kpis,
        "segments": seg_df.replace({np.nan: None}).to_dict(orient="records"),
        "vintage_trends": trends,
        "quarantine_sample": bad.head(100).fillna("").to_dict(orient="records"),
    }


@app.post("/api/refresh")
def refresh(dataset: str = Query("q2", pattern="^(q1|q2)$")) -> dict:
    try:
        res = execute_full_run(dataset)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {
        "status": "refreshed",
        "dataset": dataset,
        "dq_summary": res["dq_summary"],
        "kpis": res["metadata"]["kpis"],
    }


@app.get("/api/export/excel")
def export_excel() -> FileResponse:
    ensure_data()
    if not OUTPUT_XLSX.exists():
        execute_full_run("q1")
    return FileResponse(
        path=OUTPUT_XLSX,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename="Risk_Reporting_Executive_Pack.xlsx",
    )
