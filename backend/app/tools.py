"""
Deterministic Python tools for AcadOS.
All numerical calculations MUST happen here — never in the LLM.
"""
from __future__ import annotations

import json
import math
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional

from .database import db_session

DAYS_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
EPSILON = 1e-9


def _meets_threshold(pct: float, threshold: float, strictly_above: bool) -> bool:
    if strictly_above:
        return pct > threshold + EPSILON
    return pct + EPSILON >= threshold


def _effective_threshold(threshold: float, safety_buffer: float) -> float:
    return min(99.9, max(0.0, float(threshold) + max(0.0, float(safety_buffer))))


def _safe_absences_for_counts(
    attended: int,
    conducted: int,
    threshold: float,
    strictly_above: bool = False,
    safety_buffer: float = 0.0,
) -> Dict[str, Any]:
    """
    Calculate maximum consecutive future lectures a student can miss while
    remaining >= (or strictly >) effective_threshold = threshold + safety_buffer.
    """
    if conducted <= 0:
        return {
            "status": "insufficient_data",
            "max_safe_absences": 0,
            "current_percentage": None,
            "effective_threshold": round(_effective_threshold(threshold, safety_buffer), 2),
            "comparison": ">" if strictly_above else ">=",
            "message": "No lectures have been conducted yet.",
        }

    eff_t = _effective_threshold(threshold, safety_buffer)
    current_pct = (attended / conducted) * 100.0

    if not _meets_threshold(current_pct, eff_t, strictly_above):
        return {
            "status": "below_threshold",
            "max_safe_absences": 0,
            "current_percentage": round(current_pct, 2),
            "effective_threshold": round(eff_t, 2),
            "comparison": ">" if strictly_above else ">=",
            "message": (
                f"Currently at {current_pct:.2f}%, which is not "
                f"{'strictly above' if strictly_above else 'at least'} {eff_t:.2f}%."
            ),
        }

    if eff_t <= 0.0:
        return {
            "status": "safe",
            "max_safe_absences": 999,
            "current_percentage": round(current_pct, 2),
            "effective_threshold": 0.0,
            "comparison": ">" if strictly_above else ">=",
            "message": "Threshold is 0%, so any number of absences meets it.",
        }

    ratio = eff_t / 100.0
    raw = (attended / ratio) - conducted
    if strictly_above:
        # Need attended / (conducted + x) > ratio  =>  x < attended/ratio - conducted
        # If raw is essentially an integer, subtract 1
        floored = math.floor(raw + EPSILON)
        if abs(raw - floored) < 1e-7:
            max_miss = max(0, floored - 1)
        else:
            max_miss = max(0, math.floor(raw))
    else:
        max_miss = max(0, math.floor(raw + EPSILON))

    projected_pct = (attended / (conducted + max_miss)) * 100.0 if (conducted + max_miss) > 0 else 0.0
    return {
        "status": "safe",
        "max_safe_absences": max_miss,
        "current_percentage": round(current_pct, 2),
        "projected_percentage_after_max_miss": round(projected_pct, 2),
        "effective_threshold": round(eff_t, 2),
        "comparison": ">" if strictly_above else ">=",
        "message": (
            f"Can miss up to {max_miss} consecutive lecture(s) while staying "
            f"{'strictly above' if strictly_above else 'at least'} {eff_t:.2f}% "
            f"(projected: {projected_pct:.2f}%)."
        ),
    }


def _recovery_lectures_for_counts(
    attended: int,
    conducted: int,
    remaining_lectures: Optional[int],
    threshold: float,
    strictly_above: bool = False,
    safety_buffer: float = 0.0,
) -> Dict[str, Any]:
    """
    Calculate consecutive future lectures that must be attended to reach
    >= (or strictly >) effective_threshold = threshold + safety_buffer.
    Handles unattainable targets (e.g., 100% strictly above, or > remaining lectures).
    """
    eff_t = _effective_threshold(threshold, safety_buffer)
    comparison = ">" if strictly_above else ">="

    if conducted <= 0:
        return {
            "status": "insufficient_data",
            "lectures_needed": 1 if eff_t > 0 else 0,
            "current_percentage": None,
            "effective_threshold": round(eff_t, 2),
            "comparison": comparison,
            "attainable": True,
            "message": "No lectures conducted yet; attending the first lecture starts at 100%.",
        }

    current_pct = (attended / conducted) * 100.0
    ceiling = round(100 * (attended + remaining_lectures) / (conducted + remaining_lectures), 2) if remaining_lectures is not None else None
    if _meets_threshold(current_pct, eff_t, strictly_above):
        return {
            "status": "already_met",
            "max_possible_percentage": ceiling,
            "lectures_needed": 0,
            "current_percentage": round(current_pct, 2),
            "effective_threshold": round(eff_t, 2),
            "comparison": comparison,
            "attainable": True,
            "projected_percentage": round(current_pct, 2),
            "message": (
                f"Already at {current_pct:.2f}%, meeting "
                f"{'strictly above' if strictly_above else 'at least'} {eff_t:.2f}%."
            ),
        }

    ratio = eff_t / 100.0
    if ratio >= 1.0 - EPSILON:
        return {
            "status": "unattainable",
            "max_possible_percentage": ceiling,
            "lectures_needed": None,
            "current_percentage": round(current_pct, 2),
            "effective_threshold": round(eff_t, 2),
            "comparison": comparison,
            "attainable": False,
            "message": "Target of 100% (or strictly above 100%) cannot be reached after any absence.",
        }

    numerator = ratio * conducted - attended
    denom = 1.0 - ratio
    exact = numerator / denom

    if strictly_above:
        needed = math.floor(exact + EPSILON) + 1
    else:
        needed = math.ceil(exact - EPSILON)
    needed = max(1, needed)

    projected_pct = ((attended + needed) / (conducted + needed)) * 100.0
    attainable = True
    max_end_pct = None
    if remaining_lectures is not None:
        max_end_pct = ((attended + remaining_lectures) / (conducted + remaining_lectures)) * 100.0
        attainable = needed <= remaining_lectures and _meets_threshold(max_end_pct, eff_t, strictly_above)

    if not attainable:
        return {
            "status": "unattainable_this_semester",
            "lectures_needed": needed,
            "remaining_lectures": remaining_lectures,
            "max_possible_percentage": round(max_end_pct, 2) if max_end_pct is not None else None,
            "current_percentage": round(current_pct, 2),
            "effective_threshold": round(eff_t, 2),
            "comparison": comparison,
            "attainable": False,
            "message": (
                f"Needs {needed} consecutive lecture(s) to reach {comparison} {eff_t:.2f}%, "
                f"but only {remaining_lectures} scheduled lecture(s) remain "
                f"(maximum possible: {max_end_pct:.2f}%)."
            ),
        }

    return {
        "status": "recoverable",
        "lectures_needed": needed,
        "remaining_lectures": remaining_lectures,
        "current_percentage": round(current_pct, 2),
        "projected_percentage": round(projected_pct, 2),
        "effective_threshold": round(eff_t, 2),
        "comparison": comparison,
        "attainable": True,
        "message": (
            f"Must attend {needed} consecutive lecture(s) to reach "
            f"{comparison} {eff_t:.2f}% (projected: {projected_pct:.2f}%)."
        ),
    }


