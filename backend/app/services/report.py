import csv
import io
import re

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font

_NUMLIKE = re.compile(r"^[+-]?\d+(\.\d+)?$")


def safe_cell(v):
    """Neutralise spreadsheet formula injection (=, +, -, @, tab, CR) without touching plain numbers."""
    if isinstance(v, str) and v and v[0] in "=+-@\t\r" and not _NUMLIKE.match(v.strip()):
        return "'" + v
    return v


def _exception_rows(exceptions):
    for ex in exceptions:
        base = [ex["id"], ex["type"], ex["severity"], ex["key"], ex["referenceRow"], ex["inputRow"]]
        if ex["failures"]:
            for f in ex["failures"]:
                yield base + [f["operator"], f["referenceField"], f["inputField"], f["referenceValue"],
                              f["inputValue"], f["detail"]]
        else:
            yield base + [None, None, None, None, None, ex["message"]]


EXC_HEAD = ["ExceptionId", "Type", "Severity", "Key", "ReferenceRow", "InputRow", "Operator", "ReferenceField",
            "InputField", "ReferenceValue", "InputValue", "Detail"]


def build_xlsx(run: dict, results: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    meta = {"Run": run["id"], "Rule": f"{run['ruleName']} v{run['ruleVersion']}",
            "Reference file": run["referenceFile"]["name"], "Reference checksum": run["referenceFile"]["checksum"],
            "Input file": run["inputFile"]["name"], "Input checksum": run["inputFile"]["checksum"],
            "Engine version": run["engineVersion"], "Completed": run.get("completedAt")}
    for k, v in {**meta, **(run.get("summary") or {})}.items():
        ws.append([safe_cell(str(k)), safe_cell(v if not isinstance(v, str) else v)])
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 50

    def sheet(name, head, rows):
        s = wb.create_sheet(name)
        s.append(head)
        for c in s[1]:
            c.font = Font(bold=True)
        for r in rows:
            s.append([safe_cell(x) if isinstance(x, str) else x for x in r])
        for i, h in enumerate(head, 1):
            s.column_dimensions[s.cell(1, i).column_letter].width = max(14, len(h) + 4)

    sheet("Exceptions", EXC_HEAD, _exception_rows(results["exceptions"]))
    sheet("Anomalies", ["Id", "Type", "Field", "Score", "Reason", "Status"],
          [[a["id"], a["type"], a["field"], a["score"], a["reason"], a["reviewStatus"]] for a in results["anomalies"]])
    sheet("Corrections", ["Id", "InputRow", "Field", "Original", "Proposed", "Final", "Status", "Reviewer", "ReviewedAt"],
          [[c["id"], c["rowNumber"], c["inputField"], c["originalValue"], c["proposedValue"], c["finalValue"],
            c["status"], c["reviewer"], c["reviewedAt"]] for c in results["corrections"]])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_csv(results: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(EXC_HEAD)
    for row in _exception_rows(results["exceptions"]):
        w.writerow([safe_cell(x) if isinstance(x, str) else x for x in row])
    return buf.getvalue().encode("utf-8-sig")


def build_corrected_copy(df: pd.DataFrame, corrections: list[dict], ext: str) -> tuple[bytes, str, str]:
    """Applies APPROVED corrections to a copy. The uploaded original is never modified."""
    out = df.copy()
    for c in corrections:
        if c["status"] in ("approved", "edited") and c["rowNumber"]:
            out.at[c["rowNumber"] - 2, c["inputField"]] = c["finalValue"]
    out = out.apply(lambda col: col.map(safe_cell))
    if ext == ".csv":
        return out.to_csv(index=False).encode("utf-8-sig"), "text/csv", ".csv"
    buf = io.BytesIO()
    out.to_excel(buf, index=False)
    return buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"
