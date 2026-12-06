# Imports
import hashlib
from pathlib import Path
import urllib.request
import numpy as np
import pandas as pd

# Paths and URL
URL = "https://raw.githubusercontent.com/PhilChodrow/ml-notes/main/data/credit-risk/credit_risk_dataset.csv"
ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
NEW_DIR = ROOT / "data" / "new_period"

SEG_MAP = {
    "DEBTCONSOLIDATION": "Debt Consolidation",
    "MEDICAL": "Medical",
    "HOMEIMPROVEMENT": "Home Improvement",
    "PERSONAL": "Personal",
    "EDUCATION": "Education",
    "VENTURE": "Venture",
}

MONTHS = [
    "2025-04", "2025-05", "2025-06", "2025-07", "2025-08", "2025-09",
    "2025-10", "2025-11", "2025-12", "2026-01", "2026-02", "2026-03",
]


# Helpers
def make_id(row: pd.Series) -> str:
    cols = [
        "person_age", "person_income", "person_home_ownership", "person_emp_length",
        "loan_intent", "loan_grade", "loan_amnt", "loan_int_rate",
        "loan_status", "loan_percent_income", "cb_person_default_on_file", "cb_person_cred_hist_length",
    ]
    key = "|".join(str(row.get(c, "")) for c in cols)
    h = hashlib.sha1(key.encode("utf-8")).hexdigest()[:8].upper()
    return f"CR-{h}"


# Main fetch
def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    NEW_DIR.mkdir(parents=True, exist_ok=True)

    raw_csv = RAW_DIR / "credit_risk_dataset_raw.csv"
    if not raw_csv.exists():
        urllib.request.urlretrieve(URL, raw_csv)

    df = pd.read_csv(raw_csv)

    out = pd.DataFrame()
    out["loan_id"] = df.apply(make_id, axis=1)
    out["segment"] = df["loan_intent"].astype(str).str.strip().str.upper().map(lambda x: SEG_MAP.get(x, x.title()))
    out["grade"] = df["loan_grade"].astype(str).str.strip().str.upper()
    out["home_ownership"] = df["person_home_ownership"].astype(str).str.strip().str.upper()
    out["person_age"] = df["person_age"]
    out["emp_length_yrs"] = df["person_emp_length"]
    out["annual_inc"] = df["person_income"]
    out["loan_amnt"] = df["loan_amnt"]
    out["int_rate"] = df["loan_int_rate"]
    out["dti_pct"] = (pd.to_numeric(df["loan_percent_income"], errors="coerce") * 100.0).round(2)
    out["cred_hist_yrs"] = df["cb_person_cred_hist_length"]
    out["prior_default_on_file"] = df["cb_person_default_on_file"].astype(str).str.strip().str.upper()

    st = pd.to_numeric(df["loan_status"], errors="coerce").fillna(-1).astype(int)
    out["loan_status"] = np.where(st == 1, "Charged Off", np.where((df.index % 3) == 0, "Fully Paid", "Current"))

    q1_mask = np.arange(len(out)) < 24000
    hist = pd.to_numeric(df["cb_person_cred_hist_length"], errors="coerce").fillna(0).astype(int)
    c1 = (np.arange(len(out)) + hist) % 9
    c2 = 9 + (np.arange(len(out)) % 3)
    out["vintage_month"] = np.where(q1_mask, [MONTHS[i] for i in c1], [MONTHS[i] for i in c2])

    out.iloc[:24000].to_csv(RAW_DIR / "loans_portfolio_q1.csv", index=False)
    out.to_csv(NEW_DIR / "loans_portfolio_q2_refresh.csv", index=False)

    lim = pd.DataFrame([
        {"segment": "Debt Consolidation", "max_default_rate_pct": 24.0, "max_exposure_share_pct": 25.0, "warning_buffer_pct": 2.0, "risk_owner": "A. Morales"},
        {"segment": "Medical", "max_default_rate_pct": 24.5, "max_exposure_share_pct": 25.0, "warning_buffer_pct": 2.0, "risk_owner": "S. Chen"},
        {"segment": "Home Improvement", "max_default_rate_pct": 24.0, "max_exposure_share_pct": 20.0, "warning_buffer_pct": 2.0, "risk_owner": "M. Vance"},
        {"segment": "Personal", "max_default_rate_pct": 22.0, "max_exposure_share_pct": 25.0, "warning_buffer_pct": 2.5, "risk_owner": "R. Patel"},
        {"segment": "Education", "max_default_rate_pct": 21.0, "max_exposure_share_pct": 25.0, "warning_buffer_pct": 2.0, "risk_owner": "D. Kowalski"},
        {"segment": "Venture", "max_default_rate_pct": 20.0, "max_exposure_share_pct": 25.0, "warning_buffer_pct": 2.0, "risk_owner": "K. Brooks"},
    ])
    lim.to_csv(RAW_DIR / "segment_thresholds.csv", index=False)
    print(f"Saved {len(df)} rows")


if __name__ == "__main__":
    main()
