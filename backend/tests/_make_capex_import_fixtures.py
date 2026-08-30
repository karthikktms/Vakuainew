"""Builds xlsx fixtures for the CapEx WBS bulk-import UI test."""
import io
import sys

sys.path.insert(0, "/app/backend")
from openpyxl import load_workbook  # noqa: E402
from epbcs_upload import build_capex_wbs_template  # noqa: E402

MONTHS = [f"2027-{m:02d}" for m in range(1, 13)] + [f"2028-{m:02d}" for m in range(1, 13)]


def fill(rows, path):
    wb = build_capex_wbs_template(MONTHS)
    buf = io.BytesIO()
    wb.save(buf)
    wb2 = load_workbook(io.BytesIO(buf.getvalue()))
    ws = wb2.worksheets[0]
    hdr = [str(c.value or "").strip() for c in ws[1]]
    idx = {h: i + 1 for i, h in enumerate(hdr)}
    for c in range(1, ws.max_column + 1):
        ws.cell(row=2, column=c).value = None
    for r, data in enumerate(rows, 2):
        for k, v in data.items():
            ws.cell(row=r, column=idx[k], value=v)
    wb2.save(path)
    print("wrote", path)


BASE = {"Entity": "E100", "Division": "D30", "Cost Centre": "CC100", "Scenario": "BUD",
        "Version": "V1", "Asset Category": "FURN", "Currency": "USD"}

fill([
    {**BASE, "Project Name": "QA_UI Bulk Project", "Task Name": "QA_UI Task 1",
     "Start Date (YYYY-MM-DD)": "2027-02-01", "End Date (YYYY-MM-DD)": "2027-04-30",
     "Spread Method (even/manual)": "even", "Total Budget": 90000},
    {**BASE, "Project Name": "QA_UI Bulk Project", "Task Name": "QA_UI Task 2",
     "Start Date (YYYY-MM-DD)": "2027-02-01", "End Date (YYYY-MM-DD)": "2027-04-30",
     "Spread Method (even/manual)": "manual", "2027-02": 1000, "2027-03": 2000},
], "/tmp/qa_capex_good.xlsx")

fill([
    {**BASE, "Cost Centre": "CCXXX", "Project Name": "QA_UI Bad Project",
     "Task Name": "QA_UI Bad Task", "Start Date (YYYY-MM-DD)": "2027-03-01",
     "End Date (YYYY-MM-DD)": "2027-05-31", "Spread Method (even/manual)": "even",
     "Total Budget": 30000},
    {**BASE, "Project Name": "QA_UI Mixed Good", "Task Name": "QA_UI Good Task",
     "Start Date (YYYY-MM-DD)": "2027-03-01", "End Date (YYYY-MM-DD)": "2027-05-31",
     "Spread Method (even/manual)": "even", "Total Budget": 30000},
], "/tmp/qa_capex_mixed.xlsx")