def _buffer_description(pct: float, effective_threshold: float, strictly_above: bool = False) -> str:
    """Accurate, non-misleading wording for attendance margin relative to target."""
    if not _meets_threshold(pct, effective_threshold, strictly_above):
        deficit = round(effective_threshold - pct, 2)
        return f"below the {effective_threshold:.1f}% requirement by {deficit:.2f}%"
    margin = pct - effective_threshold
    if margin < 3.0:
        return f"a narrow attendance buffer ({margin:.2f}% above {effective_threshold:.1f}%)"
    if margin < 8.0:
        return f"a moderate buffer ({margin:.2f}% above {effective_threshold:.1f}%)"
    return f"comfortably above the {effective_threshold:.1f}% requirement (+{margin:.2f}%)"


def _period_max_absences_for_counts(
    attended: int,
    conducted: int,
    scheduled_in_period: int,
    threshold: float,
    strictly_above: bool = False,
    safety_buffer: float = 0.0,
) -> Dict[str, Any]:
    """
    Maximum lectures that can be missed over a period of `scheduled_in_period`
    active lectures, assuming all OTHER lectures in that period are attended.
    Final conducted = conducted + scheduled_in_period
    Final attended  = attended + (scheduled_in_period - m)
    """
    eff_t = _effective_threshold(threshold, safety_buffer)
    comparison = ">" if strictly_above else ">="
    total_cond = conducted + scheduled_in_period

    if scheduled_in_period <= 0 or total_cond <= 0:
        cur_pct = round((attended / conducted) * 100.0, 2) if conducted > 0 else None
        return {
            "scheduled_lectures": 0,
            "max_absences_in_period": 0,
            "all_attended_projected": cur_pct,
            "feasible_even_if_all_attended": _meets_threshold(cur_pct, eff_t, strictly_above) if cur_pct is not None else True,
            "effective_threshold": round(eff_t, 2),
            "comparison": comparison,
        }

    all_attended_pct = ((attended + scheduled_in_period) / total_cond) * 100.0
    if not _meets_threshold(all_attended_pct, eff_t, strictly_above):
        return {
            "scheduled_lectures": scheduled_in_period,
            "max_absences_in_period": 0,
            "all_attended_projected": round(all_attended_pct, 2),
            "feasible_even_if_all_attended": False,
            "effective_threshold": round(eff_t, 2),
            "comparison": comparison,
        }

    max_miss = 0
    for m in range(scheduled_in_period + 1):
        proj = ((attended + scheduled_in_period - m) / total_cond) * 100.0
        if _meets_threshold(proj, eff_t, strictly_above):
            max_miss = m
        else:
            break

    proj_at_max = ((attended + scheduled_in_period - max_miss) / total_cond) * 100.0
    return {
        "scheduled_lectures": scheduled_in_period,
        "max_absences_in_period": max_miss,
        "all_attended_projected": round(all_attended_pct, 2),
        "projected_at_max_absences": round(proj_at_max, 2),
        "feasible_even_if_all_attended": True,
        "effective_threshold": round(eff_t, 2),
        "comparison": comparison,
    }


def _parse_date_range(start_date: Optional[str], end_date: Optional[str]) -> tuple[date, date]:
    """Parse ISO dates; defaults to the current Mon–Fri week."""
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    if start_date:
        s = date.fromisoformat(start_date)
    else:
        s = monday
    if end_date:
        e = date.fromisoformat(end_date)
    else:
        e = s + timedelta(days=4)
    if e < s:
        e = s
    # Bound maximum range to 56 days (8 weeks) for safe deterministic execution
    if (e - s).days > 55:
        e = s + timedelta(days=55)
    return s, e


