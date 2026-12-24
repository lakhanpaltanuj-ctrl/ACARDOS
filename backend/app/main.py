from __future__ import annotations

from contextlib import aclosing
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

from .agents import run_copilot_query, async_stream_copilot_query
from .auth import (
    assert_can_access_student,
    authenticate_user,
    create_session,
    get_assigned_sections,
    get_current_user,
    hash_password,
    log_audit,
    require_roles,
    revoke_session,
)
import os
from .config import (
    ALLOWED_UPLOAD_EXTENSIONS,
    CORS_ORIGINS,
    MAX_UPLOAD_SIZE_BYTES,
    OLLAMA_EMBED_MODEL,
    OLLAMA_LLM_MODEL,
    OLLAMA_FAST_MODEL,
)
from .csv_import import commit_csv_import, preview_csv_import
from .database import db_session
from .rag import check_ollama_models, rag_service
from .seed import seed_database
from .tools import (
    calculate_academic_risk,
    calculate_attendance_recovery,
    calculate_period_absence_allowance,
    calculate_safe_absences,
    format_intervention_report_markdown,
    generate_intervention_report,
    generate_weekly_plan,
    get_academic_marks,
    get_attendance,
    get_scheduled_sessions_in_range,
    get_student_profile,
    get_timetable,
    optimize_weekly_schedule,
    retrieve_policy,
    simulate_leave,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    passwords = [os.environ.get("ACADOS_"+role+"_PASSWORD","") for role in ("STUDENT","FACULTY","ADMIN")]
    if len(set(passwords)) != 3 or min(map(len,passwords)) < 20 or any(len(v.encode())>72 for v in passwords):
        raise RuntimeError("Set three distinct deployment secrets (20 characters minimum, 72 bytes maximum)")
    seed_database()
    rag_status = rag_service.initialize(index_existing=True)
    logger.info("RAG init status: %s", rag_status)
    yield


app = FastAPI(
    title="AcadOS API",
    description="Secure Agentic AI Academic Copilot & Early Intervention Backend",
    version="2.0.0",
    lifespan=lifespan,
)

from . import support, learning
app.include_router(support.router)
app.include_router(learning.router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------

class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=1, max_length=200)


class LeaveSimulationRequest(BaseModel):
    student_id: Optional[str] = None
    leave_days: List[str] = Field(default_factory=list)
    additional_missed_by_subject: Dict[str, int] = Field(default_factory=dict)
    threshold: float = Field(default=75.0, ge=10.0, le=100.0)
    strictly_above: bool = False
    safety_buffer: float = Field(default=0.0, ge=0.0, le=20.0)


class OptimizeWeekRequest(BaseModel):
    student_id: Optional[str] = None
    preferred_days_off: List[str] = Field(default_factory=list)
    prioritized_subjects: List[str] = Field(default_factory=list)
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    threshold: float = Field(default=75.0, ge=10.0, le=100.0)
    strictly_above: bool = False
    safety_buffer: float = Field(default=0.0, ge=0.0, le=20.0)


class AgentChatRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1500)
    student_id: Optional[str] = None
    threshold: float = Field(default=75.0, ge=10.0, le=100.0)
    strictly_above: bool = False
    safety_buffer: float = Field(default=0.0, ge=0.0, le=20.0)


class InterventionGenerateRequest(BaseModel):
    student_id: str
    threshold: float = Field(default=75.0, ge=10.0, le=100.0)


class InterventionUpdateRequest(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(Pending Review|In Progress|Resolved)$")
    summary: Optional[str] = None
    faculty_notes: Optional[str] = None
    follow_up_date: Optional[str] = None
    measurable_targets: Optional[List[str]] = None


class AcademicReviewRequest(BaseModel):
    threshold: float = Field(default=75.0, ge=10.0, le=100.0)
    include_moderate: bool = True


class CsvImportRequest(BaseModel):
    record_type: str = Field(..., pattern="^(attendance|marks)$")
    csv_text: str = Field(..., min_length=5)


class AdminCreateUserRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=8, max_length=200)
    full_name: str = Field(..., min_length=2, max_length=120)
    role: str = Field(..., pattern="^(student|faculty|admin)$")
    student_id: Optional[str] = None


class AdminUpdateUserRequest(BaseModel):
    role: Optional[str] = Field(default=None, pattern="^(student|faculty|admin)$")
    is_active: Optional[bool] = None
    full_name: Optional[str] = None


