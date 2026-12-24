import sqlite3
from contextlib import contextmanager
from typing import Iterator
from .config import DB_PATH


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS students (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                department TEXT NOT NULL,
                semester INTEGER NOT NULL,
                section TEXT NOT NULL,
                advisor TEXT NOT NULL,
                scenario_tag TEXT NOT NULL DEFAULT 'regular',
                avatar_initials TEXT NOT NULL,
                cgpa REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS subjects (
                code TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                credits INTEGER NOT NULL,
                faculty_name TEXT NOT NULL,
                total_semester_lectures INTEGER NOT NULL,
                color TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                subject_code TEXT NOT NULL,
                attended_lectures INTEGER NOT NULL,
                conducted_lectures INTEGER NOT NULL,
                cancelled_lectures INTEGER NOT NULL DEFAULT 0,
                remaining_lectures INTEGER NOT NULL,
                UNIQUE(student_id, subject_code),
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
                FOREIGN KEY (subject_code) REFERENCES subjects(code) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS timetable (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                section TEXT NOT NULL,
                day_of_week TEXT NOT NULL,
                day_order INTEGER NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                subject_code TEXT NOT NULL,
                room TEXT NOT NULL,
                lecture_type TEXT NOT NULL DEFAULT 'Lecture',
                is_cancelled INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (subject_code) REFERENCES subjects(code) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS marks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                subject_code TEXT NOT NULL,
                exam_name TEXT NOT NULL,
                exam_order INTEGER NOT NULL,
                score REAL NOT NULL,
                max_score REAL NOT NULL,
                exam_date TEXT NOT NULL,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
                FOREIGN KEY (subject_code) REFERENCES subjects(code) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS attendance_trends (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                week_label TEXT NOT NULL,
                week_order INTEGER NOT NULL,
                overall_percentage REAL NOT NULL,
                ai_pct REAL NOT NULL,
                dbms_pct REAL NOT NULL,
                cn_pct REAL NOT NULL,
                cc_pct REAL NOT NULL,
                toc_pct REAL NOT NULL,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS policies (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                is_demo INTEGER NOT NULL DEFAULT 1,
                chunk_count INTEGER NOT NULL DEFAULT 0,
                file_size INTEGER NOT NULL,
                uploaded_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS interventions (
                id TEXT PRIMARY KEY,
                student_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                risk_level TEXT NOT NULL,
                risk_score REAL NOT NULL,
                summary TEXT NOT NULL,
                report_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending Review',
                follow_up_date TEXT,
                approved_by TEXT,
                approved_at TEXT,
                faculty_notes TEXT DEFAULT '',
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('student', 'faculty', 'admin')),
                student_id TEXT,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS faculty_assignments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                faculty_user_id TEXT NOT NULL,
                section TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(faculty_user_id, section),
                FOREIGN KEY (faculty_user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                actor_user_id TEXT,
                actor_email TEXT,
                actor_role TEXT,
                action TEXT NOT NULL,
                target_type TEXT,
                target_id TEXT,
                details TEXT
            );
            """
        )
        from .support import initialize
        initialize(conn)
        # Non-destructive migration for existing SQLite databases
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(interventions)").fetchall()
        }
        migrations = [
            ("updated_at", "ALTER TABLE interventions ADD COLUMN updated_at TEXT"),
            ("follow_up_date", "ALTER TABLE interventions ADD COLUMN follow_up_date TEXT"),
            ("approved_by", "ALTER TABLE interventions ADD COLUMN approved_by TEXT"),
            ("approved_at", "ALTER TABLE interventions ADD COLUMN approved_at TEXT"),
            ("faculty_notes", "ALTER TABLE interventions ADD COLUMN faculty_notes TEXT DEFAULT ''"),
        ]
        for col_name, sql in migrations:
            if col_name not in cols:
                conn.execute(sql)
        # Normalize legacy 'Open' status to 'Pending Review'
        conn.execute("UPDATE interventions SET status = 'Pending Review' WHERE status = 'Open'")
