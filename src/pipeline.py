# Imports
from __future__ import annotations
from datetime import datetime, timezone
import json
from pathlib import Path
import numpy as np
import pandas as pd
from src.commentary import evaluate_segment_thresholds

# Constants
GRADES = {"A", "B", "C", "D", "E", "F", "G"}
HOMES = {"RENT", "OWN", "MORTGAGE", "OTHER"}
STATUSES = {"current": "Current", "charged off": "Charged Off", "fully paid": "Fully Paid"}
SEGMENTS = {
    "debt consolidation": "Debt Consolidation",
    "debtconsolidation": "Debt Consolidation",
    "medical": "Medical",
    "home improvement": "Home Improvement",
    "homeimprovement": "Home Improvement",
    "personal": "Personal",
    "education": "Education",
    "venture": "Venture",
}


# Clean text
def clean_col(s: pd.Series) -> pd.Series:
    return s.fillna("").astype(str).str.strip()


# Validate rows
def check_rows(raw: pd.DataFrame, valid_segs: set[str]) -> pd.DataFrame:
    df = raw.copy()
    df["_id"] = np.arange(1, len(df) + 1)

    df["loan_id"] = clean_col(df["loan_id"]).str.upper()
    df["segment"] = clean_col(df["segment"]).str.lower().map(lambda s: SEGMENTS.get(s, s.title() if s else ""))
    df["grade"] = clean_col(df["grade"]).str.upper()
    df["home_ownership"] = clean_col(df["home_ownership"]).str.upper()
    df["prior_default_on_file"] = clean_col(df["prior_default_on_file"]).str.upper()
    df["vintage_month"] = clean_col(df["vintage_month"])
    df["loan_status"] = clean_col(df["loan_status"]).str.lower().map(lambda s: STATUSES.get(s, s.title() if s else ""))

    for c in ("person_age", "emp_length_yrs", "annual_inc", "loan_amnt", "int_rate", "dti_pct", "cred_hist_yrs"):
        df[c] = pd.to_numeric(df[c], errors="coerce")

    out_reasons: list[str] = []
    for r in df.itertuples(index=False):
        errs: list[str] = []
        if not r.loan_id:
            errs.append("MISSING_LOAN_ID")
        if r.segment not in valid_segs:
            errs.append("INVALID_SEGMENT")
        if r.grade not in GRADES:
            errs.append("INVALID_GRADE")
        if r.home_ownership not in HOMES:
            errs.append("INVALID_HOME_OWNERSHIP")
        if r.loan_status not in STATUSES.values():
            errs.append("INVALID_STATUS")
        if not r.vintage_month:
            errs.append("MISSING_VINTAGE")
        if pd.isna(r.person_age):
            errs.append("MISSING_AGE")
        elif r.person_age < 18 or r.person_age > 95:
            errs.append("OUT_OF_RANGE_AGE")
        if pd.isna(r.emp_length_yrs):
            errs.append("MISSING_EMP_LENGTH")
        elif r.emp_length_yrs < 0 or r.emp_length_yrs > 60:
            errs.append("OUT_OF_RANGE_EMP_LENGTH")
        if pd.isna(r.annual_inc) or r.annual_inc <= 0:
            errs.append("NEGATIVE_OR_ZERO_INCOME")
        if pd.isna(r.loan_amnt) or r.loan_amnt <= 0 or r.loan_amnt > 1_000_000:
            errs.append("INVALID_LOAN_AMNT")
        if pd.isna(r.int_rate):
            errs.append("MISSING_INT_RATE")
        elif r.int_rate <= 0 or r.int_rate > 45.0:
            errs.append("INVALID_INT_RATE")
        if pd.isna(r.dti_pct):
            errs.append("MISSING_DTI")
        elif r.dti_pct < 0 or r.dti_pct > 100.0:
            errs.append("OUT_OF_RANGE_DTI")
        out_reasons.append("; ".join(errs))

    df["dq_reason"] = out_reasons
    df["dq_status"] = np.where(df["dq_reason"] == "", "PASS", "FAIL")
    return df


