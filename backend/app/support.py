"""Mentor-scoped support records. No external notifications or calendar integrations."""
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .auth import get_current_user, require_roles, log_audit
from .database import db_session
from .tools import get_attendance, get_academic_marks, calculate_attendance_recovery

router = APIRouter(prefix="/api/support")
faculty = Depends(require_roles("faculty"))
student = Depends(require_roles("student"))
admin = Depends(require_roles("admin"))
signed = Depends(get_current_user)


def initialize(conn):
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS mentors(
        student_id TEXT PRIMARY KEY REFERENCES students(id),
        mentor_id TEXT NOT NULL REFERENCES users(id));
    CREATE TABLE IF NOT EXISTS meetings(
        id TEXT PRIMARY KEY, mentor_id TEXT NOT NULL REFERENCES users(id),
        start INTEGER NOT NULL, student_id TEXT REFERENCES students(id), cancelled INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS checkpoints(
        id INTEGER PRIMARY KEY, plan_id TEXT REFERENCES interventions(id),
        recorded TEXT, attendance REAL, marks REAL, recommendation TEXT, mentor_id TEXT);
    CREATE TABLE IF NOT EXISTS practice(
        id TEXT PRIMARY KEY, student_id TEXT REFERENCES students(id),
        source TEXT, items TEXT, score INTEGER, created TEXT);
    """)


def mentor_ids(user, conn=None):
    if user["role"] != "faculty":
        return set()
    if conn is None:
        with db_session() as db:
            return mentor_ids(user, db)
    return {r[0] for r in conn.execute("""
        SELECT m.student_id FROM mentors m JOIN students s ON s.id=m.student_id
        JOIN users u ON m.mentor_id=u.id
        JOIN faculty_assignments a ON a.faculty_user_id=u.id AND a.section=s.section
        WHERE u.role='faculty' AND u.is_active=1 AND u.id=?""", (user["id"],))}


def require_mentor(user, sid, conn=None):
    if sid not in mentor_ids(user, conn):
        raise HTTPException(403, "Only the assigned mentor can access this record.")


class Assignment(BaseModel):
    mentor_id: Optional[str] = None


@router.get("/assignments")
def assignments(user=admin):
    with db_session() as db:
        return {"students": [dict(r) for r in db.execute(
            "SELECT s.id,s.name,s.section,m.mentor_id FROM students s LEFT JOIN mentors m ON s.id=m.student_id ORDER BY s.name")],
            "faculty": [dict(r) for r in db.execute(
            """SELECT u.id,u.full_name,a.section FROM users u JOIN faculty_assignments a
               ON u.id=a.faculty_user_id WHERE u.role='faculty' AND u.is_active=1""")]}


@router.put("/assignments/{sid}")
def assign(sid: str, body: Assignment, user=admin):
    with db_session() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM mentors WHERE student_id=?", (sid,))
        if body.mentor_id:
            if not db.execute("""SELECT 1 FROM users u JOIN faculty_assignments a ON a.faculty_user_id=u.id
                 JOIN students s ON s.section=a.section WHERE s.id=? AND u.id=? AND u.role='faculty' AND u.is_active=1""",
                 (sid, body.mentor_id)).fetchone():
                raise HTTPException(422, "Choose active faculty assigned to this section.")
            db.execute("INSERT INTO mentors VALUES(?,?)", (sid, body.mentor_id))
        db.execute("UPDATE meetings SET cancelled=1 WHERE student_id=? AND mentor_id IS NOT ? AND start>?",
                   (sid, body.mentor_id, int(datetime.now(timezone.utc).timestamp())))
    log_audit("mentor_assignment", user=user, target_type="student", target_id=sid, details=body.mentor_id or "Removed")
    return {"updated": True}


def history(user, sid, query=""):
    with db_session() as db:
        require_mentor(user, sid, db)
        rows = db.execute("""SELECT id,created_at,summary,faculty_notes,status,follow_up_date FROM interventions
                             WHERE student_id=? ORDER BY created_at DESC""", (sid,)).fetchall()
    terms = set(re.findall(r"\w+", query.lower()))
    ranked = []
    for row in rows:
        text = (row["faculty_notes"] or "") + " " + row["summary"]
        score = len(terms.intersection(re.findall(r"\w+", text.lower())))
        if not terms or score:
            ranked.append((score, dict(row)))
    return [r for _, r in sorted(ranked, key=lambda pair: -pair[0])[:10]]


@router.get("/history/{sid}")
def get_history(sid: str, q: str = "", user=faculty):
    return {"records": history(user, sid, q)}


def snapshot(sid):
    overall = get_attendance(sid)["overall"] or {}
    return overall.get("percentage"), get_academic_marks(sid).get("overall_percentage")


@router.get("/plans/{pid}")
def outcomes(pid: str, user=faculty):
    with db_session() as db:
        plan = db.execute("SELECT * FROM interventions WHERE id=?", (pid,)).fetchone()
        if not plan:
            raise HTTPException(404, "Plan unavailable.")
        require_mentor(user, plan["student_id"], db)
        report = json.loads(plan["report_json"])
        return {"baseline": {"attendance": report.get("overall_attendance"), "marks": report.get("overall_marks")},
                "reviews": [dict(r) for r in db.execute("SELECT * FROM checkpoints WHERE plan_id=? ORDER BY id DESC", (pid,))]}


@router.post("/plans/{pid}/review")
def review(pid: str, user=faculty):
    with db_session() as db:
        db.execute("BEGIN IMMEDIATE")
        plan = db.execute("SELECT * FROM interventions WHERE id=?", (pid,)).fetchone()
        if not plan:
            raise HTTPException(404, "Plan unavailable.")
        sid = plan["student_id"]
        require_mentor(user, sid, db)
        if plan["status"] != "In Progress":
            raise HTTPException(409, "Approve the plan before recording a review.")
        report = json.loads(plan["report_json"])
        last = db.execute("SELECT * FROM checkpoints WHERE plan_id=? ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
        att, marks = snapshot(sid)
        before = (last["attendance"], last["marks"]) if last else (report.get("overall_attendance"), report.get("overall_marks"))
        if None in (att, marks, *before):
            raise HTTPException(409, "Both attendance and assessment data are required.")
        da, dm = round(att-before[0], 2), round(marks-before[1], 2)
        target = report.get("attendance_target", 75)
        rec = calculate_attendance_recovery(sid, target)["overall"]
        subjects = get_academic_marks(sid)["subjects"]
        if not subjects or not get_attendance(sid)["overall"]["conducted_lectures"]:
            raise HTTPException(409, "Record attendance and marks before reviewing.")
        focus = min(subjects, key=lambda s:s["average_percentage"])["subject_name"]
        actions = []
        if att < target:
            actions.append(f"Attend the next {rec['lectures_needed']} classes to reach {target}%." if rec["attainable"]
                else f"Review attendance options with your mentor. The best attainable result is {rec['max_possible_percentage']}%.")
        elif da < 0:
            actions.append("Check next week's schedule together to prevent further attendance decline.")
        if dm <= 0 or marks < 55:
            actions.append(f"Review one difficult topic in {focus} and complete a practice exercise before the next check-in.")
        if not actions:
            actions.append("Maintain attendance and confirm progress with the next assessment.")
        days = 7 if da < 0 or dm < 0 or att < target or marks < 55 else 14
        now = datetime.now(timezone.utc)
        follow = (now + timedelta(days=days)).date().isoformat()
        note = f"Attendance {da:+.2f} pp, marks {dm:+.2f} pp. " + " ".join(actions)
        db.execute("INSERT INTO checkpoints(plan_id,recorded,attendance,marks,recommendation,mentor_id) VALUES(?,?,?,?,?,?)",
                   (pid, now.isoformat(), att, marks, note, user["id"]))
        report.setdefault("original_action_plan",report.get("action_plan",[]))
        report.setdefault("original_targets",report.get("measurable_targets",[]))
        report["measurable_targets"] = [f"Attendance goal: {target}% (now {att}%)." if rec["attainable"]
            else f"Attend all remaining classes and review options. Maximum: {rec['max_possible_percentage']}%.",
            f"Review {focus} by {follow}. Compare the next assessment against the current average of {marks}%."]
        report["action_plan"] = []
        report["action_plan"].append({"phase":"Progress review","owner":"Student and mentor","action":note})
        report.update(follow_up_date=follow, follow_up_window=f"{days} days")
        db.execute("UPDATE interventions SET report_json=?,updated_at=?,follow_up_date=? WHERE id=?",
                   (json.dumps(report), now.isoformat(), follow, pid))
    log_audit("progress_review", user=user, target_type="intervention", target_id=pid)
    return outcomes(pid, user)


class Slot(BaseModel):
    start: datetime


def validate_slot(start):
    if start.tzinfo is None or start <= datetime.now(timezone.utc) or start.second or start.microsecond:
        raise HTTPException(422, "Choose a future time with a time zone, in whole minutes.")
    return int(start.timestamp())


def conflict(db, start, mentor, sid=None, exclude=""):
    row = db.execute("""SELECT 1 FROM meetings WHERE cancelled=0 AND id<>? AND start<? AND start>?
        AND (mentor_id=? OR student_id=?)""", (exclude, start+1800, start-1800, mentor, sid)).fetchone()
    if row:
        raise HTTPException(409, "This 30-minute slot overlaps another meeting or availability slot.")
    if sid:
        ist = datetime.fromtimestamp(start, timezone(timedelta(hours=5, minutes=30)))
        if ist.hour == 23 and ist.minute > 30:
            raise HTTPException(409, "Choose a slot within one academic day.")
        for row in db.execute("""SELECT start_time,end_time FROM timetable t JOIN students s ON s.section=t.section
                WHERE s.id=? AND t.day_of_week=? AND t.is_cancelled=0""", (sid, ist.strftime("%A"))):
            def mins(t):
                return int(t[:2])*60+int(t[3:5])
            minute = ist.hour*60 + ist.minute
            if minute < mins(row[1]) and minute+30 > mins(row[0]):
                raise HTTPException(409, "This meeting overlaps a scheduled class.")


@router.get("/meetings")
def schedule(user=signed):
    with db_session() as db:
        if user["role"] == "faculty":
            mentor, sid = user["id"], None
        elif user["role"] == "student":
            sid = user["student_id"]
            if not sid:
                raise HTTPException(403, "No student profile.")
            row = db.execute("SELECT mentor_id FROM mentors WHERE student_id=?", (sid,)).fetchone()
            if not row or sid not in mentor_ids({"id":row[0],"role":"faculty"}, db):
                return {"mentor":None,"slots":[],"actions":[]}
            mentor = row[0]
        else:
            raise HTTPException(403, "Mentors and students only.")
        name = db.execute("SELECT full_name FROM users WHERE id=?", (mentor,)).fetchone()[0]
        slots = db.execute("""SELECT m.id,m.start,m.student_id,s.name FROM meetings m LEFT JOIN students s
           ON s.id=m.student_id WHERE m.mentor_id=? AND cancelled=0 AND start>?
           AND (? IS NULL OR m.student_id IS NULL OR m.student_id=?) ORDER BY m.start""",
           (mentor, int(datetime.now(timezone.utc).timestamp()),sid,sid)).fetchall()
        allowed = mentor_ids(user, db) if not sid else {sid}
        actions = []
        if sid:
            for plan in db.execute("SELECT report_json,follow_up_date FROM interventions WHERE student_id=? AND status='In Progress'", (sid,)):
                actions.append({"follow_up":plan["follow_up_date"],"steps":[a["action"] for a in json.loads(plan["report_json"]).get("action_plan",[]) if a["phase"] in ("Academic Support","Attendance Recovery","Progress review","Maintenance")]})
        return {"mentor": name, "slots":[dict(s) for s in slots if not s["student_id"] or s["student_id"] in allowed],"actions":actions}


@router.post("/meetings")
def publish(body: Slot, user=faculty):
    start = validate_slot(body.start)
    with db_session() as db:
        db.execute("BEGIN IMMEDIATE")
        if not mentor_ids(user, db):
            raise HTTPException(403, "No assigned mentees.")
        conflict(db,start,user["id"])
        key = uuid.uuid4().hex
        db.execute("INSERT INTO meetings(id,mentor_id,start) VALUES(?,?,?)", (key,user["id"],start))
    return {"id":key}


@router.post("/meetings/{key}/{action}")
def change_slot(key: str, action: str, user=signed):
    with db_session() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM meetings WHERE id=? AND cancelled=0 AND start>?",(key,int(datetime.now(timezone.utc).timestamp()))).fetchone()
        if not row:
            raise HTTPException(409,"That slot is no longer available.")
        sid = user.get("student_id")
        if user["role"] == "student" and sid:
            require_mentor({"role":"faculty","id":row["mentor_id"]},sid,db)
            if action == "book":
                if row["student_id"]:
                    raise HTTPException(409,"This slot is already taken.")
                conflict(db,row["start"],row["mentor_id"],sid,key)
                db.execute("UPDATE meetings SET student_id=? WHERE id=?", (sid,key))
                return {"booked":True}
            if action == "cancel" and row["student_id"] == sid:
                db.execute("UPDATE meetings SET student_id=NULL WHERE id=?", (key,))
                return {"cancelled":True}
        if user["role"] == "faculty" and row["mentor_id"] == user["id"] and action == "cancel":
            db.execute("UPDATE meetings SET cancelled=1 WHERE id=?", (key,))
            return {"cancelled":True}
        raise HTTPException(403,"This meeting action is unavailable.")

