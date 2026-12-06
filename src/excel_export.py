# Imports
from __future__ import annotations
from pathlib import Path
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd

# Colors and styles
NAVY = "041E42"
RED = "BF2155"
RED_BG = "FCE8EF"
AMBER = "D56B01"
AMBER_BG = "FFF3E6"
GREEN = "128842"
GREEN_BG = "E8F5ED"
SLATE_BG = "F4F6FA"
GRAY = "D9E1EC"

BORDER = Border(
    left=Side(style="thin", color=GRAY),
    right=Side(style="thin", color=GRAY),
    top=Side(style="thin", color=GRAY),
    bottom=Side(style="thin", color=GRAY),
)

HDR_FILL = PatternFill("solid", fgColor=NAVY)
ZEBRA = PatternFill("solid", fgColor=SLATE_BG)

HDR_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
SUB_FONT = Font(name="Calibri", size=10, italic=True, color="D9E6FA")
SEC_FONT = Font(name="Calibri", size=11, bold=True, color=NAVY)
BODY_FONT = Font(name="Calibri", size=10, color="1E293B")
BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="0F172A")

BADGES = {
    "BREACH": (PatternFill("solid", fgColor=RED_BG), Font(name="Calibri", size=10, bold=True, color=RED)),
    "WATCH": (PatternFill("solid", fgColor=AMBER_BG), Font(name="Calibri", size=10, bold=True, color=AMBER)),
    "NORMAL": (PatternFill("solid", fgColor=GREEN_BG), Font(name="Calibri", size=10, bold=True, color=GREEN)),
    "FAIL": (PatternFill("solid", fgColor=RED_BG), Font(name="Calibri", size=10, bold=True, color=RED)),
}


# Sheet helpers
def add_banner(ws, title: str, sub: str, cols: int) -> None:
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=cols)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=cols)
    c1 = ws.cell(row=1, column=1, value=title)
    c1.font = TITLE_FONT
    c1.fill = HDR_FILL
    c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    c2 = ws.cell(row=2, column=1, value=sub)
    c2.font = SUB_FONT
    c2.fill = HDR_FILL
    c2.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28
    ws.row_dimensions[2].height = 18


def fit_cols(ws, min_w: int = 12, max_w: int = 58) -> None:
    for col in ws.columns:
        ltr = get_column_letter(col[0].column)
        w = max((len(str(c.value or "")) for c in col if c.row > 2), default=0)
        ws.column_dimensions[ltr].width = max(min_w, min(max_w, w + 4))


def write_tbl(
    ws,
    start: int,
    headers: list[str],
    rows: list[list],
    fmts: dict[int, str] | None = None,
    badge_col: int | None = None,
    wrap_cols: set[int] | None = None,
) -> int:
    fmts = fmts or {}
    wrap_cols = wrap_cols or set()

    for ci, h in enumerate(headers, start=1):
        c = ws.cell(row=start, column=ci, value=h)
        c.font = HDR_FONT
        c.fill = HDR_FILL
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER
    ws.row_dimensions[start].height = 24

    for ro, vals in enumerate(rows, start=1):
        ri = start + ro
        alt = ro % 2 == 0
        for ci, val in enumerate(vals, start=1):
            c = ws.cell(row=ri, column=ci, value=val)
            c.font = BODY_FONT
            c.border = BORDER
            if alt:
                c.fill = ZEBRA
            if ci in fmts:
                c.number_format = fmts[ci]
                c.alignment = Alignment(horizontal="right", vertical="center")
            elif ci in wrap_cols:
                c.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
            else:
                c.alignment = Alignment(horizontal="left", vertical="center")

            if badge_col == ci and str(val) in BADGES:
                fill, font = BADGES[str(val)]
                c.fill = fill
                c.font = font
                c.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[ri].height = 20 if not wrap_cols else 36

    return start + len(rows) + 1


