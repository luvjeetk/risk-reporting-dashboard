# Report Refresh Guide

## Option 1: Alteryx Designer & Tableau Desktop
1. Open `alteryx/Risk_Reporting_ETL_Workflow.yxmd` in Alteryx Designer.
2. Update the Input Loans tool path to the new CSV in `data/new_period/`.
3. Run the workflow (`Ctrl+R`) and verify `clean_loans.csv`, `segment_risk_summary.csv`, `vintage_trends.csv`, and `dq_quarantine.csv` in `data/processed/`.
4. Open `tableau/Risk_Reporting_Dashboard.twb` in Tableau Desktop and refresh the data sources (`Data -> Refresh All Extracts`).
5. Review segments marked `BREACH` or `WATCH` and update commentary notes if needed.

## Option 2: Python CLI & Excel Pack
1. Place the new CSV in `data/new_period/` (or pass `--input <path>`).
2. Run:
   ```powershell
   python run_pipeline.py --dataset q2
   ```
3. Check the console counts (`Raw = Clean + Quarantine`) and open `output/Risk_Reporting_Executive_Pack.xlsx`.
4. To view the web dashboard, run `uvicorn app.server:app --host 127.0.0.1 --port 8011`.