def get_scheduled_sessions_in_range(
    student_id: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Expand the section timetable onto an actual calendar date range, marking cancelled sessions."""
    tt = get_timetable(student_id)
    if "error" in tt:
        return tt
    s_date, e_date = _parse_date_range(start_date, end_date)
    sessions: List[Dict[str, Any]] = []
    cancelled_count = 0
    active_by_subject: Dict[str, int] = {}

    cur = s_date
    while cur <= e_date:
        weekday_name = cur.strftime("%A")
        if weekday_name in tt["by_day"]:
            for slot in tt["by_day"][weekday_name]:
                key = f"{cur.isoformat()}::{slot['id']}"
                item = {
                    **slot,
                    "date": cur.isoformat(),
                    "session_key": key,
                }
                sessions.append(item)
                if slot["is_cancelled"]:
                    cancelled_count += 1
                else:
                    sc = slot["subject_code"]
                    active_by_subject[sc] = active_by_subject.get(sc, 0) + 1
        cur += timedelta(days=1)

    active_total = sum(active_by_subject.values())
    return {
        "student_id": student_id,
        "section": tt["section"],
        "start_date": s_date.isoformat(),
        "end_date": e_date.isoformat(),
        "total_active_lectures": active_total,
        "cancelled_lectures": cancelled_count,
        "active_by_subject": active_by_subject,
        "sessions": sessions,
    }


def calculate_period_absence_allowance(
    student_id: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    threshold: float = 75.0,
    strictly_above: bool = False,
    safety_buffer: float = 0.0,
) -> Dict[str, Any]:
    """
    Distinguish:
      1. immediate_safe_absences: consecutive lectures starting now that can be missed
      2. period_max_absences: max absences across the selected date range assuming
         remaining scheduled lectures in that range are attended.
    """
    att = get_attendance(student_id)
    if not att["overall"]:
        return {"status": "insufficient_data", "overall": None, "subjects": []}

    sched = get_scheduled_sessions_in_range(student_id, start_date, end_date)
    if "error" in sched:
        return sched

    eff_t = _effective_threshold(threshold, safety_buffer)
    ov_imm = _safe_absences_for_counts(
        att["overall"]["attended_lectures"],
        att["overall"]["conducted_lectures"],
        threshold=threshold,
        strictly_above=strictly_above,
        safety_buffer=safety_buffer,
    )
    ov_per = _period_max_absences_for_counts(
        att["overall"]["attended_lectures"],
        att["overall"]["conducted_lectures"],
        sched["total_active_lectures"],
        threshold=threshold,
        strictly_above=strictly_above,
        safety_buffer=safety_buffer,
    )
    ov_pct = att["overall"]["percentage"]

    subjects = []
    for s in att["subjects"]:
        sc = s["subject_code"]
        s_imm = _safe_absences_for_counts(
            s["attended_lectures"],
            s["conducted_lectures"],
            threshold=threshold,
            strictly_above=strictly_above,
            safety_buffer=safety_buffer,
        )
        s_per = _period_max_absences_for_counts(
            s["attended_lectures"],
            s["conducted_lectures"],
            sched["active_by_subject"].get(sc, 0),
            threshold=threshold,
            strictly_above=strictly_above,
            safety_buffer=safety_buffer,
        )
        subjects.append({
            "subject_code": sc,
            "subject_name": s["subject_name"],
            "attended_lectures": s["attended_lectures"],
            "conducted_lectures": s["conducted_lectures"],
            "current_percentage": s["percentage"],
            "buffer_description": _buffer_description(s["percentage"], eff_t, strictly_above),
            "immediate_safe_absences": s_imm["max_safe_absences"],
            "scheduled_in_period": s_per["scheduled_lectures"],
            "period_max_absences": s_per["max_absences_in_period"],
            "all_attended_projected": s_per["all_attended_projected"],
            "feasible_even_if_all_attended": s_per["feasible_even_if_all_attended"],
            "meets_threshold_now": _meets_threshold(s["percentage"], eff_t, strictly_above),
        })

    return {
        "student_id": student_id,
        "start_date": sched["start_date"],
        "end_date": sched["end_date"],
        "threshold": threshold,
        "strictly_above": strictly_above,
        "safety_buffer": safety_buffer,
        "effective_threshold": round(eff_t, 2),
        "comparison": ">" if strictly_above else ">=",
        "total_active_lectures": sched["total_active_lectures"],
        "cancelled_lectures": sched["cancelled_lectures"],
        "overall": {
            "current_percentage": ov_pct,
            "buffer_description": _buffer_description(ov_pct, eff_t, strictly_above),
            "immediate_safe_absences": ov_imm["max_safe_absences"],
            "scheduled_in_period": ov_per["scheduled_lectures"],
            "period_max_absences": ov_per["max_absences_in_period"],
            "all_attended_projected": ov_per["all_attended_projected"],
            "projected_at_max_absences": ov_per.get("projected_at_max_absences"),
            "feasible_even_if_all_attended": ov_per["feasible_even_if_all_attended"],
        },
        "subjects": subjects,
    }


def optimize_weekly_schedule(
    student_id: str,
    preferred_days_off: Optional[List[str]] = None,
    prioritized_subjects: Optional[List[str]] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    threshold: float = 75.0,
    strictly_above: bool = False,
    safety_buffer: float = 0.0,
) -> Dict[str, Any]:
    """
    Deterministic schedule optimizer for the selected week/date range.
    Checks whether taking the requested preferred days off while keeping
    prioritized subjects attended respects overall AND per-subject thresholds.
    Explains clearly when no feasible schedule exists.
    """
    att = get_attendance(student_id)
    if not att["overall"]:
        return {"feasible": False, "reason": "No attendance data available.", "schedule": []}

    sched = get_scheduled_sessions_in_range(student_id, start_date, end_date)
    if "error" in sched:
        return {"feasible": False, "reason": sched["error"], "schedule": []}

    eff_t = _effective_threshold(threshold, safety_buffer)
    comparison = ">" if strictly_above else ">="
    pref_days = {d.capitalize() for d in (preferred_days_off or [])}
    prio_set = {s.upper() for s in (prioritized_subjects or [])}

    sessions = sched["sessions"]
    subj_map = {s["subject_code"]: s for s in att["subjects"]}
    scheduled_by_subject = sched["active_by_subject"]
    total_scheduled = sched["total_active_lectures"]

    # Determine candidate missed sessions: active sessions on preferred days off
    # EXCLUDING prioritized subjects (student explicitly asked to prioritize them)
    candidate_missed: List[Dict[str, Any]] = []
    skipped_prio_conflicts: List[Dict[str, Any]] = []
    for sess in sessions:
        if sess["is_cancelled"]:
            continue
        if sess["day_of_week"] in pref_days:
            if sess["subject_code"] in prio_set:
                skipped_prio_conflicts.append(sess)
            else:
                candidate_missed.append(sess)

    # First check: is attending ALL lectures even feasible?
    ov_att = att["overall"]["attended_lectures"]
    ov_cond = att["overall"]["conducted_lectures"]
    ov_all_proj = ((ov_att + total_scheduled) / (ov_cond + total_scheduled) * 100.0) if (ov_cond + total_scheduled) > 0 else att["overall"]["percentage"]

    blocking_reasons: List[str] = []
    for sc, s in subj_map.items():
        n_s = scheduled_by_subject.get(sc, 0)
        s_all_proj = ((s["attended_lectures"] + n_s) / (s["conducted_lectures"] + n_s) * 100.0) if (s["conducted_lectures"] + n_s) > 0 else s["percentage"]
        if not _meets_threshold(s_all_proj, eff_t, strictly_above):
            blocking_reasons.append(
                f"{s['subject_name']} cannot reach {comparison} {eff_t:.1f}% in this period even with 100% attendance (max projected: {s_all_proj:.2f}%)."
            )
    if not _meets_threshold(ov_all_proj, eff_t, strictly_above):
        blocking_reasons.append(
            f"Overall attendance cannot reach {comparison} {eff_t:.1f}% in this period even with 100% attendance (max projected: {ov_all_proj:.2f}%)."
        )

    # Helper to evaluate any set of missed session keys
    def evaluate(missed_keys: set[str]) -> Dict[str, Any]:
        missed_by_subj: Dict[str, int] = {}
        for sess in sessions:
            if not sess["is_cancelled"] and sess["session_key"] in missed_keys:
                sc = sess["subject_code"]
                missed_by_subj[sc] = missed_by_subj.get(sc, 0) + 1
        total_missed = sum(missed_by_subj.values())
        new_ov_att = ov_att + (total_scheduled - total_missed)
        new_ov_cond = ov_cond + total_scheduled
        proj_ov = (new_ov_att / new_ov_cond * 100.0) if new_ov_cond > 0 else att["overall"]["percentage"]
        violations: List[str] = []
        subject_results: List[Dict[str, Any]] = []
        for sc, s in subj_map.items():
            n_s = scheduled_by_subject.get(sc, 0)
            m_s = missed_by_subj.get(sc, 0)
            n_att = s["attended_lectures"] + (n_s - m_s)
            n_cond = s["conducted_lectures"] + n_s
            s_proj = (n_att / n_cond * 100.0) if n_cond > 0 else s["percentage"]
            ok = _meets_threshold(s_proj, eff_t, strictly_above)
            if not ok:
                violations.append(
                    f"{s['subject_name']} would finish at {s_proj:.2f}% (needs {comparison} {eff_t:.1f}%)."
                )
            subject_results.append({
                "subject_code": sc,
                "subject_name": s["subject_name"],
                "current_percentage": s["percentage"],
                "scheduled_lectures": n_s,
                "missed_lectures": m_s,
                "projected_percentage": round(s_proj, 2),
                "meets_threshold": ok,
            })
        ov_ok = _meets_threshold(proj_ov, eff_t, strictly_above)
        if not ov_ok:
            violations.append(
                f"Overall attendance would finish at {proj_ov:.2f}% (needs {comparison} {eff_t:.1f}%)."
            )
        return {
            "total_missed": total_missed,
            "projected_overall": round(proj_ov, 2),
            "overall_ok": ov_ok,
            "violations": violations,
            "subject_results": subject_results,
            "all_ok": ov_ok and len(violations) == 0,
        }

    # Try exact requested plan first
    requested_keys = {s["session_key"] for s in candidate_missed}
    req_eval = evaluate(requested_keys)

    if blocking_reasons:
        # Period target itself is infeasible even with zero absences
        chosen_keys: set[str] = set()
        final_eval = evaluate(chosen_keys)
        feasible = False
        requested_feasible = False
        summary = (
            f"No feasible schedule exists in this period to meet {comparison} {eff_t:.1f}%: "
            + " ".join(blocking_reasons)
            + " Recommended fallback: attend all scheduled lectures to maximize recovery."
        )
    elif req_eval["all_ok"] and not skipped_prio_conflicts:
        chosen_keys = requested_keys
        final_eval = req_eval
        feasible = True
        requested_feasible = True
        summary = (
            f"Feasible plan found for {sched['start_date']} to {sched['end_date']}. "
            f"Taking {len(chosen_keys)} lecture(s) off on {', '.join(sorted(pref_days)) or 'no requested days'} "
            f"keeps overall attendance at {final_eval['projected_overall']:.2f}% "
            f"({_buffer_description(final_eval['projected_overall'], eff_t, strictly_above)}) "
            f"and all subjects meet {comparison} {eff_t:.1f}%."
        )
    else:
        # Greedy safe subset: try to honor as many candidate preferred-off sessions as possible
        chosen_keys = set()
        # Sort candidates by highest current subject percentage first
        sorted_cands = sorted(
            candidate_missed,
            key=lambda x: -subj_map[x["subject_code"]]["percentage"],
        )
        for sess in sorted_cands:
            trial = set(chosen_keys) | {sess["session_key"]}
            if evaluate(trial)["all_ok"]:
                chosen_keys = trial
        final_eval = evaluate(chosen_keys)
        feasible = final_eval["all_ok"]
        requested_feasible = False

        reasons = list(req_eval["violations"])
        if skipped_prio_conflicts:
            conflict_names = sorted({subj_map[s["subject_code"]]["subject_name"] for s in skipped_prio_conflicts})
            reasons.append(
                f"Prioritized subject(s) ({', '.join(conflict_names)}) overlap with your preferred day(s) off and were kept as Must Attend."
            )
        if not chosen_keys and pref_days:
            summary = (
                f"Your requested day(s) off ({', '.join(sorted(pref_days))}) cannot be taken without breaching {comparison} {eff_t:.1f}%. "
                + " ".join(reasons)
                + " Best feasible schedule: attend all scheduled lectures."
            )
        elif pref_days:
            summary = (
                f"Only a partial schedule is feasible ({len(chosen_keys)} of {len(candidate_missed)} requested lecture(s) off). "
                + " ".join(reasons)
                + f" Adjusted projection: {final_eval['projected_overall']:.2f}%."
            )
        else:
            summary = (
                f"Optimal schedule prepared for {sched['start_date']} to {sched['end_date']}. "
                f"Attend all {total_scheduled} active lecture(s) to finish at {final_eval['projected_overall']:.2f}%."
            )

    annotated_schedule = []
    for sess in sessions:
        if sess["is_cancelled"]:
            action = "Cancelled"
        elif sess["session_key"] in chosen_keys:
            action = "Planned Off"
        elif sess["subject_code"] in prio_set:
            action = "Prioritized — Must Attend"
        else:
            action = "Must Attend"
        annotated_schedule.append({
            **sess,
            "action": action,
            "selected_off": sess["session_key"] in chosen_keys,
        })

    return {
        "student_id": student_id,
        "start_date": sched["start_date"],
        "end_date": sched["end_date"],
        "preferred_days_off": sorted(pref_days),
        "prioritized_subjects": sorted(prio_set),
        "threshold": threshold,
        "strictly_above": strictly_above,
        "safety_buffer": safety_buffer,
        "effective_threshold": round(eff_t, 2),
        "comparison": comparison,
        "feasible": feasible,
        "requested_feasible": requested_feasible,
        "blocking_reasons": blocking_reasons + ([] if blocking_reasons else req_eval["violations"]),
        "total_active_lectures": total_scheduled,
        "cancelled_lectures": sched["cancelled_lectures"],
        "recommended_missed_count": len(chosen_keys),
        "recommended_missed_keys": sorted(chosen_keys),
        "current_overall_percentage": att["overall"]["percentage"],
        "projected_overall_percentage": final_eval["projected_overall"],
        "overall_delta": round(final_eval["projected_overall"] - att["overall"]["percentage"], 2),
        "subject_projections": final_eval["subject_results"],
        "schedule": annotated_schedule,
        "summary": summary,
    }


def _status_band(pct: float, threshold: float = 75.0) -> str:
    return "meets_target" if pct >= threshold else "below_target"


# ---------------------------------------------------------------------------
# 11 Custom Agent Tools
# ---------------------------------------------------------------------------

def get_student_profile(student_id: str) -> Dict[str, Any]:
    """Fetch basic academic profile for a student."""
    with db_session() as conn:
        row = conn.execute(
            "SELECT id, name, email, department, semester, section, advisor, avatar_initials, cgpa FROM students WHERE id = ?",
            (student_id,),
        ).fetchone()
    if not row:
        return {"error": f"Student '{student_id}' not found."}
    return dict(row)


def get_attendance(student_id: str) -> Dict[str, Any]:
    """Fetch subject-wise and overall attendance for a student (excludes cancelled lectures)."""
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT a.subject_code, s.name AS subject_name, s.credits, s.faculty_name, s.color,
                   a.attended_lectures, a.conducted_lectures, a.cancelled_lectures, a.remaining_lectures
            FROM attendance a
            JOIN subjects s ON s.code = a.subject_code
            WHERE a.student_id = ?
            ORDER BY s.code
            """,
            (student_id,),
        ).fetchall()
        trends = conn.execute(
            """
            SELECT week_label, week_order, overall_percentage, ai_pct, dbms_pct, cn_pct, cc_pct, toc_pct
            FROM attendance_trends
            WHERE student_id = ?
            ORDER BY week_order
            """,
            (student_id,),
        ).fetchall()

    if not rows:
        return {"student_id": student_id, "subjects": [], "overall": None, "trends": []}

    subjects: List[Dict[str, Any]] = []
    total_att = 0
    total_cond = 0
    total_canc = 0
    total_rem = 0

    for r in rows:
        att = int(r["attended_lectures"])
        cond = int(r["conducted_lectures"])
        canc = int(r["cancelled_lectures"])
        rem = int(r["remaining_lectures"])
        pct = round((att / cond) * 100.0, 2) if cond > 0 else 0.0
        total_att += att
        total_cond += cond
        total_canc += canc
        total_rem += rem
        subjects.append({
            "subject_code": r["subject_code"],
            "subject_name": r["subject_name"],
            "credits": r["credits"],
            "faculty_name": r["faculty_name"],
            "color": r["color"],
            "attended_lectures": att,
            "conducted_lectures": cond,
            "cancelled_lectures": canc,
            "remaining_lectures": rem,
            "percentage": pct,
            "status": _status_band(pct, 75.0),
        })

    overall_pct = round((total_att / total_cond) * 100.0, 2) if total_cond > 0 else 0.0
    return {
        "student_id": student_id,
        "subjects": subjects,
        "overall": {
            "attended_lectures": total_att,
            "conducted_lectures": total_cond,
            "cancelled_lectures": total_canc,
            "remaining_lectures": total_rem,
            "percentage": overall_pct,
            "status": _status_band(overall_pct, 75.0),
        },
        "trends": [dict(t) for t in trends],
    }