# Run pipeline
def run_etl_pipeline(
    loans_path: Path | str,
    thresholds_path: Path | str,
    processed_dir: Path | str,
    dataset_label: str = "Q1",
) -> dict:
    loans_csv = Path(loans_path)
    lim_csv = Path(thresholds_path)
    out_dir = Path(processed_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    raw = pd.read_csv(loans_csv)
    lim = pd.read_csv(lim_csv)
    lim["segment"] = clean_col(lim["segment"])
    valid_segs = set(lim["segment"].tolist())
    n_raw = len(raw)

    # Deduplicate and filter
    df = check_rows(raw, valid_segs)
    df["_p"] = np.where(df["dq_status"] == "PASS", 0, 1)
    df = df.sort_values(["_p", "_id"], ascending=[True, True]).drop(columns=["_p"]).reset_index(drop=True)

    is_dup = df["loan_id"].ne("") & df.duplicated(subset=["loan_id"], keep="first")
    uniq = df[~is_dup].copy()
    dups = df[is_dup].copy()
    if not dups.empty:
        dups["dq_reason"] = dups["dq_reason"].map(lambda s: f"{s}; DUPLICATE_LOAN_ID" if s else "DUPLICATE_LOAN_ID")
        dups["dq_status"] = "FAIL"

    ok = uniq[uniq["dq_status"] == "PASS"].copy()
    fails = uniq[uniq["dq_status"] != "PASS"].copy()
    bad = pd.concat([dups, fails], ignore_index=True).sort_values("_id").reset_index(drop=True)

    if n_raw != len(ok) + len(bad):
        raise AssertionError("Row count mismatch")

    # Join limits
    ok["exposure_amnt"] = ok["loan_amnt"].astype(float)
    ok["is_default"] = (ok["loan_status"] == "Charged Off").astype(int)
    ok["is_high_risk_grade"] = ok["grade"].isin(["D", "E", "F", "G"]).astype(int)
    ok["is_prior_default"] = (ok["prior_default_on_file"] == "Y").astype(int)

    joined = ok.merge(
        lim[["segment", "max_default_rate_pct", "max_exposure_share_pct", "warning_buffer_pct", "risk_owner"]],
        on="segment",
        how="left",
    ).sort_values("_id").reset_index(drop=True)

    # Aggregate stats
    seg_df, bench = evaluate_segment_thresholds(joined, lim)

    vint_df = joined.groupby(["segment", "vintage_month"], as_index=False).agg(
        loan_count=("loan_id", "count"),
        total_exposure=("exposure_amnt", "sum"),
        default_count=("is_default", "sum"),
        avg_int_rate=("int_rate", "mean"),
        avg_dti=("dti_pct", "mean"),
        high_risk_grade_count=("is_high_risk_grade", "sum"),
    )
    vint_df["total_exposure"] = vint_df["total_exposure"].round(2)
    vint_df["default_rate_pct"] = (vint_df["default_count"] / vint_df["loan_count"] * 100.0).round(2)
    vint_df["avg_int_rate"] = vint_df["avg_int_rate"].round(2)
    vint_df["avg_dti"] = vint_df["avg_dti"].round(2)
    vint_df["high_risk_grade_pct"] = (vint_df["high_risk_grade_count"] / vint_df["loan_count"] * 100.0).round(2)

    vint_df = vint_df.merge(lim[["segment", "max_default_rate_pct", "warning_buffer_pct"]], on="segment", how="left")
    vint_df["threshold_status"] = np.where(
        vint_df["default_rate_pct"] > vint_df["max_default_rate_pct"],
        "BREACH",
        np.where(
            vint_df["default_rate_pct"] >= (vint_df["max_default_rate_pct"] - vint_df["warning_buffer_pct"]),
            "WATCH",
            "NORMAL",
        ),
    )
    vint_df = vint_df.drop(columns=["high_risk_grade_count", "warning_buffer_pct"]).sort_values(
        ["vintage_month", "segment"]
    ).reset_index(drop=True)

    # DQ summary
    counts: dict[str, int] = {}
    both = 0
    for txt in bad["dq_reason"].tolist():
        parts = [p.strip() for p in str(txt).split(";") if p.strip()]
        if "DUPLICATE_LOAN_ID" in parts and len(parts) > 1:
            both += 1
        for p in parts:
            counts[p] = counts.get(p, 0) + 1

    dq = {
        "dataset_label": dataset_label,
        "raw_rows": n_raw,
        "clean_rows": len(ok),
        "quarantine_rows": len(bad),
        "conservation_ok": n_raw == len(ok) + len(bad),
        "pass_rate_pct": round(len(ok) / n_raw * 100.0, 2) if n_raw else 0.0,
        "quarantine_rate_pct": round(len(bad) / n_raw * 100.0, 2) if n_raw else 0.0,
        "duplicate_rows": int(len(dups)),
        "validation_fail_rows": int(len(fails)),
        "both_dup_and_invalid_rows": both,
        "reason_breakdown": dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))),
    }

    # Write outputs
    ok_out = joined.drop(columns=["_id"])
    bad_out = bad.drop(columns=["_id"])

    ok_out.to_csv(out_dir / "clean_loans.csv", index=False)
    bad_out.to_csv(out_dir / "dq_quarantine.csv", index=False)
    seg_df.to_csv(out_dir / "segment_risk_summary.csv", index=False)
    vint_df.to_csv(out_dir / "vintage_trends.csv", index=False)

    with open(out_dir / "dq_summary.json", "w", encoding="utf-8") as f:
        json.dump(dq, f, indent=2)

    b_segs = seg_df[seg_df["threshold_status"] == "BREACH"]["segment"].tolist()
    w_segs = seg_df[seg_df["threshold_status"] == "WATCH"]["segment"].tolist()
    def_rate = round(float(ok_out["is_default"].mean() * 100.0), 2) if len(ok) else 0.0

    meta = {
        "run_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_label": dataset_label,
        "loans_source": str(loans_csv),
        "thresholds_source": str(lim_csv),
        "kpis": {
            "total_clean_loans": len(ok),
            "total_exposure": bench["portfolio_total_exposure"],
            "portfolio_default_rate_pct": def_rate,
            "portfolio_avg_int_rate": bench["portfolio_avg_int_rate"],
            "portfolio_avg_dti": bench["portfolio_avg_dti"],
            "portfolio_grade_dg_pct": bench["portfolio_grade_dg_pct"],
            "portfolio_prior_default_pct": bench["portfolio_prior_default_pct"],
            "breach_count": len(b_segs),
            "watch_count": len(w_segs),
            "breach_segments": b_segs,
            "watch_segments": w_segs,
        },
        "dq_summary": dq,
    }
    with open(out_dir / "pipeline_run_metadata.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    return {
        "metadata": meta,
        "dq_summary": dq,
        "segment_summary": seg_df,
        "vintage_trends": vint_df,
        "clean_loans": ok_out,
        "quarantine": bad_out,
    }
