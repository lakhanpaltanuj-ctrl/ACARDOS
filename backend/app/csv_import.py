"""
Validated two-step CSV import for attendance and examination records.
Always preview & validate before committing changes to SQLite.
"""
from __future__ import annotations

import csv
import io
from typing import Any, Dict, List, Tuple

from .database import db_session

ATTENDANCE_REQUIRED_COLS = [
    "student_id",
    "subject_code",
    "attended_lectures",
    "conducted_lectures",
]
ATTENDANCE_OPTIONAL_COLS = ["cancelled_lectures", "remaining_lectures"]

MARKS_REQUIRED_COLS = [
    "student_id",
    "subject_code",
    "exam_name",
    "score",
    "max_score",
    "exam_date",
]


def _load_valid_ids() -> Tuple[set[str], set[str]]:
    with db_session() as conn:
        students = {r["id"] for r in conn.execute("SELECT id FROM students").fetchall()}
        subjects = {r["code"] for r in conn.execute("SELECT code FROM subjects").fetchall()}
    return students, subjects


def preview_csv_import(record_type: str, csv_text: str) -> Dict[str, Any]:
    """Validate CSV rows and return structured preview + errors without modifying DB."""
    if record_type not in ("attendance", "marks"):
        raise ValueError("record_type must be 'attendance' or 'marks'.")
    if not csv_text or not csv_text.strip():
        raise ValueError("CSV content is empty.")

    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if not reader.fieldnames:
        raise ValueError("CSV file is missing a header row.")

    headers = [h.strip().lower() for h in reader.fieldnames if h]
    required = ATTENDANCE_REQUIRED_COLS if record_type == "attendance" else MARKS_REQUIRED_COLS
    missing = [c for c in required if c not in headers]
    if missing:
        raise ValueError(f"Missing required column(s): {', '.join(missing)}.")

    valid_students, valid_subjects = _load_valid_ids()
    valid_rows: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []

    for row_num, raw_row in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items()}
        row_errs: List[str] = []

        sid = row.get("student_id", "")
        sc = row.get("subject_code", "").upper()
        if sid not in valid_students:
            row_errs.append(f"Unknown student_id '{sid}'.")
        if sc not in valid_subjects:
            row_errs.append(f"Unknown subject_code '{sc}'.")

        if record_type == "attendance":
            try:
                att = int(row.get("attended_lectures", ""))
                cond = int(row.get("conducted_lectures", ""))
                canc = int(row["cancelled_lectures"]) if row.get("cancelled_lectures") not in (None, "") else 0
                rem = int(row["remaining_lectures"]) if row.get("remaining_lectures") not in (None, "") else 15
                if att < 0 or cond < 0 or canc < 0 or rem < 0:
                    row_errs.append("Lecture counts must be non-negative integers.")
                elif att > cond:
                    row_errs.append(f"attended_lectures ({att}) cannot exceed conducted_lectures ({cond}).")
                parsed = {
                    "row": row_num,
                    "student_id": sid,
                    "subject_code": sc,
                    "attended_lectures": att,
                    "conducted_lectures": cond,
                    "cancelled_lectures": canc,
                    "remaining_lectures": rem,
                }
            except ValueError:
                row_errs.append("Lecture counts must be valid integers.")
                parsed = {"row": row_num, "student_id": sid, "subject_code": sc}
        else:
            exam_name = row.get("exam_name", "")
            exam_date = row.get("exam_date", "")
            if not exam_name:
                row_errs.append("exam_name is required.")
            if not exam_date:
                row_errs.append("exam_date is required.")
            try:
                score = float(row.get("score", ""))
                max_score = float(row.get("max_score", ""))
                if score < 0 or max_score <= 0:
                    row_errs.append("score must be >= 0 and max_score must be > 0.")
                elif score > max_score:
                    row_errs.append(f"score ({score}) cannot exceed max_score ({max_score}).")
                parsed = {
                    "row": row_num,
                    "student_id": sid,
                    "subject_code": sc,
                    "exam_name": exam_name,
                    "score": score,
                    "max_score": max_score,
                    "exam_date": exam_date,
                }
            except ValueError:
                row_errs.append("score and max_score must be valid numbers.")
                parsed = {"row": row_num, "student_id": sid, "subject_code": sc, "exam_name": exam_name}

        if row_errs:
            errors.append({"row": row_num, "errors": row_errs, "raw": row})
        else:
            valid_rows.append(parsed)

    return {
        "record_type": record_type,
        "total_rows": len(valid_rows) + len(errors),
        "valid_count": len(valid_rows),
        "error_count": len(errors),
        "preview": valid_rows,
        "errors": errors,
        "can_import": len(valid_rows) > 0 and len(errors) == 0,
    }


def commit_csv_import(record_type: str, csv_text: str) -> Dict[str, Any]:
    """Re-validate CSV and transactionally upsert into SQLite."""
    check = preview_csv_import(record_type, csv_text)
    if check["error_count"] > 0:
        raise ValueError(
            f"Cannot import CSV with {check['error_count']} validation error(s). Please fix rows and preview again."
        )
    if check["valid_count"] == 0:
        raise ValueError("No valid rows found to import.")

    imported = 0
    with db_session() as conn:
        if record_type == "attendance":
            for r in check["preview"]:
                conn.execute(
                    """
                    INSERT INTO attendance (student_id, subject_code, attended_lectures, conducted_lectures, cancelled_lectures, remaining_lectures)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(student_id, subject_code) DO UPDATE SET
                        attended_lectures = excluded.attended_lectures,
                        conducted_lectures = excluded.conducted_lectures,
                        cancelled_lectures = excluded.cancelled_lectures,
                        remaining_lectures = excluded.remaining_lectures
                    """,
                    (
                        r["student_id"],
                        r["subject_code"],
                        r["attended_lectures"],
                        r["conducted_lectures"],
                        r["cancelled_lectures"],
                        r["remaining_lectures"],
                    ),
                )
                imported += 1
        else:
            exam_order_map = {"Quiz 1": 1, "Mid-Sem": 2, "Quiz 2": 3}
            for r in check["preview"]:
                order = exam_order_map.get(r["exam_name"], 4)
                existing = conn.execute(
                    "SELECT id FROM marks WHERE student_id = ? AND subject_code = ? AND exam_name = ?",
                    (r["student_id"], r["subject_code"], r["exam_name"]),
                ).fetchone()
                if existing:
                    conn.execute(
                        "UPDATE marks SET score = ?, max_score = ?, exam_date = ?, exam_order = ? WHERE id = ?",
                        (r["score"], r["max_score"], r["exam_date"], order, existing["id"]),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO marks (student_id, subject_code, exam_name, exam_order, score, max_score, exam_date)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            r["student_id"],
                            r["subject_code"],
                            r["exam_name"],
                            order,
                            r["score"],
                            r["max_score"],
                            r["exam_date"],
                        ),
                    )
                imported += 1

    return {
        "record_type": record_type,
        "imported_count": imported,
        "status": "committed",
    }