def get_timetable(student_id: str) -> Dict[str, Any]:
    """Fetch weekly timetable for the student's section, clearly marking cancelled lectures."""
    profile = get_student_profile(student_id)
    if "error" in profile:
        return profile
    section = profile["section"]
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT t.id, t.day_of_week, t.day_order, t.start_time, t.end_time,
                   t.subject_code, s.name AS subject_name, s.color, t.room, t.lecture_type, t.is_cancelled
            FROM timetable t
            JOIN subjects s ON s.code = t.subject_code
            WHERE t.section = ?
            ORDER BY t.day_order, t.start_time
            """,
            (section,),
        ).fetchall()

    by_day: Dict[str, List[Dict[str, Any]]] = {d: [] for d in DAYS_ORDER}
    flat: List[Dict[str, Any]] = []
    for r in rows:
        item = {
            "id": r["id"],
            "day_of_week": r["day_of_week"],
            "start_time": r["start_time"],
            "end_time": r["end_time"],
            "subject_code": r["subject_code"],
            "subject_name": r["subject_name"],
            "color": r["color"],
            "room": r["room"],
            "lecture_type": r["lecture_type"],
            "is_cancelled": bool(r["is_cancelled"]),
        }
        flat.append(item)
        by_day.setdefault(r["day_of_week"], []).append(item)

    return {
        "student_id": student_id,
        "section": section,
        "schedule": flat,
        "by_day": by_day,
    }


def get_academic_marks(student_id: str) -> Dict[str, Any]:
    """Fetch examination marks, subject averages, weak subjects, and score trends."""
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT m.subject_code, s.name AS subject_name, s.color,
                   m.exam_name, m.exam_order, m.score, m.max_score, m.exam_date
            FROM marks m
            JOIN subjects s ON s.code = m.subject_code
            WHERE m.student_id = ?
            ORDER BY m.subject_code, m.exam_order
            """,
            (student_id,),
        ).fetchall()

    if not rows:
        return {"student_id": student_id, "subjects": [], "overall_percentage": None, "weak_subjects": [], "declining_subjects": []}

    grouped: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        sc = r["subject_code"]
        if sc not in grouped:
            grouped[sc] = {
                "subject_code": sc,
                "subject_name": r["subject_name"],
                "color": r["color"],
                "exams": [],
                "total_score": 0.0,
                "total_max": 0.0,
            }
        pct = round((r["score"] / r["max_score"]) * 100.0, 1) if r["max_score"] > 0 else 0.0
        grouped[sc]["exams"].append({
            "exam_name": r["exam_name"],
            "exam_order": r["exam_order"],
            "score": r["score"],
            "max_score": r["max_score"],
            "percentage": pct,
            "exam_date": r["exam_date"],
        })
        grouped[sc]["total_score"] += r["score"]
        grouped[sc]["total_max"] += r["max_score"]

    subjects: List[Dict[str, Any]] = []
    weak_subjects: List[str] = []
    declining_subjects: List[str] = []
    grand_score = 0.0
    grand_max = 0.0

    for sc, info in grouped.items():
        avg_pct = round((info["total_score"] / info["total_max"]) * 100.0, 1) if info["total_max"] > 0 else 0.0
        grand_score += info["total_score"]
        grand_max += info["total_max"]
        exams = info["exams"]
        trend_delta = round(exams[-1]["percentage"] - exams[0]["percentage"], 1) if len(exams) >= 2 else 0.0
        trend = "declining" if trend_delta <= -8 else ("improving" if trend_delta >= 5 else "stable")
        if avg_pct < 55:
            weak_subjects.append(info["subject_name"])
        if trend == "declining":
            declining_subjects.append(info["subject_name"])
        subjects.append({
            "subject_code": sc,
            "subject_name": info["subject_name"],
            "color": info["color"],
            "average_percentage": avg_pct,
            "total_score": round(info["total_score"], 1),
            "total_max": round(info["total_max"], 1),
            "trend_delta": trend_delta,
            "trend": trend,
            "exams": exams,
            "needs_attention": avg_pct < 60 or trend == "declining",
        })

    overall_pct = round((grand_score / grand_max) * 100.0, 1) if grand_max > 0 else 0.0
    return {
        "student_id": student_id,
        "overall_percentage": overall_pct,
        "subjects": subjects,
        "weak_subjects": weak_subjects,
        "declining_subjects": declining_subjects,
    }


