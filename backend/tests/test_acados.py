import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.seed import seed_database
from app.tools import (
    _buffer_description,
    _period_max_absences_for_counts,
    _recovery_lectures_for_counts,
    _safe_absences_for_counts,
    calculate_academic_risk,
    calculate_attendance_recovery,
    calculate_period_absence_allowance,
    calculate_safe_absences,
    get_attendance,
    optimize_weekly_schedule,
    simulate_leave,
)
from app.agents import route_intent_deterministic


def setup_module(_module):
    seed_database()


def test_safe_absences_exact_vs_strictly_above():
    # 30/40 = 75.0%.
    # With >= 75%, max safe absences = 0.
    res_ge = _safe_absences_for_counts(30, 40, threshold=75.0, strictly_above=False)
    assert res_ge["max_safe_absences"] == 0
    assert res_ge["status"] == "safe"

    # With strictly > 75%, 75.0% does NOT qualify.
    res_gt = _safe_absences_for_counts(30, 40, threshold=75.0, strictly_above=True)
    assert res_gt["max_safe_absences"] == 0
    assert res_gt["status"] == "below_threshold"

    # 32/40 = 80.0%.
    # >= 80%: 0; > 80%: below_threshold.
    assert _safe_absences_for_counts(32, 40, 80.0, strictly_above=False)["max_safe_absences"] == 0
    assert _safe_absences_for_counts(32, 40, 80.0, strictly_above=True)["status"] == "below_threshold"

    # 16/20 = 80% against 75% threshold:
    # 16/(20+1) = 76.19% >= 75%, 16/(20+2) = 72.7% < 75% => max_miss = 1
    assert _safe_absences_for_counts(16, 20, 75.0, strictly_above=False)["max_safe_absences"] == 1
    # With 2% safety buffer => effective 77%, 16/21 = 76.19% < 77% => 0 safe absences
    assert _safe_absences_for_counts(16, 20, 75.0, strictly_above=False, safety_buffer=2.0)["max_safe_absences"] == 0


def test_safe_absences_strictly_above_integer_boundary():
    # 30/39 = 76.92% -> miss 1 => 30/40 = 75.00%
    # >= 75% allows 1; strictly > 75% allows 0!
    assert _safe_absences_for_counts(30, 39, 75.0, strictly_above=False)["max_safe_absences"] == 1
    assert _safe_absences_for_counts(30, 39, 75.0, strictly_above=True)["max_safe_absences"] == 0


def test_recovery_strictly_above_and_unattainable():
    # 30/40 = 75.0%. Reaching >= 75% needs 0. Reaching > 75% needs 1 (31/41 = 75.61%).
    assert _recovery_lectures_for_counts(30, 40, 15, 75.0, strictly_above=False)["lectures_needed"] == 0
    assert _recovery_lectures_for_counts(30, 40, 15, 75.0, strictly_above=True)["lectures_needed"] == 1

    # Unattainable within remaining lectures: 10/30 = 33.3%, only 5 remaining
    res = _recovery_lectures_for_counts(10, 30, 5, 75.0, strictly_above=False)
    assert res["attainable"] is False
    assert res["status"] == "unattainable_this_semester"

    # Unattainable 100% after any absence
    res100 = _recovery_lectures_for_counts(19, 20, 10, 100.0, strictly_above=False)
    assert res100["attainable"] is False


def test_zero_conducted_lectures():
    res_safe = _safe_absences_for_counts(0, 0, 75.0)
    assert res_safe["status"] == "insufficient_data"
    assert res_safe["current_percentage"] is None

    res_rec = _recovery_lectures_for_counts(0, 0, 20, 75.0)
    assert res_rec["status"] == "insufficient_data"


def test_seeded_demo_scenarios_and_leave_simulation():
    excellent = get_attendance("STU-001")
    borderline = get_attendance("STU-007")
    at_risk = get_attendance("STU-014")
    assert excellent["overall"]["percentage"] >= 85.0
    assert 70.0 <= borderline["overall"]["percentage"] <= 80.0
    assert at_risk["overall"]["percentage"] < 70.0

    # Risk ordering matches demo scenarios
    assert calculate_academic_risk("STU-014")["risk_score"] > calculate_academic_risk("STU-007")["risk_score"]
    assert calculate_academic_risk("STU-007")["risk_score"] > calculate_academic_risk("STU-001")["risk_score"]

    # Cancelled Wednesday lecture in section A must be excluded in leave sim
    sim = simulate_leave("STU-001", leave_days=["Wednesday"], threshold=75.0)
    assert sim["cancelled_lectures_excluded"] == 1
    assert sim["total_missed_lectures"] == 2  # DBMS + TOC, CC cancelled


def test_agent_routing():
    assert "attendance" in route_intent_deterministic("How many lectures can I miss this week while staying above 75%?")
    assert "attendance" in route_intent_deterministic("Can I take leave on Friday?")
    assert "performance" in route_intent_deterministic("Which are my weak subjects based on mid-sem marks?")
    assert "knowledge" in route_intent_deterministic("What is the condonation policy for medical leave?")
    assert "intervention" in route_intent_deterministic("Generate an early intervention report for this at-risk student", role="faculty")
    combined = route_intent_deterministic("Check my attendance risk and cite the institutional policy")
    assert "attendance" in combined and "intervention" in combined and "knowledge" in combined