# Export workbook
def export_risk_pack(
    output_path: Path | str,
    metadata: dict,
    segment_summary: pd.DataFrame,
    vintage_trends: pd.DataFrame,
    quarantine: pd.DataFrame,
) -> Path:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    kpis = metadata["kpis"]
    dq = metadata["dq_summary"]
    lbl = metadata.get("dataset_label", "Q1")

    # Summary sheet
    ws1 = wb.active
    ws1.title = "Executive Summary"
    add_banner(ws1, f"Credit Risk Report - {lbl}", f"Run: {metadata['run_timestamp_utc']} | Source: {Path(metadata['loans_source']).name}", 7)

    ws1.cell(row=4, column=1, value="Portfolio KPIs").font = SEC_FONT
    kpi_rows = [
        ["Clean Loans", kpis["total_clean_loans"], "Raw Records", dq["raw_rows"]],
        ["Total Exposure ($)", kpis["total_exposure"], "Quarantined Records", dq["quarantine_rows"]],
        ["Default Rate (%)", kpis["portfolio_default_rate_pct"] / 100.0, "DQ Pass Rate (%)", dq["pass_rate_pct"] / 100.0],
        ["Avg Interest Rate (%)", kpis["portfolio_avg_int_rate"] / 100.0, "Row Conservation", "PASS" if dq["conservation_ok"] else "FAIL"],
        ["Avg DTI (%)", kpis["portfolio_avg_dti"] / 100.0, "Breach Segments", kpis["breach_count"]],
        ["Prior Default Share (%)", kpis["portfolio_prior_default_pct"] / 100.0, "Watch Segments", kpis["watch_count"]],
    ]
    for ro, row in enumerate(kpi_rows):
        r = 5 + ro
        for c, val in enumerate(row, start=1):
            cell = ws1.cell(row=r, column=c, value=val)
            cell.border = BORDER
            if c in (1, 3):
                cell.font = BOLD_FONT
                cell.fill = ZEBRA
            else:
                cell.font = BODY_FONT
                cell.alignment = Alignment(horizontal="right", vertical="center")
        if ro == 0:
            ws1.cell(row=r, column=2).number_format = "#,##0"
            ws1.cell(row=r, column=4).number_format = "#,##0"
        elif ro == 1:
            ws1.cell(row=r, column=2).number_format = "$#,##0"
            ws1.cell(row=r, column=4).number_format = "#,##0"
        elif ro in (2, 3):
            ws1.cell(row=r, column=2).number_format = "0.00%"
            if ro == 2:
                ws1.cell(row=r, column=4).number_format = "0.00%"
            else:
                cc = ws1.cell(row=r, column=4)
                cc.alignment = Alignment(horizontal="center", vertical="center")
                cc.fill, cc.font = BADGES["NORMAL" if dq["conservation_ok"] else "BREACH"]
        else:
            ws1.cell(row=r, column=2).number_format = "0.00%"
            ws1.cell(row=r, column=4).number_format = "#,##0"

    ws1.cell(row=13, column=1, value="Threshold Commentary").font = SEC_FONT
    c_hdr = ["Segment", "Status", "Risk Owner", "Exposure ($)", "Default %", "Breached / Watch", "Commentary"]
    c_rows = [
        [
            r["segment"], r["threshold_status"], r["risk_owner"],
            float(r["total_exposure"]), float(r["default_rate_pct"]) / 100.0,
            r["breached_metrics"] if r["breached_metrics"] != "None" else r["watch_metrics"],
            r["commentary"],
        ]
        for _, r in segment_summary.iterrows()
    ]
    write_tbl(ws1, 14, c_hdr, c_rows, {4: "$#,##0", 5: "0.00%"}, badge_col=2, wrap_cols={6, 7})
    ws1.column_dimensions["A"].width = 24
    ws1.column_dimensions["B"].width = 14
    ws1.column_dimensions["C"].width = 22
    ws1.column_dimensions["D"].width = 18
    ws1.column_dimensions["E"].width = 14
    ws1.column_dimensions["F"].width = 34
    ws1.column_dimensions["G"].width = 72

    # Threshold sheet
    ws2 = wb.create_sheet("Segment Threshold Monitor")
    add_banner(ws2, f"Segment Threshold Monitor - {lbl}", "Default rate and exposure share vs policy limits", 12)
    s_hdr = ["Segment", "Status", "Loans", "Exposure ($)", "Share %", "Max Share", "Default %", "Max Default", "Avg Rate", "Avg DTI", "Grade D-G %", "Prior Default %"]
    s_rows = [
        [
            r["segment"], r["threshold_status"], int(r["loan_count"]), float(r["total_exposure"]),
            float(r["exposure_share_pct"]) / 100.0, float(r["max_exposure_share_pct"]) / 100.0,
            float(r["default_rate_pct"]) / 100.0, float(r["max_default_rate_pct"]) / 100.0,
            float(r["avg_int_rate"]) / 100.0, float(r["avg_dti"]) / 100.0,
            float(r["high_risk_grade_pct"]) / 100.0, float(r["prior_default_pct"]) / 100.0,
        ]
        for _, r in segment_summary.iterrows()
    ]
    write_tbl(
        ws2, 4, s_hdr, s_rows,
        {3: "#,##0", 4: "$#,##0", 5: "0.00%", 6: "0.00%", 7: "0.00%", 8: "0.00%", 9: "0.00%", 10: "0.00%", 11: "0.00%", 12: "0.00%"},
        badge_col=2,
    )
    ws2.freeze_panes = "A5"
    fit_cols(ws2)

    # Trends sheet
    ws3 = wb.create_sheet("Vintage Default Trends")
    vints = sorted(vintage_trends["vintage_month"].unique().tolist())
    segs = sorted(vintage_trends["segment"].unique().tolist())
    add_banner(ws3, f"Vintage Default Trends - {lbl}", "Monthly cohort default rates and exposure", max(8, len(vints) + 1))

    ws3.cell(row=4, column=1, value="Default Rate Matrix (%)").font = SEC_FONT
    piv = vintage_trends.pivot(index="segment", columns="vintage_month", values="default_rate_pct").fillna(0.0)
    m_hdr = ["Segment"] + vints
    m_rows = [[s] + [float(piv.loc[s, v]) / 100.0 if s in piv.index and v in piv.columns else 0.0 for v in vints] for s in segs]
    nxt = write_tbl(ws3, 5, m_hdr, m_rows, {i + 2: "0.00%" for i in range(len(vints))})

    nxt += 1
    ws3.cell(row=nxt, column=1, value="Segment x Cohort Breakdown").font = SEC_FONT
    v_hdr = ["Cohort", "Segment", "Status", "Loans", "Exposure ($)", "Defaults", "Default %", "Avg Rate"]
    v_rows = [
        [r["vintage_month"], r["segment"], r["threshold_status"], int(r["loan_count"]), float(r["total_exposure"]), int(r["default_count"]), float(r["default_rate_pct"]) / 100.0, float(r["avg_int_rate"]) / 100.0]
        for _, r in vintage_trends.iterrows()
    ]
    write_tbl(ws3, nxt + 1, v_hdr, v_rows, {4: "#,##0", 5: "$#,##0", 6: "#,##0", 7: "0.00%", 8: "0.00%"}, badge_col=3)
    ws3.freeze_panes = "A6"
    fit_cols(ws3)

    # Quarantine sheet
    ws4 = wb.create_sheet("Data Quality Quarantine")
    add_banner(ws4, f"Data Quality Quarantine - {lbl}", f"Quarantined: {dq['quarantine_rows']} of {dq['raw_rows']} ({dq['quarantine_rate_pct']}%)", 12)
    q_cols = ["loan_id", "segment", "grade", "home_ownership", "person_age", "emp_length_yrs", "loan_amnt", "int_rate", "dti_pct", "annual_inc", "vintage_month", "dq_reason"]
    q_hdr = ["Loan ID", "Segment", "Grade", "Home", "Age", "Emp Yrs", "Loan Amnt", "Int Rate", "DTI %", "Annual Inc", "Cohort", "DQ Reason"]
    q_rows = [[None if pd.isna(r[c]) else r[c] for c in q_cols] for _, r in quarantine.head(1500).iterrows()]
    write_tbl(ws4, 4, q_hdr, q_rows, {5: "0", 6: "0.0", 7: "$#,##0", 8: "0.00", 9: "0.00", 10: "$#,##0"}, wrap_cols={12})
    ws4.freeze_panes = "A5"
    fit_cols(ws4, 10, 46)

    wb.save(out)
    return out
