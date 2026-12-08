import csv
import io
import json
import zipfile

from fastapi.responses import Response


def spreadsheet_value(value):
    if isinstance(value, (list, dict)):
        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


HANDOFF_COLUMNS = ("case_id", "action", "station", "model_cause", "confidence", "base", "crease_no",
                   "patch_stock", "patch_length_mm", "retest")
REVIEW_COLUMNS = ("case_id", "action", "model_cause", "confidence", "base", "crease_no",
                  "review_day", "fields_to_measure")
REMEASURE_COLUMNS = ("case_id", "action", "fields_to_measure", "measurement_seconds", "base", "crease_no")


def handoff_rows(items):
    """Only cameras that can start work at a named station today."""
    return [{key: row.get(key) for key in HANDOFF_COLUMNS}
            for row in items if row.get("queue") == "handoff"]


def review_rows(items):
    """Manual review keeps every camera off the handoff sheet, one row each."""
    return [{key: row.get(key) for key in REVIEW_COLUMNS}
            for row in items if row.get("queue") == "manual_review"]


def remeasure_rows(items):
    return [{key: row.get(key) for key in REMEASURE_COLUMNS}
            for row in items if row.get("queue") == "remeasure"]


def sheet_bytes(rows, columns):
    keys = list(columns)
    keys.extend(sorted({key for row in rows for key in row if key not in keys}))
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=keys, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: spreadsheet_value(row.get(key)) for key in keys})
    return stream.getvalue().encode("utf-8-sig")


def plan_archive(result, filename, sheet="handoff"):
    """Three sheets in one file: direct-start handoff, manual review and
    remeasurement are kept apart so nobody works from the wrong list.
    `sheet=all` bundles them; any single sheet name returns just that CSV."""
    sheets = {
        "handoff.csv": handoff_rows(result["items"]),
        "manual_review.csv": review_rows(result["items"]),
        "remeasure.csv": remeasure_rows(result["items"]),
    }
    columns = {"handoff.csv": HANDOFF_COLUMNS, "manual_review.csv": REVIEW_COLUMNS,
               "remeasure.csv": REMEASURE_COLUMNS}
    if sheet != "all":
        name = f"{sheet}.csv"
        return Response(sheet_bytes(sheets[name], columns[name]), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, rows in sheets.items():
            archive.writestr(name, sheet_bytes(rows, columns[name]))
        archive.writestr("metrics.json", json.dumps(result["metrics"], ensure_ascii=False, indent=1,
                                                    sort_keys=True))
    return Response(stream.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
