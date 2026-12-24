import os
import random
from datetime import datetime, timezone
from pathlib import Path
from .config import POLICIES_DIR
from .database import db_session, init_db

SUBJECTS = [
    ("AI", "Artificial Intelligence", 4, "Dr. Ananya Kulkarni", 48, "#6366f1"),
    ("DBMS", "DBMS", 4, "Prof. Vikram Deshmukh", 48, "#14b8a6"),
    ("CN", "Computer Networks", 4, "Dr. Priya Nair", 46, "#3b82f6"),
    ("CC", "Cloud Computing", 3, "Prof. Siddharth Joshi", 40, "#8b5cf6"),
    ("TOC", "Theory of Computation", 4, "Dr. Kavita Menon", 48, "#f59e0b"),
]

# (id, name, section, advisor, scenario_tag, cgpa, attendance_profile, marks_base, trend_delta)
STUDENT_SPECS = [
    ("STU-001", "Aarav Sharma", "A", "Dr. Ananya Kulkarni", "excellent", 9.2,
     {"AI": (31, 33, 1, 15), "DBMS": (30, 32, 0, 16), "CN": (29, 31, 1, 15), "CC": (26, 27, 0, 13), "TOC": (29, 32, 0, 16)}, 88, 2),
    ("STU-002", "Diya Patel", "A", "Dr. Ananya Kulkarni", "excellent", 8.9,
     {"AI": (30, 33, 1, 15), "DBMS": (29, 32, 0, 16), "CN": (28, 31, 1, 15), "CC": (25, 27, 0, 13), "TOC": (28, 32, 0, 16)}, 84, 1),
    ("STU-003", "Kabir Mehta", "A", "Dr. Ananya Kulkarni", "regular", 8.1,
     {"AI": (27, 33, 1, 15), "DBMS": (26, 32, 0, 16), "CN": (25, 31, 1, 15), "CC": (22, 27, 0, 13), "TOC": (25, 32, 0, 16)}, 76, 0),
    ("STU-004", "Ananya Rao", "A", "Prof. Vikram Deshmukh", "excellent", 9.0,
     {"AI": (30, 33, 1, 15), "DBMS": (31, 32, 0, 16), "CN": (29, 31, 1, 15), "CC": (24, 27, 0, 13), "TOC": (30, 32, 0, 16)}, 86, 3),
    ("STU-005", "Vihaan Gupta", "A", "Prof. Vikram Deshmukh", "regular", 7.8,
     {"AI": (26, 33, 1, 15), "DBMS": (27, 32, 0, 16), "CN": (25, 31, 1, 15), "CC": (22, 27, 0, 13), "TOC": (24, 32, 0, 16)}, 74, -1),
    ("STU-006", "Ishita Bose", "A", "Prof. Vikram Deshmukh", "regular", 8.3,
     {"AI": (28, 33, 1, 15), "DBMS": (27, 32, 0, 16), "CN": (26, 31, 1, 15), "CC": (23, 27, 0, 13), "TOC": (26, 32, 0, 16)}, 79, 1),
    # Demo scenario: BORDERLINE student
    ("STU-007", "Meera Iyer", "A", "Dr. Priya Nair", "borderline", 7.3,
     {"AI": (26, 33, 1, 15), "DBMS": (25, 32, 0, 16), "CN": (23, 31, 1, 15), "CC": (21, 27, 0, 13), "TOC": (22, 32, 0, 16)}, 66, -4),
    ("STU-008", "Arjun Nair", "A", "Dr. Priya Nair", "regular", 8.0,
     {"AI": (28, 33, 1, 15), "DBMS": (26, 32, 0, 16), "CN": (26, 31, 1, 15), "CC": (23, 27, 0, 13), "TOC": (25, 32, 0, 16)}, 75, 2),
    ("STU-009", "Sanya Kapoor", "A", "Dr. Priya Nair", "borderline", 7.4,
     {"AI": (25, 33, 1, 15), "DBMS": (25, 32, 0, 16), "CN": (24, 31, 1, 15), "CC": (21, 27, 0, 13), "TOC": (23, 32, 0, 16)}, 68, -2),
    ("STU-010", "Devansh Jain", "A", "Dr. Kavita Menon", "at_risk", 6.4,
     {"AI": (21, 33, 1, 15), "DBMS": (22, 32, 0, 16), "CN": (20, 31, 1, 15), "CC": (18, 27, 0, 13), "TOC": (19, 32, 0, 16)}, 54, -7),
    ("STU-011", "Nandini Reddy", "B", "Dr. Ananya Kulkarni", "excellent", 9.1,
     {"AI": (31, 33, 0, 15), "DBMS": (30, 32, 1, 16), "CN": (28, 31, 0, 15), "CC": (25, 27, 0, 13), "TOC": (30, 32, 1, 16)}, 87, 2),
    ("STU-012", "Ritesh Malhotra", "B", "Dr. Ananya Kulkarni", "regular", 7.9,
     {"AI": (27, 33, 0, 15), "DBMS": (26, 32, 1, 16), "CN": (25, 31, 0, 15), "CC": (22, 27, 0, 13), "TOC": (26, 32, 1, 16)}, 73, 0),
    ("STU-013", "Tanvi Kulkarni", "B", "Prof. Siddharth Joshi", "borderline", 7.2,
     {"AI": (24, 33, 0, 15), "DBMS": (25, 32, 1, 16), "CN": (24, 31, 0, 15), "CC": (20, 27, 0, 13), "TOC": (22, 32, 1, 16)}, 65, -3),
    # Demo scenario: AT-RISK student requiring academic support
    ("STU-014", "Rohan Verma", "B", "Prof. Siddharth Joshi", "at_risk", 5.9,
     {"AI": (20, 33, 0, 15), "DBMS": (19, 32, 1, 16), "CN": (21, 31, 0, 15), "CC": (18, 27, 0, 13), "TOC": (17, 32, 1, 16)}, 48, -9),
    ("STU-015", "Prisha Saxena", "B", "Prof. Siddharth Joshi", "regular", 8.2,
     {"AI": (28, 33, 0, 15), "DBMS": (28, 32, 1, 16), "CN": (26, 31, 0, 15), "CC": (23, 27, 0, 13), "TOC": (25, 32, 1, 16)}, 78, 1),
    ("STU-016", "Aditya Bansal", "B", "Dr. Kavita Menon", "at_risk", 6.2,
     {"AI": (22, 33, 0, 15), "DBMS": (20, 32, 1, 16), "CN": (21, 31, 0, 15), "CC": (17, 27, 0, 13), "TOC": (18, 32, 1, 16)}, 52, -6),
    ("STU-017", "Sneha Chatterjee", "B", "Dr. Kavita Menon", "excellent", 8.8,
     {"AI": (30, 33, 0, 15), "DBMS": (29, 32, 1, 16), "CN": (29, 31, 0, 15), "CC": (25, 27, 0, 13), "TOC": (29, 32, 1, 16)}, 85, 2),
    ("STU-018", "Karan Bhatia", "B", "Dr. Priya Nair", "borderline", 7.1,
     {"AI": (24, 33, 0, 15), "DBMS": (24, 32, 1, 16), "CN": (24, 31, 0, 15), "CC": (20, 27, 0, 13), "TOC": (22, 32, 1, 16)}, 64, -3),
    ("STU-019", "Nisha Menon", "B", "Dr. Priya Nair", "regular", 8.4,
     {"AI": (29, 33, 0, 15), "DBMS": (27, 32, 1, 16), "CN": (27, 31, 0, 15), "CC": (23, 27, 0, 13), "TOC": (27, 32, 1, 16)}, 80, 1),
    ("STU-020", "Siddharth Rao", "B", "Prof. Vikram Deshmukh", "regular", 7.6,
     {"AI": (26, 33, 0, 15), "DBMS": (25, 32, 1, 16), "CN": (25, 31, 0, 15), "CC": (22, 27, 0, 13), "TOC": (24, 32, 1, 16)}, 72, -1),
]

