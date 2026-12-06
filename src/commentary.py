# Imports
from __future__ import annotations
import pandas as pd


# Threshold checks
def evaluate_segment_thresholds(df: pd.DataFrame, lim: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    if df.empty:
        raise ValueError("Empty dataset")

    tot_exp = float(df["exposure_amnt"].sum())
    p_rate = float(df["int_rate"].mean())
    p_dti = float(df["dti_pct"].mean())
    p_dg = float(df["is_high_risk_grade"].mean() * 100.0)
    p_prev = float((df["prior_default_on_file"] == "Y").mean() * 100.0)

    grp = df.groupby("segment", as_index=False).agg(
        loan_count=("loan_id", "count"),
        total_exposure=("exposure_amnt", "sum"),
        avg_int_rate=("int_rate", "mean"),
        avg_dti=("dti_pct", "mean"),
        avg_income=("annual_inc", "mean"),
        high_risk_grade_count=("is_high_risk_grade", "sum"),
        prior_default_count=("is_prior_default", "sum"),
        default_count=("is_default", "sum"),
    )

    m = lim.merge(grp, on="segment", how="left")
    for c in ("loan_count", "high_risk_grade_count", "prior_default_count", "default_count"):
        m[c] = m[c].fillna(0).astype(int)
    for c in ("total_exposure", "avg_int_rate", "avg_dti", "avg_income"):
        m[c] = m[c].fillna(0.0)

    rows: list[dict] = []
    for _, r in m.iterrows():
        seg = str(r["segment"])
        n = int(r["loan_count"])
        exp = float(r["total_exposure"])
        exp_pct = (exp / tot_exp * 100.0) if tot_exp > 0 else 0.0
        def_pct = (int(r["default_count"]) / n * 100.0) if n > 0 else 0.0
        dg_pct = (int(r["high_risk_grade_count"]) / n * 100.0) if n > 0 else 0.0
        prev_pct = (int(r["prior_default_count"]) / n * 100.0) if n > 0 else 0.0

        max_def = float(r["max_default_rate_pct"])
        max_exp = float(r["max_exposure_share_pct"])
        buf = float(r["warning_buffer_pct"])

        checks = [("Default Rate", def_pct, max_def), ("Exposure Share", exp_pct, max_exp)]
        breaches = [f"{k} ({v:.2f}% > {lim_v:.2f}%)" for k, v, lim_v in checks if v > lim_v]
        watches = [f"{k} ({v:.2f}% vs {lim_v:.2f}%)" for k, v, lim_v in checks if lim_v - buf <= v <= lim_v]

        status = "BREACH" if breaches else ("WATCH" if watches else "NORMAL")
        seg_df = df[df["segment"] == seg]
        note = make_note(
            seg, status, breaches, watches, seg_df,
            float(r["avg_int_rate"]), float(r["avg_dti"]), dg_pct, prev_pct,
            p_rate, p_dti, p_dg, p_prev,
        )

        rows.append({
            "segment": seg,
            "risk_owner": str(r["risk_owner"]),
            "loan_count": n,
            "total_exposure": round(exp, 2),
            "exposure_share_pct": round(exp_pct, 2),
            "avg_int_rate": round(float(r["avg_int_rate"]), 2),
            "avg_dti": round(float(r["avg_dti"]), 2),
            "avg_income": round(float(r["avg_income"]), 0),
            "high_risk_grade_pct": round(dg_pct, 2),
            "prior_default_pct": round(prev_pct, 2),
            "default_count": int(r["default_count"]),
            "default_rate_pct": round(def_pct, 2),
            "max_default_rate_pct": round(max_def, 2),
            "max_exposure_share_pct": round(max_exp, 2),
            "warning_buffer_pct": round(buf, 2),
            "breached_metrics": "; ".join(breaches) if breaches else "None",
            "watch_metrics": "; ".join(watches) if watches else "None",
            "threshold_status": status,
            "commentary": note,
        })

    out = pd.DataFrame(rows)
    rank = {"BREACH": 0, "WATCH": 1, "NORMAL": 2}
    out["_r"] = out["threshold_status"].map(rank)
    out = out.sort_values(["_r", "total_exposure"], ascending=[True, False]).drop(columns=["_r"]).reset_index(drop=True)

    bench = {
        "portfolio_total_exposure": round(tot_exp, 2),
        "portfolio_avg_int_rate": round(p_rate, 2),
        "portfolio_avg_dti": round(p_dti, 2),
        "portfolio_grade_dg_pct": round(p_dg, 2),
        "portfolio_prior_default_pct": round(p_prev, 2),
    }
    return out, bench


# Segment commentary
def make_note(
    seg: str,
    status: str,
    breaches: list[str],
    watches: list[str],
    seg_df: pd.DataFrame,
    rate: float,
    dti: float,
    dg_pct: float,
    prev_pct: float,
    p_rate: float,
    p_dti: float,
    p_dg: float,
    p_prev: float,
) -> str:
    if seg_df.empty:
        return f"{seg}: No loans."

    bad = seg_df[seg_df["is_default"] == 1]
    if not bad.empty:
        top_h = bad.groupby("home_ownership", as_index=False).agg(n=("loan_id", "count"), e=("exposure_amnt", "sum")).sort_values(["n", "e"], ascending=[False, False]).iloc[0]
        top_g = bad.groupby("grade", as_index=False).agg(n=("loan_id", "count")).sort_values("n", ascending=False).iloc[0]
        good = seg_df[seg_df["is_default"] == 0]
        bad_dti = float(bad["dti_pct"].mean())
        good_dti = float(good["dti_pct"].mean()) if not good.empty else bad_dti
        tail = f"Defaulted DTI {bad_dti:.1f}% vs {good_dti:.1f}% performing; top defaults in {top_h['home_ownership']} ({int(top_h['n'])}) and Grade {top_g['grade']} ({int(top_g['n'])})."
    else:
        tail = "No defaults in active cohorts."

    if status == "NORMAL":
        return f"{seg} within limits (Avg Rate {rate:.2f}%, Avg DTI {dti:.1f}%, Grade D-G {dg_pct:.1f}%). {tail}"

    hits = breaches if status == "BREACH" else watches
    drivers = [
        f"Avg Rate {rate:.2f}% ({rate - p_rate:+.2f} pp)",
        f"Avg DTI {dti:.1f}% ({dti - p_dti:+.1f} pp)",
        f"Grade D-G {dg_pct:.1f}% ({dg_pct - p_dg:+.1f} pp)",
        f"Prior default {prev_pct:.1f}% ({prev_pct - p_prev:+.1f} pp)",
    ]
    return f"{status}: {'; '.join(hits)}. Key drivers: {', '.join(drivers)}. {tail}"