class AdminAssignmentRequest(BaseModel):
    faculty_user_id: str
    section: str = Field(..., pattern="^[A-Z]$")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _resolve_target_student(user: Dict[str, Any], requested_id: Optional[str]) -> str:
    if user["role"] == "student":
        own_id = user.get("student_id")
        if not own_id:
            raise HTTPException(status_code=403, detail="Student account is not linked to a student record.")
        if requested_id and requested_id != own_id:
            log_audit(
                "access_denied",
                user=user,
                target_type="student",
                target_id=requested_id,
                details="Student attempted to override student_id.",
            )
            raise HTTPException(status_code=403, detail="Students can only access their own records.")
        return own_id
    if not requested_id:
        raise HTTPException(status_code=400, detail="student_id is required.")
    return assert_can_access_student(user, requested_id)


def _allowed_sections(user: Dict[str, Any]) -> List[str]:
    if user["role"] == "admin":
        return ["A", "B"]
    return list(user.get("assigned_sections", []))


# ---------------------------------------------------------------------------
# Public Health & Auth Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health_check():
    ollama = check_ollama_models()
    return {
        "status": "ok",
        "demo_id": os.getenv("ACADOS_DEMO_ID"),
        "ollama": ollama,
        "llm_model": OLLAMA_LLM_MODEL,
        "fast_llm_model": OLLAMA_FAST_MODEL,
        "embedding_model": OLLAMA_EMBED_MODEL,
        "rag": rag_service.status,
    }


@app.post("/api/auth/login")
def login(payload: LoginRequest, response: Response):
    user = authenticate_user(payload.email, payload.password)
    if not user:
        log_audit("login_failed", details=f"Failed login attempt for {payload.email.strip().lower()}")
        raise HTTPException(status_code=401, detail="Invalid institutional email or password.")
    create_session(user["id"], response)
    log_audit("login_success", user=user, target_type="session", target_id=user["id"])
    return {"user": user}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    try:
        user = get_current_user(request)
        log_audit("logout", user=user, target_type="session", target_id=user["id"])
    except HTTPException:
        pass
    revoke_session(request, response)
    return {"logged_out": True}


@app.get("/api/auth/me")
def me(current_user: Dict[str, Any] = Depends(get_current_user)):
    return {"user": current_user}


# ---------------------------------------------------------------------------
# Student & Authorized Record Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/students")
def list_students(
    search: Optional[str] = None,
    section: Optional[str] = None,
    risk_level: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(require_roles("faculty", "admin")),
):
    allowed = _allowed_sections(current_user)
    if not allowed:
        return {"students": [], "total": 0}

    placeholders = ",".join("?" for _ in allowed)
    with db_session() as conn:
        rows = conn.execute(
            f"""
            SELECT id, name, email, department, semester, section, advisor, avatar_initials, cgpa
            FROM students
            WHERE section IN ({placeholders})
            ORDER BY id
            """,
            tuple(allowed),
        ).fetchall()

    mentees = support.mentor_ids(current_user)
    results = []
    q = (search or "").strip().lower()
    for r in rows:
        item = dict(r)
        if section and section != "all" and item["section"] != section:
            continue
        if q and q not in item["name"].lower() and q not in item["id"].lower() and q not in item["advisor"].lower():
            continue
        att = get_attendance(item["id"])
        marks = get_academic_marks(item["id"])
        item["overall_attendance"] = att["overall"]["percentage"] if att.get("overall") else 0.0
        item["overall_marks"] = marks.get("overall_percentage", 0.0)
        if item["id"] in mentees:
            risk = calculate_academic_risk(item["id"])
            item["risk_score"] = risk["risk_score"]
            item["risk_level"] = risk["risk_level"]
            item["subjects_below_75"] = len(risk.get("subjects_below_threshold", []))
        if risk_level and risk_level != "all" and item.get("risk_level") != risk_level:
            continue
        results.append(item)

    return {"students": results, "total": len(results)}