TIMETABLE_A = [
    ("Monday", 1, "09:00", "10:00", "AI", "LH-301", "Lecture", 0),
    ("Monday", 1, "10:15", "11:15", "DBMS", "LH-302", "Lecture", 0),
    ("Monday", 1, "11:30", "12:30", "TOC", "LH-301", "Tutorial", 0),
    ("Monday", 1, "14:00", "15:00", "CN", "LAB-204", "Lab", 0),
    ("Tuesday", 2, "09:00", "10:00", "CC", "LH-304", "Lecture", 0),
    ("Tuesday", 2, "10:15", "11:15", "CN", "LH-301", "Lecture", 0),
    ("Tuesday", 2, "11:30", "12:30", "AI", "LAB-201", "Lab", 0),
    ("Wednesday", 3, "09:00", "10:00", "DBMS", "LH-302", "Lecture", 0),
    ("Wednesday", 3, "10:15", "11:15", "TOC", "LH-301", "Lecture", 0),
    ("Wednesday", 3, "11:30", "12:30", "CC", "LH-304", "Lecture", 1),  # Cancelled demo lecture
    ("Thursday", 4, "09:00", "10:00", "AI", "LH-301", "Lecture", 0),
    ("Thursday", 4, "10:15", "11:15", "CN", "LH-301", "Lecture", 0),
    ("Thursday", 4, "14:00", "15:00", "DBMS", "LAB-202", "Lab", 0),
    ("Friday", 5, "09:00", "10:00", "TOC", "LH-301", "Lecture", 0),
    ("Friday", 5, "10:15", "11:15", "CC", "LH-304", "Lecture", 0),
    ("Friday", 5, "11:30", "12:30", "AI", "LH-301", "Lecture", 0),
]