def test_immediate_vs_period_max_absences():
    # 30/40 = 75.0%.
    # Immediate safe absences at >= 75% is 0.
    imm = _safe_absences_for_counts(30, 40, threshold=75.0, strictly_above=False)
    assert imm["max_safe_absences"] == 0

    # If 8 lectures are scheduled this period and remaining are attended:
    # Total cond = 48. Attend 6 + 30 = 36 => 36/48 = 75.0% => max 2 absences in period!
    per_ge = _period_max_absences_for_counts(30, 40, 8, threshold=75.0, strictly_above=False)
    assert per_ge["max_absences_in_period"] == 2
    assert per_ge["projected_at_max_absences"] == 75.0

    # Strictly above 75%: 36/48 = 75.0% does NOT qualify => max 1 absence (37/48 = 77.08%)!
    per_gt = _period_max_absences_for_counts(30, 40, 8, threshold=75.0, strictly_above=True)
    assert per_gt["max_absences_in_period"] == 1
    assert per_gt["projected_at_max_absences"] > 75.0


def test_buffer_wording_narrow_vs_comfortable():
    desc_narrow = _buffer_description(75.48, 75.0, strictly_above=False)
    assert "narrow attendance buffer" in desc_narrow.lower()
    assert "comfortably" not in desc_narrow.lower()

    desc_comf = _buffer_description(88.0, 75.0, strictly_above=False)
    assert "comfortably above" in desc_comf.lower()

    desc_below = _buffer_description(72.0, 75.0, strictly_above=False)
    assert "below" in desc_below.lower()


def test_period_allowance_excludes_cancelled_and_optimizer_feasibility():
    # Mon-Fri 2026-12-21 to 2026-12-25 (5 weekdays) for Section A (STU-001 & STU-007)
    # Section A has 16 slots, 1 cancelled (Wednesday CC) => 15 active lectures
    allow = calculate_period_absence_allowance("STU-001", start_date="2026-12-21", end_date="2026-12-25", threshold=75.0)
    assert allow["total_active_lectures"] == 15
    assert allow["cancelled_lectures"] == 1
    # For excellent student STU-001 (38 immediate safe absences), period_max_absences is capped at 15 scheduled lectures
    assert allow["overall"]["immediate_safe_absences"] == 38
    assert allow["overall"]["period_max_absences"] == 15

    # For borderline student STU-007 (75.48% => only 1 immediate safe absence),
    # attending remaining lectures in the week earns extra room in the selected period!
    allow_b = calculate_period_absence_allowance("STU-007", start_date="2026-12-21", end_date="2026-12-25", threshold=75.0)
    assert allow_b["overall"]["period_max_absences"] > allow_b["overall"]["immediate_safe_absences"]
    assert "narrow attendance buffer" in allow_b["overall"]["buffer_description"].lower()

    # Excellent student taking Friday off while prioritizing AI: AI on Friday stays Must Attend
    opt_ok = optimize_weekly_schedule(
        "STU-001",
        preferred_days_off=["Friday"],
        prioritized_subjects=["AI"],
        start_date="2026-12-21",
        end_date="2026-12-25",
        threshold=75.0,
    )
    assert opt_ok["feasible"] is True
    assert opt_ok["requested_feasible"] is False  # AI overlaps Friday and was kept as Must Attend
    ai_fri = [s for s in opt_ok["schedule"] if s["day_of_week"] == "Friday" and s["subject_code"] == "AI"]
    assert ai_fri and ai_fri[0]["action"] == "Prioritized — Must Attend"

    # At-risk student STU-014 cannot reach 75% in a single week even with 100% attendance
    opt_infeas = optimize_weekly_schedule(
        "STU-014",
        preferred_days_off=["Friday"],
        start_date="2026-12-21",
        end_date="2026-12-25",
        threshold=75.0,
    )
    assert opt_infeas["feasible"] is False
    assert opt_infeas["requested_feasible"] is False
    assert len(opt_infeas["blocking_reasons"]) > 0
    assert "no feasible schedule" in opt_infeas["summary"].lower()

    # Borderline student STU-007 with high safety buffer (+5% => 80%) cannot take Friday off
    opt_buf = optimize_weekly_schedule(
        "STU-007",
        preferred_days_off=["Friday"],
        start_date="2026-12-21",
        end_date="2026-12-25",
        threshold=75.0,
        safety_buffer=5.0,
    )
    assert opt_buf["requested_feasible"] is False
    assert len(opt_buf["blocking_reasons"]) > 0


def test_csv_import_validation_and_intervention_report():
    from app.csv_import import preview_csv_import
    from app.tools import format_intervention_report_markdown, generate_intervention_report

    # Invalid attendance CSV: attended > conducted & unknown student
    bad_att = (
        "student_id,subject_code,attended_lectures,conducted_lectures\n"
        "STU-999,AI,10,12\n"
        "STU-001,DBMS,25,20\n"
    )
    res_bad = preview_csv_import("attendance", bad_att)
    assert res_bad["can_import"] is False
    assert res_bad["error_count"] == 2

    # Valid marks CSV preview
    good_marks = (
        "student_id,subject_code,exam_name,score,max_score,exam_date\n"
        "STU-007,TOC,Quiz 2,14.5,20,2026-11-22\n"
    )
    res_good = preview_csv_import("marks", good_marks)
    assert res_good["can_import"] is True
    assert res_good["valid_count"] == 1

    # Intervention report starts as Pending Review with measurable targets & follow-up date
    rep = generate_intervention_report("STU-014", threshold=75.0, save=False)
    assert rep["status"] == "Pending Review"
    assert rep["follow_up_date"]
    assert len(rep["measurable_targets"]) >= 1
    assert "no personal, medical, or psychological" in rep["disclaimer"].lower()
    md = format_intervention_report_markdown(rep)
    assert "# AcadOS — Academic Early Intervention Report" in md
    assert "Pending Review" in md
    assert "## Measurable Targets" in md

