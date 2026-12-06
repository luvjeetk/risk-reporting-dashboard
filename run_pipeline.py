# Imports
from __future__ import annotations
import argparse
from pathlib import Path
from src.excel_export import export_risk_pack
from src.pipeline import run_etl_pipeline

# Paths
ROOT = Path(__file__).resolve().parent
DEFAULT_THRESHOLDS = ROOT / "data" / "raw" / "segment_thresholds.csv"
PROCESSED_DIR = ROOT / "data" / "processed"
OUTPUT_XLSX = ROOT / "output" / "Risk_Reporting_Executive_Pack.xlsx"

DATASETS = {
    "q1": ("Q1 Slice", ROOT / "data" / "raw" / "loans_portfolio_q1.csv"),
    "q2": ("Full Refresh", ROOT / "data" / "new_period" / "loans_portfolio_q2_refresh.csv"),
}


# Runner
def execute_full_run(dataset: str = "q1", input_path: str | None = None) -> dict:
    if input_path:
        csv_path = Path(input_path)
        lbl = csv_path.stem
    else:
        key = dataset.lower()
        if key not in DATASETS:
            raise ValueError(f"Unsupported dataset: {dataset}")
        lbl, csv_path = DATASETS[key]

    res = run_etl_pipeline(csv_path, DEFAULT_THRESHOLDS, PROCESSED_DIR, lbl)
    xlsx = export_risk_pack(OUTPUT_XLSX, res["metadata"], res["segment_summary"], res["vintage_trends"], res["quarantine"])
    res["excel_path"] = str(xlsx)
    return res


# CLI entry
def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", choices=["q1", "q2"], default="q1")
    p.add_argument("--input", type=str, default=None)
    args = p.parse_args()

    res = execute_full_run(args.dataset, args.input)
    dq = res["dq_summary"]
    k = res["metadata"]["kpis"]
    print(f"[{dq['dataset_label']}] Raw={dq['raw_rows']} Clean={dq['clean_rows']} Quarantine={dq['quarantine_rows']}")
    print(f"Exposure=${k['total_exposure']:,.0f} Default={k['portfolio_default_rate_pct']:.2f}% Breaches={k['breach_count']} Watch={k['watch_count']}")
    print(f"Excel: {res['excel_path']}")


if __name__ == "__main__":
    main()