def calculate_safe_absences(
    student_id: str,
    threshold: float = 75.0,
    strictly_above: bool = False,
    safety_buffer: float = 0.0,
) -> Dict[str, Any]:
    """Calculate maximum permissible absences overall and per subject."""
    att = get_attendance(student_id)
    if not att["overall"]:
        return {"status": "insufficient_data", "overall": None, "subjects": []}

    overall_res = _safe_absences_for_counts(
        att["overall"]["attended_lectures"],
        att["overall"]["conducted_lectures"],
        threshold=threshold,
        strictly_above=strictly_above,
        safety_buffer=safety_buffer,
    )
    subject_results = []
    for s in att["subjects"]:
        res = _safe_absences_for_counts(
            s["attended_lectures"],
            s["conducted_lectures"],
            threshold=threshold,
            strictly_above=strictly_above,
            safety_buffer=safety_buffer,
        )
        subject_results.append({
            "subject_code": s["subject_code"],
            "subject_name": s["subject_name"],
            "attended_lectures": s["attended_lectures"],
            "conducted_lectures": s["conducted_lectures"],
            "remaining_lectures": s["remaining_lectures"],
            **res,
        })

    return {
        "student_id": student_id,
        "threshold": threshold,
        "strictly_above": strictly_above,
        "safety_buffer": safety_buffer,
        "effective_threshold": round(_effective_threshold(threshold, safety_buffer), 2),
        "overall": overall_res,
        "subjects": subject_results,
    }