TIMETABLE_B = [
    ("Monday", 1, "09:00", "10:00", "DBMS", "LH-401", "Lecture", 0),
    ("Monday", 1, "10:15", "11:15", "TOC", "LH-402", "Lecture", 0),
    ("Monday", 1, "11:30", "12:30", "CC", "LH-401", "Lecture", 0),
    ("Tuesday", 2, "09:00", "10:00", "AI", "LH-402", "Lecture", 0),
    ("Tuesday", 2, "10:15", "11:15", "CN", "LH-401", "Lecture", 0),
    ("Tuesday", 2, "14:00", "15:00", "DBMS", "LAB-203", "Lab", 0),
    ("Wednesday", 3, "09:00", "10:00", "TOC", "LH-402", "Lecture", 0),
    ("Wednesday", 3, "10:15", "11:15", "AI", "LH-402", "Lecture", 0),
    ("Wednesday", 3, "11:30", "12:30", "CN", "LAB-204", "Lab", 0),
    ("Thursday", 4, "09:00", "10:00", "CC", "LH-401", "Lecture", 0),
    ("Thursday", 4, "10:15", "11:15", "DBMS", "LH-401", "Lecture", 1),  # Cancelled demo lecture
    ("Thursday", 4, "11:30", "12:30", "TOC", "LH-402", "Tutorial", 0),
    ("Friday", 5, "09:00", "10:00", "CN", "LH-401", "Lecture", 0),
    ("Friday", 5, "10:15", "11:15", "AI", "LAB-201", "Lab", 0),
    ("Friday", 5, "11:30", "12:30", "CC", "LH-401", "Lecture", 0),
]

EXAMS = [
    ("Quiz 1", 1, 20.0, "2026-09-12"),
    ("Mid-Sem", 2, 30.0, "2026-10-18"),
    ("Quiz 2", 3, 20.0, "2026-11-22"),
]

DEMO_POLICY_METADATA = [
    ("POL-DEMO-01", "demo_attendance_policy.txt", "Academic Attendance & Examination Eligibility Policy", "Attendance Policy"),
    ("POL-DEMO-02", "demo_academic_support_guidelines.txt", "Academic Support, Grading & Remediation Guidelines", "Academic Support"),
    ("POL-DEMO-03", "demo_syllabus_overview.txt", "Computer Engineering Core Syllabus Overview (Sem 5)", "Syllabus"),
]