@app.get("/api/students/{student_id}/dashboard")
def student_dashboard(
    student_id: str,
    threshold: float = 75.0,
    strictly_above: bool = False,
    safety_buffer: float = 0.0,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    sid = assert_can_access_student(current_user, student_id)
    profile = get_student_profile(sid)
    if "error" in profile:
        raise HTTPException(status_code=404, detail=profile["error"])

    attendance = get_attendance(sid)
    timetable = get_timetable(sid)
    marks = get_academic_marks(sid)
    safe_absences = calculate_safe_absences(sid, threshold, strictly_above, safety_buffer)
    recovery = calculate_attendance_recovery(sid, threshold, strictly_above, safety_buffer)
    weekly_plan = generate_weekly_plan(sid, threshold, strictly_above, safety_buffer)
    risk = calculate_academic_risk(sid, threshold) if sid in support.mentor_ids(current_user) else None

    interventions_out = []
    if risk is not None:
        with db_session() as conn:
            interventions = conn.execute(
                "SELECT id, created_at, risk_level, risk_score, summary, report_json, status FROM interventions WHERE student_id = ? ORDER BY created_at DESC LIMIT 5",
                (sid,),
            ).fetchall()
        interventions_out = [{**dict(i), "report": json.loads(i["report_json"])} for i in interventions]

    return {
        "profile": profile,
        "attendance": attendance,
        "timetable": timetable,
        "marks": marks,
        "safe_absences": safe_absences,
        "recovery": recovery,
        "weekly_plan": weekly_plan,
        **({"risk": risk} if risk is not None else {}),
        "interventions": interventions_out,
    }


@app.get("/api/students/{student_id}/planner")
def api_attendance_planner(
    student_id: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    threshold: float = 75.0,
    strictly_above: bool = False,
    safety_buffer: float = 0.0,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    sid = assert_can_access_student(current_user, student_id)
    return {
        "safe_absences": calculate_safe_absences(sid, threshold, strictly_above, safety_buffer),
        "period_allowance": calculate_period_absence_allowance(
            sid,
            start_date=start_date,
            end_date=end_date,
            threshold=threshold,
            strictly_above=strictly_above,
            safety_buffer=safety_buffer,
        ),
        "schedule_range": get_scheduled_sessions_in_range(sid, start_date, end_date),
        "recovery": calculate_attendance_recovery(sid, threshold, strictly_above, safety_buffer),
        "weekly_plan": generate_weekly_plan(sid, threshold, strictly_above, safety_buffer),
    }


@app.post("/api/attendance/simulate-leave")
def api_simulate_leave(
    payload: LeaveSimulationRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    sid = _resolve_target_student(current_user, payload.student_id)
    return simulate_leave(
        student_id=sid,
        leave_days=payload.leave_days,
        additional_missed_by_subject=payload.additional_missed_by_subject,
        threshold=payload.threshold,
        strictly_above=payload.strictly_above,
        safety_buffer=payload.safety_buffer,
    )


@app.post("/api/attendance/optimize-week")
def api_optimize_week(
    payload: OptimizeWeekRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    sid = _resolve_target_student(current_user, payload.student_id)
    days_text = ", ".join(payload.preferred_days_off) if payload.preferred_days_off else "none"
    prio_text = ", ".join(payload.prioritized_subjects) if payload.prioritized_subjects else "none"
    query = (
        f"Optimize my attendance schedule for {payload.start_date or 'this week'} to {payload.end_date or 'end of week'}. "
        f"Preferred days off: {days_text}. Prioritized subjects: {prio_text}. "
        f"Keep attendance {'strictly above' if payload.strictly_above else 'at least'} {payload.threshold}% "
        f"with a {payload.safety_buffer}% safety buffer."
    )
    agent_res = run_copilot_query(
        query=query,
        student_id=sid,
        role=current_user["role"],
        threshold=payload.threshold,
        strictly_above=payload.strictly_above,
        safety_buffer=payload.safety_buffer,
        preferred_days_off=payload.preferred_days_off,
        prioritized_subjects=payload.prioritized_subjects,
        start_date=payload.start_date,
        end_date=payload.end_date,
        user_context=current_user,
    )
    opt = agent_res.get("tool_outputs", {}).get("optimize_weekly_schedule")
    if not opt:
        opt = optimize_weekly_schedule(
            student_id=sid,
            preferred_days_off=payload.preferred_days_off,
            prioritized_subjects=payload.prioritized_subjects,
            start_date=payload.start_date,
            end_date=payload.end_date,
            threshold=payload.threshold,
            strictly_above=payload.strictly_above,
            safety_buffer=payload.safety_buffer,
        )
    return {
        "optimization": opt,
        "agent_answer": agent_res["answer"],
        "events": agent_res["events"],
        "llm_used": agent_res["llm_used"],
    }


# ---------------------------------------------------------------------------
# Faculty & Intervention Endpoints (Scoped to Assigned Sections)
# ---------------------------------------------------------------------------

@app.get("/api/faculty/overview")
def faculty_overview(current_user: Dict[str, Any] = Depends(require_roles("faculty"))):
    allowed = sorted(support.mentor_ids(current_user))
    all_students = [r for r in list_students(current_user=current_user)["students"] if r["id"] in allowed and "risk_score" in r]
    total = len(all_students)
    high_support = [s for s in all_students if s["risk_level"] == "High Support Needed"]
    moderate_support = [s for s in all_students if s["risk_level"] == "Moderate Support"]
    avg_att = round(sum(s["overall_attendance"] for s in all_students) / total, 1) if total else 0.0
    avg_marks = round(sum(s["overall_marks"] for s in all_students) / total, 1) if total else 0.0

    if not allowed:
        return {
            "metrics": {
                "total_students": 0, "high_support_count": 0, "moderate_support_count": 0,
                "on_track_count": 0, "average_attendance": 0.0, "average_marks": 0.0,
            },
            "attendance_trends": [], "subject_analytics": [], "priority_students": [],
            "recent_interventions": [], "assigned_sections": [],
        }

    placeholders = ",".join("?" for _ in allowed)
    with db_session() as conn:
        trend_rows = conn.execute(
            f"""
            SELECT t.week_label, t.week_order,
                   ROUND(AVG(t.overall_percentage), 1) AS overall_avg
            FROM attendance_trends t
            JOIN students st ON st.id = t.student_id
            WHERE st.id IN ({placeholders})
            GROUP BY t.week_order, t.week_label
            ORDER BY t.week_order
            """,
            tuple(allowed),
        ).fetchall()

        subj_rows = conn.execute(
            f"""
            SELECT s.code, s.name, s.color, s.faculty_name,
                   ROUND(AVG(CAST(a.attended_lectures AS FLOAT) / NULLIF(a.conducted_lectures, 0) * 100.0), 1) AS avg_attendance,
                   (SELECT ROUND(AVG(m.score / NULLIF(m.max_score, 0) * 100.0), 1)
                    FROM marks m JOIN students st2 ON st2.id = m.student_id
                    WHERE m.subject_code = s.code AND st2.id IN ({placeholders})) AS avg_marks
            FROM subjects s
            LEFT JOIN attendance a ON a.subject_code = s.code
            LEFT JOIN students st ON st.id = a.student_id
            WHERE st.id IN ({placeholders})
            GROUP BY s.code
            ORDER BY s.code
            """,
            tuple(allowed) + tuple(allowed),
        ).fetchall()

        recent_interventions = conn.execute(
            f"""
            SELECT i.id, i.student_id, st.name AS student_name, i.created_at, i.updated_at,
                   i.risk_level, i.risk_score, i.summary, i.status, i.follow_up_date,
                   i.approved_by, i.approved_at, i.faculty_notes, i.report_json
            FROM interventions i
            JOIN students st ON st.id = i.student_id
            WHERE st.id IN ({placeholders})
            ORDER BY i.created_at DESC
            """,
            tuple(allowed),
        ).fetchall()

    return {
        "assigned_sections": _allowed_sections(current_user),
        "metrics": {
            "total_students": total,
            "high_support_count": len(high_support),
            "moderate_support_count": len(moderate_support),
            "on_track_count": total - len(high_support) - len(moderate_support),
            "average_attendance": avg_att,
            "average_marks": avg_marks,
        },
        "attendance_trends": [dict(r) for r in trend_rows],
        "subject_analytics": [dict(r) for r in subj_rows],
        "priority_students": sorted(all_students, key=lambda x: -x["risk_score"])[:6],
        "recent_interventions": [{**dict(r), "report": json.loads(r["report_json"])} for r in recent_interventions],
    }


@app.post("/api/interventions/generate")
def api_generate_intervention(
    payload: InterventionGenerateRequest,
    current_user: Dict[str, Any] = Depends(require_roles("faculty")),
):
    sid = assert_can_access_student(current_user, payload.student_id)
    support.require_mentor(current_user, sid)
    prior = support.history(current_user, sid)[:3]
    profile = get_student_profile(sid)
    agent_res = run_copilot_query(
        query=f"Generate a supportive academic intervention report and cite relevant attendance and academic support policies for {profile['name']}.",
        student_id=sid,
        role=current_user["role"],
        threshold=payload.threshold,
        user_context=current_user,
    )
    report = generate_intervention_report(
        student_id=sid,
        threshold=payload.threshold,
        prior_records=prior,
        citations=agent_res.get("citations", []),
        save=True,
    )
    log_audit(
        "intervention_created",
        user=current_user,
        target_type="intervention",
        target_id=report["id"],
        details=f"Drafted Pending Review plan for {sid}.",
    )
    return {"report": report, "events": agent_res["events"], "citations": agent_res.get("citations", [])}


@app.get("/api/interventions")
def list_interventions(
    status: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(require_roles("faculty")),
):
    allowed = sorted(support.mentor_ids(current_user))
    if not allowed:
        return {"interventions": []}
    placeholders = ",".join("?" for _ in allowed)
    params: List[Any] = list(allowed)
    status_clause = ""
    if status and status != "all":
        status_clause = "AND i.status = ?"
        params.append(status)

    with db_session() as conn:
        rows = conn.execute(
            f"""
            SELECT i.id, i.student_id, st.name AS student_name, i.created_at, i.updated_at,
                   i.risk_level, i.risk_score, i.summary, i.status, i.follow_up_date,
                   i.approved_by, i.approved_at, i.faculty_notes, i.report_json
            FROM interventions i
            JOIN students st ON st.id = i.student_id
            WHERE st.id IN ({placeholders}) {status_clause}
            ORDER BY i.created_at DESC
            """,
            tuple(params),
        ).fetchall()
    return {"interventions": [{**dict(r), "report": json.loads(r["report_json"])} for r in rows]}


@app.patch("/api/interventions/{intervention_id}")
def update_intervention(
    intervention_id: str,
    payload: InterventionUpdateRequest,
    current_user: Dict[str, Any] = Depends(require_roles("faculty")),
):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM interventions WHERE id = ?", (intervention_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Intervention report not found.")
        # Verify faculty owns this student's section
        support.require_mentor(current_user, row["student_id"])

        report = json.loads(row["report_json"])
        now_iso = datetime.now(timezone.utc).isoformat()
        new_status = payload.status or row["status"]
        new_summary = payload.summary if payload.summary is not None else row["summary"]
        new_notes = payload.faculty_notes if payload.faculty_notes is not None else (row["faculty_notes"] or "")
        new_follow_up = payload.follow_up_date if payload.follow_up_date is not None else row["follow_up_date"]
        approved_by = row["approved_by"]
        approved_at = row["approved_at"]

        if payload.status == "In Progress" and not approved_at:
            approved_by = current_user["full_name"]
            approved_at = now_iso

        if payload.measurable_targets is not None:
            report["measurable_targets"] = payload.measurable_targets
        report["status"] = new_status
        report["summary"] = new_summary
        report["faculty_notes"] = new_notes
        report["follow_up_date"] = new_follow_up
        report["updated_at"] = now_iso
        report["approved_by"] = approved_by
        report["approved_at"] = approved_at

        conn.execute(
            """
            UPDATE interventions
            SET status = ?, summary = ?, faculty_notes = ?, follow_up_date = ?,
                updated_at = ?, approved_by = ?, approved_at = ?, report_json = ?
            WHERE id = ?
            """,
            (new_status, new_summary, new_notes, new_follow_up, now_iso, approved_by, approved_at, json.dumps(report), intervention_id),
        )

    log_audit(
        "intervention_approved" if payload.status == "In Progress" else "intervention_updated",
        user=current_user,
        target_type="intervention",
        target_id=intervention_id,
        details=f"Status set to '{new_status}' for {row['student_id']}.",
    )
    return {"intervention": report}


@app.get("/api/interventions/{intervention_id}/download")
def download_intervention_report(
    intervention_id: str,
    current_user: Dict[str, Any] = Depends(require_roles("faculty")),
):
    with db_session() as conn:
        row = conn.execute("SELECT student_id, report_json FROM interventions WHERE id = ?", (intervention_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Intervention report not found.")
    support.require_mentor(current_user, row["student_id"])
    report = json.loads(row["report_json"])
    md = format_intervention_report_markdown(report)
    filename = f"AcadOS_{report['id']}_{report['student_id']}.md"
    return PlainTextResponse(
        content=md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/faculty/run-review")
def run_academic_review(
    payload: AcademicReviewRequest,
    current_user: Dict[str, Any] = Depends(require_roles("faculty")),
):
    allowed = sorted(support.mentor_ids(current_user))
    events: List[Dict[str, Any]] = []
    t0 = time.perf_counter()

    if not allowed:
        return {
            "reviewed_students": 0, "high_support_count": 0, "moderate_support_count": 0,
            "on_track_count": 0, "created_count": 0, "skipped_existing_count": 0,
            "created_reports": [], "citations": [], "events": [], "total_duration_ms": 0,
        }

    placeholders = ",".join("?" for _ in allowed)
    with db_session() as conn:
        all_ids = [
            r["id"] for r in conn.execute(
                f"SELECT id FROM students WHERE id IN ({placeholders}) ORDER BY id",
                tuple(allowed),
            ).fetchall()
        ]
        existing_active = {
            r["student_id"] for r in conn.execute(
                "SELECT student_id FROM interventions WHERE status IN ('Pending Review', 'In Progress')"
            ).fetchall()
        }

    t1 = time.perf_counter()
    att_flagged = sum(1 for sid in all_ids if (get_attendance(sid).get("overall") or {}).get("percentage", 100) < payload.threshold)
    events.append({
        "step": 1, "agent": "Attendance Agent", "tool": "get_attendance, calculate_attendance_recovery",
        "status": "completed",
        "summary": f"Reviewed {len(all_ids)} assigned student(s); {att_flagged} below {payload.threshold:.0f}%.",
        "duration_ms": int((time.perf_counter() - t1) * 1000),
    })

    t2 = time.perf_counter()
    perf_flagged = sum(1 for sid in all_ids if (get_academic_marks(sid).get("overall_percentage") or 0) < 55 or get_academic_marks(sid).get("declining_subjects"))
    events.append({
        "step": 2, "agent": "Academic Performance Agent", "tool": "get_academic_marks",
        "status": "completed",
        "summary": f"Evaluated marks for {len(all_ids)} student(s); {perf_flagged} show low (<55%) or declining trends.",
        "duration_ms": int((time.perf_counter() - t2) * 1000),
    })

    t3 = time.perf_counter()
    rag_res = retrieve_policy("early academic support intervention condonation attendance below 75%", k=3)
    citations = rag_res.get("citations", [])
    events.append({
        "step": 3, "agent": "Knowledge & RAG Agent", "tool": "retrieve_policy",
        "status": "completed" if rag_res.get("available") else "warning",
        "summary": f"Retrieved {len(citations)} policy citation(s)." if rag_res.get("available") else "Policy RAG unavailable.",
        "duration_ms": int((time.perf_counter() - t3) * 1000),
    })

    t4 = time.perf_counter()
    created_reports: List[Dict[str, Any]] = []
    skipped_existing = high_count = moderate_count = on_track_count = 0
    for sid in all_ids:
        risk = calculate_academic_risk(sid, threshold=payload.threshold)
        lvl = risk["risk_level"]
        if lvl == "High Support Needed":
            high_count += 1
        elif lvl == "Moderate Support":
            moderate_count += 1
        else:
            on_track_count += 1
        if lvl == "High Support Needed" or (payload.include_moderate and lvl == "Moderate Support"):
            if sid in existing_active:
                skipped_existing += 1
                continue
            created_reports.append(generate_intervention_report(sid, threshold=payload.threshold, citations=citations, prior_records=support.history(current_user, sid), save=True))

    events.append({
        "step": 4, "agent": "Intervention Agent", "tool": "calculate_academic_risk, generate_intervention_report",
        "status": "completed",
        "summary": f"Classified {high_count} High, {moderate_count} Moderate, {on_track_count} On Track. Drafted {len(created_reports)} new plan(s).",
        "duration_ms": int((time.perf_counter() - t4) * 1000),
    })

    log_audit(
        "academic_review_run",
        user=current_user,
        target_type="section",
        target_id=current_user["id"],
        details=f"Reviewed {len(all_ids)} students; drafted {len(created_reports)} plans.",
    )
    return {
        "reviewed_students": len(all_ids),
        "high_support_count": high_count,
        "moderate_support_count": moderate_count,
        "on_track_count": on_track_count,
        "created_count": len(created_reports),
        "skipped_existing_count": skipped_existing,
        "created_reports": created_reports,
        "citations": citations,
        "events": events,
        "total_duration_ms": int((time.perf_counter() - t0) * 1000),
    }


@app.post("/api/import/csv/preview")
def api_csv_preview(
    payload: CsvImportRequest,
    current_user: Dict[str, Any] = Depends(require_roles("faculty", "admin")),
):
    try:
        preview = preview_csv_import(payload.record_type, payload.csv_text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Enforce section scoping for faculty CSV imports
    if current_user["role"] == "faculty":
        allowed = set(current_user.get("assigned_sections", []))
        unauthorized_rows = []
        filtered_valid = []
        for row in preview["preview"]:
            from .auth import get_student_section
            sec = get_student_section(row["student_id"])
            if sec not in allowed:
                unauthorized_rows.append({
                    "row": row["row"],
                    "errors": [f"Student {row['student_id']} (Section {sec}) is outside your assigned classes."],
                    "raw": row,
                })
            else:
                filtered_valid.append(row)
        preview["preview"] = filtered_valid
        preview["errors"].extend(unauthorized_rows)
        preview["valid_count"] = len(filtered_valid)
        preview["error_count"] = len(preview["errors"])
        preview["can_import"] = preview["valid_count"] > 0 and preview["error_count"] == 0

    return preview


@app.post("/api/import/csv/confirm")
def api_csv_confirm(
    payload: CsvImportRequest,
    current_user: Dict[str, Any] = Depends(require_roles("faculty", "admin")),
):
    # Re-run scoped preview before committing
    check = api_csv_preview(payload, current_user)
    if not check["can_import"]:
        raise HTTPException(status_code=403 if any("outside your assigned" in " ".join(e["errors"]) for e in check["errors"]) else 400, detail="CSV validation or authorization failed. Please preview again.")
    try:
        result = commit_csv_import(payload.record_type, payload.csv_text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    log_audit(
        "csv_imported",
        user=current_user,
        target_type=payload.record_type,
        details=f"Imported {result['imported_count']} {payload.record_type} row(s).",
    )
    return result


# ---------------------------------------------------------------------------
# Policy Documents & RAG
# ---------------------------------------------------------------------------

@app.get("/api/policies")
def list_policies(_current_user: Dict[str, Any] = Depends(get_current_user)):
    with db_session() as conn:
        rows = conn.execute(
            "SELECT id, filename, title, category, is_demo, chunk_count, file_size, uploaded_at FROM policies ORDER BY is_demo DESC, uploaded_at DESC"
        ).fetchall()
    return {"policies": [dict(r) for r in rows], "rag": rag_service.status}


@app.post("/api/policies/upload")
async def upload_policy(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    category: str = Form("Institutional Policy"),
    current_user: Dict[str, Any] = Depends(require_roles("admin")),
):
    if category not in learning.shared:
        raise HTTPException(422,"Only shared academic documents are accepted.")
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file format '{ext}'. Only PDF and TXT files are allowed.")

    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="File exceeds 10 MB limit.")

    try:
        record = rag_service.ingest_uploaded_file(filename=file.filename, content=content, title=title, category=category)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to index document: {exc}")

    log_audit("policy_uploaded", user=current_user, target_type="policy", target_id=record["id"], details=record["title"])
    return {"policy": record, "rag": rag_service.status}


@app.delete("/api/policies/{policy_id}")
def delete_policy(
    policy_id: str,
    current_user: Dict[str, Any] = Depends(require_roles("admin")),
):
    ok = rag_service.delete_policy(policy_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Policy document not found.")
    log_audit("policy_deleted", user=current_user, target_type="policy", target_id=policy_id)
    return {"deleted": True, "id": policy_id}


@app.get("/api/policies/search")
def search_policies(q: str, k: int = 4, _current_user: Dict[str, Any] = Depends(get_current_user)):
    if not q or len(q.strip()) < 2:
        raise HTTPException(status_code=400, detail="Query must be at least 2 characters.")
    return retrieve_policy(query=q.strip(), k=max(1, min(k, 8)))


# ---------------------------------------------------------------------------
# Multi-Agent Copilot Endpoint (Authorized)
# ---------------------------------------------------------------------------

@app.post("/api/agent/chat")
def agent_chat(
    payload: AgentChatRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    sid = _resolve_target_student(current_user, payload.student_id)
    return run_copilot_query(
        query=payload.query,
        student_id=sid,
        role=current_user["role"],
        threshold=payload.threshold,
        strictly_above=payload.strictly_above,
        safety_buffer=payload.safety_buffer,
        user_context=current_user,
    )


@app.post("/api/agent/chat/stream")
def agent_chat_stream(
    payload: AgentChatRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    sid = _resolve_target_student(current_user, payload.student_id)

    async def _gen():
        packets = async_stream_copilot_query(
            query=payload.query,
            student_id=sid,
            role=current_user["role"],
            threshold=payload.threshold,
            strictly_above=payload.strictly_above,
            safety_buffer=payload.safety_buffer,
            user_context=current_user,
        )
        async with aclosing(packets):
            async for packet in packets:
                yield json.dumps(packet) + "\n"

    return StreamingResponse(
        _gen(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------------------------------------------------------------------------
# Administrator Endpoints (Admin Only)
# ---------------------------------------------------------------------------

@app.get("/api/admin/users")
def admin_list_users(_admin: Dict[str, Any] = Depends(require_roles("admin"))):
    with db_session() as conn:
        rows = conn.execute(
            "SELECT id, email, full_name, role, student_id, is_active, created_at FROM users ORDER BY role, email"
        ).fetchall()
    users = []
    for r in rows:
        d = dict(r)
        if d["role"] == "faculty":
            d["assigned_sections"] = get_assigned_sections(d["id"])
        else:
            d["assigned_sections"] = []
        users.append(d)
    return {"users": users}


@app.post("/api/admin/users")
def admin_create_user(
    payload: AdminCreateUserRequest,
    admin: Dict[str, Any] = Depends(require_roles("admin")),
):
    uid = f"USR-{uuid.uuid4().hex[:8].upper()}"
    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO users (id, email, password_hash, full_name, role, student_id, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (uid, payload.email.strip().lower(), hash_password(payload.password), payload.full_name.strip(), payload.role, payload.student_id, now_iso),
            )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not create user: {exc}")
    log_audit("user_created", user=admin, target_type="user", target_id=uid, details=f"Created {payload.role} {payload.email}")
    return {"id": uid, "email": payload.email.strip().lower(), "role": payload.role}


@app.patch("/api/admin/users/{user_id}")
def admin_update_user(
    user_id: str,
    payload: AdminUpdateUserRequest,
    admin: Dict[str, Any] = Depends(require_roles("admin")),
):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="User not found.")
        new_role = payload.role or row["role"]
        new_active = int(payload.is_active) if payload.is_active is not None else row["is_active"]
        if not new_active or new_role != "faculty":
            conn.execute("DELETE FROM mentors WHERE mentor_id=?", (user_id,))
            conn.execute("UPDATE meetings SET cancelled=1 WHERE mentor_id=? AND start>unixepoch()", (user_id,))
        new_name = payload.full_name.strip() if payload.full_name else row["full_name"]
        conn.execute(
            "UPDATE users SET role = ?, is_active = ?, full_name = ? WHERE id = ?",
            (new_role, new_active, new_name, user_id),
        )
    log_audit("user_updated", user=admin, target_type="user", target_id=user_id, details=f"role={new_role}, active={bool(new_active)}")
    return {"updated": True, "id": user_id, "role": new_role, "is_active": bool(new_active)}


@app.get("/api/admin/assignments")
def admin_list_assignments(_admin: Dict[str, Any] = Depends(require_roles("admin"))):
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT fa.id, fa.faculty_user_id, u.full_name AS faculty_name, u.email, fa.section, fa.created_at
            FROM faculty_assignments fa
            JOIN users u ON u.id = fa.faculty_user_id
            ORDER BY u.full_name, fa.section
            """
        ).fetchall()
    return {"assignments": [dict(r) for r in rows]}


@app.post("/api/admin/assignments")
def admin_add_assignment(
    payload: AdminAssignmentRequest,
    admin: Dict[str, Any] = Depends(require_roles("admin")),
):
    now_iso = datetime.now(timezone.utc).isoformat()
    with db_session() as conn:
        u = conn.execute("SELECT role FROM users WHERE id = ?", (payload.faculty_user_id,)).fetchone()
        if not u or u["role"] != "faculty":
            raise HTTPException(status_code=400, detail="Target user must be a faculty member.")
        conn.execute(
            "INSERT OR IGNORE INTO faculty_assignments (faculty_user_id, section, created_at) VALUES (?, ?, ?)",
            (payload.faculty_user_id, payload.section, now_iso),
        )
    log_audit("assignment_added", user=admin, target_type="faculty_assignment", target_id=payload.faculty_user_id, details=f"Assigned Section {payload.section}")
    return {"assigned": True}


@app.delete("/api/admin/assignments/{assignment_id}")
def admin_delete_assignment(
    assignment_id: int,
    admin: Dict[str, Any] = Depends(require_roles("admin")),
):
    with db_session() as conn:
        grant = conn.execute("SELECT faculty_user_id,section FROM faculty_assignments WHERE id=?", (assignment_id,)).fetchone()
        if grant:
            conn.execute("DELETE FROM mentors WHERE mentor_id=? AND student_id IN (SELECT id FROM students WHERE section=?)", tuple(grant))
            conn.execute("UPDATE meetings SET cancelled=1 WHERE mentor_id=? AND student_id IN (SELECT id FROM students WHERE section=?) AND start>unixepoch()", tuple(grant))
        conn.execute("DELETE FROM faculty_assignments WHERE id = ?", (assignment_id,))
    log_audit("assignment_removed", user=admin, target_type="faculty_assignment", target_id=str(assignment_id))
    return {"deleted": True}


@app.get("/api/admin/audit-logs")
def admin_audit_logs(limit: int = 100, _admin: Dict[str, Any] = Depends(require_roles("admin"))):
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 500)),),
        ).fetchall()
    return {"logs": [dict(r) for r in rows]}