def calculate_attendance_recovery(
    student_id: str,
    threshold: float = 75.0,
    strictly_above: bool = False,
    safety_buffer: float = 0.0,
) -> Dict[str, Any]:
    """Calculate lectures required to reach the target attendance threshold."""
    att = get_attendance(student_id)
    if not att["overall"]:
        return {"status": "insufficient_data", "overall": None, "subjects": []}

    overall_res = _recovery_lectures_for_counts(
        att["overall"]["attended_lectures"],
        att["overall"]["conducted_lectures"],
        att["overall"]["remaining_lectures"],
        threshold=threshold,
        strictly_above=strictly_above,
        safety_buffer=safety_buffer,
    )

    subject_results = []
    for s in att["subjects"]:
        res = _recovery_lectures_for_counts(
            s["attended_lectures"],
            s["conducted_lectures"],
            s["remaining_lectures"],
            threshold=threshold,
            strictly_above=strictly_above,
            safety_buffer=safety_buffer,
        )
        subject_results.append({
            "subject_code": s["subject_code"],
            "subject_name": s["subject_name"],
            "attended_lectures": s["attended_lectures"],
            "conducted_lectures": s["conducted_lectures"],
            "remaining_lectures": s["remaining_lectures"],
            **res,
        })

    return {
        "student_id": student_id,
        "threshold": threshold,
        "strictly_above": strictly_above,
        "safety_buffer": safety_buffer,
        "effective_threshold": round(_effective_threshold(threshold, safety_buffer), 2),
        "overall": overall_res,
        "subjects": subject_results,
    }


def simulate_leave(
    student_id: str,
    leave_days: Optional[List[str]] = None,
    additional_missed_by_subject: Optional[Dict[str, int]] = None,
    threshold: float = 75.0,
    strictly_above: bool = False,
    safety_buffer: float = 0.0,
) -> Dict[str, Any]:
    """
    Simulate planned leave using actual non-cancelled timetable lectures for selected days
    and/or custom missed lecture counts per subject.
    """
    att = get_attendance(student_id)
    tt = get_timetable(student_id)
    if not att["overall"] or "error" in tt:
        return {"status": "insufficient_data", "message": "Attendance or timetable data unavailable."}

    eff_t = _effective_threshold(threshold, safety_buffer)
    missed_counts: Dict[str, int] = {}
    cancelled_skipped: List[Dict[str, Any]] = []
    selected_days = [d.capitalize() for d in (leave_days or [])]

    for day in selected_days:
        for slot in tt["by_day"].get(day, []):
            if slot["is_cancelled"]:
                cancelled_skipped.append(slot)
                continue
            sc = slot["subject_code"]
            missed_counts[sc] = missed_counts.get(sc, 0) + 1

    if additional_missed_by_subject:
        for sc, count in additional_missed_by_subject.items():
            if count > 0:
                missed_counts[sc] = missed_counts.get(sc, 0) + int(count)

    total_missed = sum(missed_counts.values())
    cur_att = att["overall"]["attended_lectures"]
    cur_cond = att["overall"]["conducted_lectures"]
    new_cond = cur_cond + total_missed
    cur_pct = round((cur_att / cur_cond) * 100.0, 2) if cur_cond > 0 else 0.0
    proj_pct = round((cur_att / new_cond) * 100.0, 2) if new_cond > 0 else 0.0

    subject_impacts = []
    subjects_dropping_below: List[str] = []
    for s in att["subjects"]:
        sc = s["subject_code"]
        missed = missed_counts.get(sc, 0)
        s_cond_new = s["conducted_lectures"] + missed
        s_proj = round((s["attended_lectures"] / s_cond_new) * 100.0, 2) if s_cond_new > 0 else 0.0
        meets_now = _meets_threshold(s["percentage"], eff_t, strictly_above)
        meets_after = _meets_threshold(s_proj, eff_t, strictly_above)
        if not meets_after:
            subjects_dropping_below.append(s["subject_name"])
        subject_impacts.append({
            "subject_code": sc,
            "subject_name": s["subject_name"],
            "missed_lectures": missed,
            "current_percentage": s["percentage"],
            "projected_percentage": s_proj,
            "delta": round(s_proj - s["percentage"], 2),
            "meets_threshold_now": meets_now,
            "meets_threshold_after": meets_after,
            "falls_below_target": meets_now and not meets_after,
        })

    safe_to_take = _meets_threshold(proj_pct, eff_t, strictly_above) and len(subjects_dropping_below) == 0
    return {
        "student_id": student_id,
        "leave_days": selected_days,
        "total_missed_lectures": total_missed,
        "cancelled_lectures_excluded": len(cancelled_skipped),
        "threshold": threshold,
        "strictly_above": strictly_above,
        "safety_buffer": safety_buffer,
        "effective_threshold": round(eff_t, 2),
        "current_overall_percentage": cur_pct,
        "projected_overall_percentage": proj_pct,
        "overall_delta": round(proj_pct - cur_pct, 2),
        "safe_to_take": safe_to_take,
        "subjects_below_after_leave": subjects_dropping_below,
        "subject_impacts": subject_impacts,
        "recommendation": (
            f"Safe to take leave: overall stays at {proj_pct:.2f}% and all subjects remain "
            f"{'strictly above' if strictly_above else 'at least'} {eff_t:.2f}%."
            if safe_to_take
            else f"Caution: projected overall is {proj_pct:.2f}%, and {len(subjects_dropping_below)} subject(s) "
                 f"fall below {eff_t:.2f}% ({', '.join(subjects_dropping_below)})."
        ),
    }


def generate_weekly_plan(
    student_id: str,
    threshold: float = 75.0,
    strictly_above: bool = False,
    safety_buffer: float = 0.0,
) -> Dict[str, Any]:
    """Generate a personalized weekly attendance & priority plan from real timetable + attendance."""
    att = get_attendance(student_id)
    tt = get_timetable(student_id)
    safe = calculate_safe_absences(student_id, threshold, strictly_above, safety_buffer)
    rec = calculate_attendance_recovery(student_id, threshold, strictly_above, safety_buffer)
    if not att["overall"] or "error" in tt:
        return {"status": "insufficient_data", "plan": []}

    eff_t = _effective_threshold(threshold, safety_buffer)
    subj_map = {s["subject_code"]: s for s in att["subjects"]}
    rec_map = {s["subject_code"]: s for s in rec["subjects"]}
    safe_map = {s["subject_code"]: s for s in safe["subjects"]}

    daily_plan = []
    for day in DAYS_ORDER:
        slots = []
        for slot in tt["by_day"].get(day, []):
            sc = slot["subject_code"]
            if slot["is_cancelled"]:
                slots.append({**slot, "action": "Cancelled", "priority": "none", "reason": "Excluded from denominator."})
                continue
            s_info = subj_map[sc]
            s_rec = rec_map[sc]
            s_safe = safe_map[sc]
            if not _meets_threshold(s_info["percentage"], eff_t, strictly_above):
                action = "Must Attend"
                priority = "high"
                needed = s_rec.get("lectures_needed")
                reason = f"Below {eff_t:.1f}% ({s_info['percentage']:.1f}%). Needs {needed} consecutive." if needed else "Unattainable target; attend all."
            elif s_safe["max_safe_absences"] <= 1:
                action = "Strongly Recommended"
                priority = "medium"
                reason = f"Only {s_safe['max_safe_absences']} safe absence buffer left ({s_info['percentage']:.1f}%)."
            else:
                action = "Regular Attendance"
                priority = "low"
                reason = f"Healthy buffer ({s_safe['max_safe_absences']} safe absences, {s_info['percentage']:.1f}%)."
            slots.append({**slot, "action": action, "priority": priority, "reason": reason})
        daily_plan.append({"day": day, "lectures": slots})

    prioritized_subjects = sorted(
        att["subjects"],
        key=lambda x: (x["percentage"], -x["credits"]),
    )
    must_attend_count = sum(1 for d in daily_plan for l in d["lectures"] if l["priority"] == "high")

    return {
        "student_id": student_id,
        "effective_threshold": round(eff_t, 2),
        "weekly_total_scheduled": sum(1 for d in daily_plan for l in d["lectures"] if l["action"] != "Cancelled"),
        "weekly_must_attend": must_attend_count,
        "priority_order": [
            {
                "subject_code": s["subject_code"],
                "subject_name": s["subject_name"],
                "percentage": s["percentage"],
                "lectures_needed": rec_map[s["subject_code"]].get("lectures_needed"),
                "safe_absences": safe_map[s["subject_code"]].get("max_safe_absences"),
                "status": s["status"],
            }
            for s in prioritized_subjects
        ],
        "daily_plan": daily_plan,
    }