def _initials(name: str) -> str:
    parts = name.split()
    return "".join(p[0] for p in parts[:2]).upper()


def seed_database() -> None:
    init_db()
    rng = random.Random(2026)

    with db_session() as conn:
        existing_students = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        if existing_students == 0:
            for code, name, credits, faculty, total_lec, color in SUBJECTS:
                conn.execute(
                    "INSERT INTO subjects (code, name, credits, faculty_name, total_semester_lectures, color) VALUES (?, ?, ?, ?, ?, ?)",
                    (code, name, credits, faculty, total_lec, color),
                )

            for day, order, start, end, subj, room, ltype, cancelled in TIMETABLE_A:
                conn.execute(
                    "INSERT INTO timetable (section, day_of_week, day_order, start_time, end_time, subject_code, room, lecture_type, is_cancelled) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    ("A", day, order, start, end, subj, room, ltype, cancelled),
                )
            for day, order, start, end, subj, room, ltype, cancelled in TIMETABLE_B:
                conn.execute(
                    "INSERT INTO timetable (section, day_of_week, day_order, start_time, end_time, subject_code, room, lecture_type, is_cancelled) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    ("B", day, order, start, end, subj, room, ltype, cancelled),
                )

            for sid, name, section, advisor, tag, cgpa, att_prof, marks_base, trend_delta in STUDENT_SPECS:
                email = name.lower().replace(" ", ".") + "@acados.edu.demo"
                conn.execute(
                    """
                    INSERT INTO students (id, name, email, department, semester, section, advisor, scenario_tag, avatar_initials, cgpa)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (sid, name, email, "Computer Engineering", 5, section, advisor, tag, _initials(name), cgpa),
                )

                for subj_code, (attended, conducted, cancelled, remaining) in att_prof.items():
                    conn.execute(
                        """
                        INSERT INTO attendance (student_id, subject_code, attended_lectures, conducted_lectures, cancelled_lectures, remaining_lectures)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (sid, subj_code, attended, conducted, cancelled, remaining),
                    )

                # Marks per subject across 3 exams
                for s_idx, (subj_code, *_rest) in enumerate(SUBJECTS):
                    subj_offset = 0
                    if tag == "at_risk" and subj_code in ("TOC", "DBMS"):
                        subj_offset = -10
                    elif tag == "borderline" and subj_code in ("TOC", "CN"):
                        subj_offset = -8
                    elif subj_code == "CC":
                        subj_offset = 4
                    elif subj_code == "TOC":
                        subj_offset = -4

                    for exam_name, exam_order, max_score, exam_date in EXAMS:
                        pct = marks_base + subj_offset + (exam_order - 1) * trend_delta + rng.randint(-4, 4)
                        pct = max(24, min(98, pct))
                        score = round((pct / 100.0) * max_score, 1)
                        conn.execute(
                            """
                            INSERT INTO marks (student_id, subject_code, exam_name, exam_order, score, max_score, exam_date)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                            """,
                            (sid, subj_code, exam_name, exam_order, score, max_score, exam_date),
                        )

                # 8-week attendance trend ending at current subject percentages
                cur_pcts = {
                    sc: (att / cond * 100.0) if cond > 0 else 0.0
                    for sc, (att, cond, _canc, _rem) in att_prof.items()
                }
                for w in range(1, 9):
                    # Earlier weeks slightly higher for declining students
                    progress = (8 - w) / 7.0
                    if tag == "at_risk":
                        shift = progress * 14.0
                    elif tag == "borderline":
                        shift = progress * 7.0
                    else:
                        shift = progress * (-2.0)

                    def clamp_pct(val: float) -> float:
                        return round(max(40.0, min(100.0, val + rng.uniform(-1.8, 1.8))), 1)

                    ai_p = round(cur_pcts["AI"], 1) if w == 8 else clamp_pct(cur_pcts["AI"] + shift)
                    dbms_p = round(cur_pcts["DBMS"], 1) if w == 8 else clamp_pct(cur_pcts["DBMS"] + shift)
                    cn_p = round(cur_pcts["CN"], 1) if w == 8 else clamp_pct(cur_pcts["CN"] + shift)
                    cc_p = round(cur_pcts["CC"], 1) if w == 8 else clamp_pct(cur_pcts["CC"] + shift)
                    toc_p = round(cur_pcts["TOC"], 1) if w == 8 else clamp_pct(cur_pcts["TOC"] + shift)
                    overall_p = round((ai_p + dbms_p + cn_p + cc_p + toc_p) / 5.0, 1)

                    conn.execute(
                        """
                        INSERT INTO attendance_trends (student_id, week_label, week_order, overall_percentage, ai_pct, dbms_pct, cn_pct, cc_pct, toc_pct)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (sid, f"W{w}", w, overall_p, ai_p, dbms_p, cn_p, cc_p, toc_p),
                    )

        # Register demo policy files in DB if not present
        now_iso = datetime.now(timezone.utc).isoformat()
        for pid, filename, title, category in DEMO_POLICY_METADATA:
            path: Path = POLICIES_DIR / filename
            if path.exists():
                exists = conn.execute("SELECT 1 FROM policies WHERE id = ?", (pid,)).fetchone()
                if not exists:
                    conn.execute(
                        """
                        INSERT INTO policies (id, filename, title, category, is_demo, chunk_count, file_size, uploaded_at)
                        VALUES (?, ?, ?, ?, 1, 0, ?, ?)
                        """,
                        (pid, filename, title, category, path.stat().st_size, now_iso),
                    )

        # Seed demonstration user accounts (bcrypt-hashed passwords, synthetic data)
        from .auth import hash_password

        demo_users = [
            ("USR-STU-001", "aarav.sharma@acados.edu.demo", os.environ["ACADOS_STUDENT_PASSWORD"], "Aarav Sharma", "student", "STU-001"),
            ("USR-STU-007", "meera.iyer@acados.edu.demo", os.environ["ACADOS_STUDENT_PASSWORD"], "Meera Iyer", "student", "STU-007"),
            ("USR-STU-014", "rohan.verma@acados.edu.demo", os.environ["ACADOS_STUDENT_PASSWORD"], "Rohan Verma", "student", "STU-014"),
            ("USR-FAC-A", "ananya.kulkarni@acados.edu.demo", os.environ["ACADOS_FACULTY_PASSWORD"], "Dr. Ananya Kulkarni", "faculty", None),
            ("USR-FAC-B", "siddharth.joshi@acados.edu.demo", os.environ["ACADOS_FACULTY_PASSWORD"], "Prof. Siddharth Joshi", "faculty", None),
            ("USR-ADMIN-1", "admin@acados.edu.demo", os.environ["ACADOS_ADMIN_PASSWORD"], "System Administrator", "admin", None),
        ]
        for uid, email, plain_pw, full_name, role, sid in demo_users:
            exists = conn.execute("SELECT 1 FROM users WHERE id = ?", (uid,)).fetchone()
            if not exists:
                conn.execute(
                    """
                    INSERT INTO users (id, email, password_hash, full_name, role, student_id, is_active, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (uid, email, hash_password(plain_pw), full_name, role, sid, now_iso),
                )

        if existing_students:
            return
        # Seed default faculty <-> section assignments
        assignments = [
            ("USR-FAC-A", "A"),
            ("USR-FAC-B", "B"),
        ]
        for fid, sec in assignments:
            conn.execute(
                """
                INSERT OR IGNORE INTO faculty_assignments (faculty_user_id, section, created_at)
                VALUES (?, ?, ?)
                """,
                (fid, sec, now_iso),
            )


        conn.executemany("INSERT OR IGNORE INTO mentors(student_id,mentor_id) VALUES(?,?)",
            [("STU-001","USR-FAC-A"),("STU-013","USR-FAC-B"),("STU-014","USR-FAC-B"),("STU-015","USR-FAC-B")])


if __name__ == "__main__":
    seed_database()
    print("Database seeded successfully.")
