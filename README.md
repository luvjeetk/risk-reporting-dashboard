# Credit Risk Reporting Dashboard

Consumer loan risk reporting workflow built with Alteryx Designer, Tableau Desktop, Excel, and Python.

## Dataset
- Source: Public Credit Risk Dataset (`data/raw/credit_risk_dataset_raw.csv`, 32,581 loans)
- Q1 slice (`data/raw/loans_portfolio_q1.csv`): 24,000 rows
- Full refresh (`data/new_period/loans_portfolio_q2_refresh.csv`): 32,581 rows
- Policy limits (`data/raw/segment_thresholds.csv`): 6 segments (`Debt Consolidation`, `Medical`, `Home Improvement`, `Personal`, `Education`, `Venture`)

## Workflow Summary
1. **Alteryx (`alteryx/Risk_Reporting_ETL_Workflow.yxmd`)**: Cleans text, checks missing rates/tenures and out-of-range ages/amounts, splits duplicate `loan_id` rows, joins policy thresholds, and writes `clean_loans.csv`, `segment_risk_summary.csv`, `vintage_trends.csv`, and `dq_quarantine.csv`.
2. **Tableau (`tableau/Risk_Reporting_Dashboard.twb`)**: Displays exposure by segment, cohort default rate trends, and threshold status with segment, grade, and cohort filters.
3. **Excel (`output/Risk_Reporting_Executive_Pack.xlsx`)**: Four-tab workbook (`Executive Summary`, `Segment Threshold Monitor`, `Vintage Default Trends`, `Data Quality Quarantine`).
4. **Python Mirror & Web View (`run_pipeline.py`, `app/server.py`)**: Runs the same ETL steps and serves an interactive local dashboard for period refreshes.

## Run
```powershell
pip install -r requirements.txt
python scripts/fetch_real_loan_data.py
python run_pipeline.py --dataset q1
pytest -v
uvicorn app.server:app --host 127.0.0.1 --port 8011
```

See [docs/REFRESH_RUNBOOK.md](docs/REFRESH_RUNBOOK.md) for monthly refresh instructions.