def calculate_academic_risk(student_id: str, threshold: float = 75.0) -> Dict[str, Any]:
    """
    Transparent, deterministic academic risk scoring (0-100, higher = more support needed).
    Explains every factor contributing to the score.
    """
    profile = get_student_profile(student_id)
    if "error" in profile:
        return profile
    att = get_attendance(student_id)
    marks = get_academic_marks(student_id)
    if not att["overall"]:
        return {"student_id": student_id, "risk_score": 0, "risk_level": "Unknown", "factors": []}

    score = 0.0
    factors: List[Dict[str, Any]] = []
    overall_att = att["overall"]["percentage"]
    overall_marks = marks["overall_percentage"] or 0.0

    # Factor 1: Overall attendance deficit (up to 35 pts)
    if overall_att < threshold:
        deficit = threshold - overall_att
        pts = min(35.0, round(12.0 + deficit * 1.8, 1))
        score += pts
        factors.append({
            "factor": "Overall Attendance Below Threshold",
            "impact_points": pts,
            "severity": "high" if deficit >= 8 else "medium",
            "detail": f"Overall attendance is {overall_att:.2f}%, {deficit:.2f}% below the {threshold:.0f}% policy target.",
        })
    elif overall_att < threshold + 4:
        pts = 10.0
        score += pts
        factors.append({
            "factor": "Borderline Overall Attendance",
            "impact_points": pts,
            "severity": "medium",
            "detail": f"Overall attendance is {overall_att:.2f}%, leaving minimal buffer above {threshold:.0f}%.",
        })

    # Factor 2: Number of subjects below threshold (up to 20 pts)
    below_subjs = [s["subject_name"] for s in att["subjects"] if s["percentage"] < threshold]
    if below_subjs:
        pts = min(20.0, len(below_subjs) * 5.0)
        score += pts
        factors.append({
            "factor": "Subjects Below Attendance Target",
            "impact_points": pts,
            "severity": "high" if len(below_subjs) >= 3 else "medium",
            "detail": f"{len(below_subjs)} subject(s) below {threshold:.0f}%: {', '.join(below_subjs)}.",
        })

    # Factor 3: Attendance trend (up to 12 pts)
    trends = att.get("trends", [])
    if len(trends) >= 3:
        delta = trends[-1]["overall_percentage"] - trends[-3]["overall_percentage"]
        if delta <= -3.0:
            pts = min(12.0, round(abs(delta) * 2.0, 1))
            score += pts
            factors.append({
                "factor": "Recent Attendance Decline",
                "impact_points": pts,
                "severity": "high" if delta <= -6 else "medium",
                "detail": f"Attendance dropped {abs(delta):.1f} points over the last 3 weeks.",
            })

    # Factor 4: Academic marks (up to 23 pts)
    if overall_marks < 55:
        pts = min(23.0, round(10.0 + (55 - overall_marks) * 1.1, 1))
        score += pts
        factors.append({
            "factor": "Low Internal Assessment Average",
            "impact_points": pts,
            "severity": "high",
            "detail": f"Internal assessment average is {overall_marks:.1f}% (below 55% support guideline).",
        })
    elif overall_marks < 65:
        pts = 9.0
        score += pts
        factors.append({
            "factor": "Moderate Assessment Margin",
            "impact_points": pts,
            "severity": "low",
            "detail": f"Internal assessment average is {overall_marks:.1f}% (watch zone: 55%–65%).",
        })

    # Factor 5: Declining exam marks (up to 10 pts)
    if marks.get("declining_subjects"):
        pts = min(10.0, len(marks["declining_subjects"]) * 4.0)
        score += pts
        factors.append({
            "factor": "Declining Exam Performance",
            "impact_points": pts,
            "severity": "medium",
            "detail": f"Downward score trend in: {', '.join(marks['declining_subjects'])}.",
        })

    final_score = min(100.0, round(score, 1))
    if final_score >= 55:
        risk_level = "High Support Needed"
    elif final_score >= 25:
        risk_level = "Moderate Support"
    else:
        risk_level = "On Track"

    return {
        "student_id": student_id,
        "student_name": profile["name"],
        "risk_score": final_score,
        "risk_level": risk_level,
        "overall_attendance": overall_att,
        "overall_marks": overall_marks,
        "subjects_below_threshold": below_subjs,
        "weak_subjects": marks.get("weak_subjects", []),
        "declining_subjects": marks.get("declining_subjects", []),
        "factors": factors,
        "note": "Supportive early-warning indicator only. AcadOS never imposes automatic disciplinary actions.",
    }


def retrieve_policy(query: str, k: int = 4) -> Dict[str, Any]:
    """Retrieve institutional policies & syllabus chunks from ChromaDB."""
    from .rag import rag_service
    return rag_service.search(query=query, k=k)


def generate_intervention_report(
    student_id: str,
    threshold: float = 75.0,
    ai_narrative: Optional[str] = None,
    citations: Optional[List[Dict[str, Any]]] = None,
    save: bool = True,
    prior_records: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Generate and optionally persist a supportive, evidence-grounded intervention report."""
    profile = get_student_profile(student_id)
    if "error" in profile:
        return profile
    risk = calculate_academic_risk(student_id, threshold=threshold)
    recovery = calculate_attendance_recovery(student_id, threshold=threshold)
    marks = get_academic_marks(student_id)

    actions: List[Dict[str, str]] = []
    if risk["risk_level"] == "High Support Needed":
        actions.append({
            "phase": "Immediate (Days 1–5)",
            "action": f"Schedule a supportive 1-on-1 check-in with {profile['advisor']}.",
            "owner": "Faculty Advisor",
        })
    if recovery["overall"] and (recovery["overall"].get("lectures_needed") or 0) > 0:
        needed = recovery["overall"]["lectures_needed"]
        actions.append({
            "phase": "Attendance Recovery",
            "action": (f"Attend all remaining lectures; the maximum achievable attendance is {recovery['overall'].get('max_possible_percentage')}%. Discuss the applicable policy with your advisor." if recovery["overall"].get("attainable") is False else f"Follow weekly timetable closely to attend the next {needed} consecutive lecture(s) without unplanned absences."),
            "owner": "Student",
        })
    for subj in marks.get("subjects", []):
        if subj["needs_attention"]:
            actions.append({
                "phase": "Academic Support",
                "action": f"Prioritize revision & practice sessions in {subj['subject_name']} (avg {subj['average_percentage']:.1f}%, trend: {subj['trend']}).",
                "owner": "Student & Subject Faculty",
            })
    if not actions:
        actions.append({
            "phase": "Maintenance",
            "action": "Continue current attendance and study cadence; consider peer-mentoring or honors seminar tracks.",
            "owner": "Student",
        })

    report_id = f"INT-{uuid.uuid4().hex[:8].upper()}"
    now_dt = datetime.now(timezone.utc)
    created_at = now_dt.isoformat()
    days_ahead = 7 if risk["risk_level"] == "High Support Needed" else 14
    follow_up_date = (now_dt + timedelta(days=days_ahead)).date().isoformat()

    needed_lec = recovery["overall"].get("lectures_needed") if recovery.get("overall") else 0
    measurable_targets: List[str] = [
        f"Maintain or recover overall attendance toward {threshold:.0f}% (currently {risk['overall_attendance']:.1f}%).",
    ]
    if needed_lec and needed_lec > 0:
        measurable_targets.append(
            (f"Attend all remaining lectures and review the achievable {recovery['overall'].get('max_possible_percentage')}% with your advisor." if recovery["overall"].get("attainable") is False else f"Attend the next {needed_lec} consecutive lecture(s) with no unplanned absences.")
        )
    if marks.get("weak_subjects"):
        measurable_targets.append(
            f"Reach at least 55% in upcoming assessments for: {', '.join(marks['weak_subjects'])}."
        )
    if marks.get("declining_subjects"):
        measurable_targets.append(
            f"Stabilize assessment trend in: {', '.join(marks['declining_subjects'])}."
        )

    summary = (
        ai_narrative.strip()
        if ai_narrative and ai_narrative.strip()
        else (
            f"{profile['name']} ({profile['id']}) is classified as '{risk['risk_level']}' "
            f"based on objective attendance ({risk['overall_attendance']:.1f}%) and internal assessment average "
            f"({risk['overall_marks']:.1f}%). Support recommendations focus strictly on academic progress "
            f"and require faculty review before issuing."
        )
    )

    report = {
        "id": report_id,
        "student_id": student_id,
        "student_name": profile["name"],
        "advisor": profile["advisor"],
        "created_at": created_at,
        "updated_at": created_at,
        "risk_level": risk["risk_level"],
        "risk_score": risk["risk_score"],
        "risk_factors": risk["factors"],
        "prior_references": [{"id":r["id"],"date":r["created_at"][:10],"status":r["status"],
                              "excerpt":(r["faculty_notes"] or r["summary"])[:400]} for r in (prior_records or [])[:3]],
        "attendance_target": threshold,
        "overall_attendance": risk["overall_attendance"],
        "overall_marks": risk["overall_marks"],
        "summary": summary,
        "action_plan": actions,
        "measurable_targets": measurable_targets,
        "follow_up_window": f"{days_ahead} days",
        "follow_up_date": follow_up_date,
        "citations": citations or [],
        "faculty_notes": "",
        "approved_by": None,
        "approved_at": None,
        "disclaimer": (
            "Advisory academic support plan only. No automated disciplinary action is taken, "
            "and no personal, medical, or psychological inferences are made from attendance data. "
            "Faculty approval is required before notifying a student."
        ),
        "status": "Pending Review",
    }

    if save:
        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO interventions (
                    id, student_id, created_at, updated_at, risk_level, risk_score,
                    summary, report_json, status, follow_up_date, faculty_notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending Review', ?, '')
                """,
                (
                    report_id,
                    student_id,
                    created_at,
                    created_at,
                    risk["risk_level"],
                    risk["risk_score"],
                    summary,
                    json.dumps(report),
                    follow_up_date,
                ),
            )

    return report


def format_intervention_report_markdown(report: Dict[str, Any]) -> str:
    """Render a downloadable, clean Markdown/text intervention report."""
    lines = [
        "# AcadOS — Academic Early Intervention Report",
        "",
        f"- **Report ID:** {report.get('id', '—')}",
        f"- **Student:** {report.get('student_name', '—')} ({report.get('student_id', '—')})",
        f"- **Faculty Advisor:** {report.get('advisor', '—')}",
        f"- **Status:** {report.get('status', 'Pending Review')}",
        f"- **Support Priority:** {report.get('risk_level', '—')} (index {report.get('risk_score', 0)}/100)",
        f"- **Follow-Up Date:** {report.get('follow_up_date', '—')}",
        f"- **Overall Attendance:** {report.get('overall_attendance', 0)}%",
        f"- **Internal Assessment Avg:** {report.get('overall_marks', 0)}%",
    ]
    if report.get("approved_by"):
        lines.append(f"- **Approved By:** {report['approved_by']} ({report.get('approved_at', '')})")
    lines += [
        "",
        "## Summary",
        report.get("summary", ""),
        "",
        "## Contributing Factors (Objective Metrics Only)",
    ]
    for f in report.get("risk_factors", []):
        lines.append(f"- **{f['factor']} (+{f['impact_points']} pts):** {f['detail']}")
    if not report.get("risk_factors"):
        lines.append("- No active threshold flags.")

    lines += ["", "## Measurable Targets"]
    for t in report.get("measurable_targets", []):
        lines.append(f"- [ ] {t}")

    lines += ["", "## Recommended Action Plan"]
    for a in report.get("action_plan", []):
        lines.append(f"- **{a['phase']}** ({a['owner']}): {a['action']}")

    if report.get("faculty_notes"):
        lines += ["", "## Faculty Notes", report["faculty_notes"]]

    if report.get("citations"):
        lines += ["", "## Policy Citations"]
        seen = set()
        for c in report["citations"]:
            src = c.get("source") or c.get("title")
            if src and src not in seen:
                seen.add(src)
                lines.append(f"- {src}")

    lines += [
        "",
        "---",
        report.get(
            "disclaimer",
            "Advisory academic support plan only. Faculty approval is required before issuing.",
        ),
    ]
    return "\n".join(lines)


TOOL_REGISTRY: Dict[str, Callable[..., Any]] = {
    "get_student_profile": get_student_profile,
    "get_attendance": get_attendance,
    "get_timetable": get_timetable,
    "get_academic_marks": get_academic_marks,
    "calculate_safe_absences": calculate_safe_absences,
    "calculate_attendance_recovery": calculate_attendance_recovery,
    "simulate_leave": simulate_leave,
    "generate_weekly_plan": generate_weekly_plan,
    "calculate_period_absence_allowance": calculate_period_absence_allowance,
    "optimize_weekly_schedule": optimize_weekly_schedule,
    "calculate_academic_risk": calculate_academic_risk,
    "retrieve_policy": retrieve_policy,
    "generate_intervention_report": generate_intervention_report,
}
