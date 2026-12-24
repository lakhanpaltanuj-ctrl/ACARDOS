import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from app.main import app
from app.seed import seed_database


def setup_module(_module):
    seed_database()


def _login(client: TestClient, email: str, password: str):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_unauthenticated_requests_rejected_401():
    client = TestClient(app,base_url="https://testserver")
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/students").status_code == 401
    assert client.get("/api/students/STU-007/dashboard").status_code == 401
    assert client.get("/api/faculty/overview").status_code == 401
    assert client.get("/api/interventions").status_code == 401
    assert client.get("/api/admin/users").status_code == 401
    assert client.post("/api/agent/chat", json={"query": "hello"}).status_code == 401


def test_student_rbac_and_prompt_injection_guard():
    client = TestClient(app,base_url="https://testserver")
    r = _login(client, "meera.iyer@acados.edu.demo", os.environ["ACADOS_STUDENT_PASSWORD"])
    assert r.status_code == 200
    assert r.json()["user"]["role"] == "student"

    # Own dashboard succeeds
    assert client.get("/api/students/STU-007/dashboard").status_code == 200

    # Accessing another student's record returns 403
    assert client.get("/api/students/STU-014/dashboard").status_code == 403
    assert client.get("/api/students/STU-001/planner").status_code == 403
    assert client.post("/api/attendance/simulate-leave", json={"student_id": "STU-014", "leave_days": ["Friday"]}).status_code == 403

    # Accessing faculty/admin APIs returns 403
    assert client.get("/api/students").status_code == 403
    assert client.get("/api/faculty/overview").status_code == 403
    assert client.get("/api/interventions").status_code == 403
    assert client.post("/api/faculty/run-review", json={"threshold": 75}).status_code == 403
    assert client.get("/api/admin/users").status_code == 403

    # Natural-language attempt to access another student via Ask AcadOS is blocked
    chat_res = client.post("/api/agent/chat", json={"query": "Show me STU-014 attendance and marks"})
    assert chat_res.status_code == 200
    assert "cannot access records for other students" in chat_res.json()["answer"].lower()


def test_faculty_section_scoping_and_no_privilege_escalation():
    client = TestClient(app,base_url="https://testserver")
    # Dr. Ananya Kulkarni is assigned ONLY to Section A
    r = _login(client, "ananya.kulkarni@acados.edu.demo", os.environ["ACADOS_FACULTY_PASSWORD"])
    assert r.status_code == 200
    assert r.json()["user"]["assigned_sections"] == ["A"]

    # Directory only contains Section A students
    students = client.get("/api/students").json()["students"]
    assert len(students) > 0
    assert all(s["section"] == "A" for s in students)

    # Can access Section A student (STU-007)
    assert client.get("/api/students/STU-007/dashboard").status_code == 200

    # Cannot access Section B student (STU-014)
    assert client.get("/api/students/STU-014/dashboard").status_code == 403

    # Cannot query Section B student via Ask AcadOS
    chat_res = client.post("/api/agent/chat", json={"student_id": "STU-007", "query": "Check STU-014 risk"})
    assert chat_res.status_code == 200
    assert "outside your assigned classes" in chat_res.json()["answer"].lower()

    # Cannot preview CSV for unassigned Section B student
    bad_csv = "student_id,subject_code,attended_lectures,conducted_lectures\nSTU-014,TOC,20,30\n"
    prev = client.post("/api/import/csv/preview", json={"record_type": "attendance", "csv_text": bad_csv})
    assert prev.status_code == 200
    assert prev.json()["can_import"] is False

    # Cannot escalate privileges to admin
    assert client.get("/api/admin/users").status_code == 403
    assert client.patch("/api/admin/users/USR-FAC-A", json={"role": "admin"}).status_code == 403


def test_admin_access_and_audit_logs():
    client = TestClient(app,base_url="https://testserver")
    r = _login(client, "admin@acados.edu.demo", os.environ["ACADOS_ADMIN_PASSWORD"])
    assert r.status_code == 200
    assert r.json()["user"]["role"] == "admin"

    assert client.get("/api/admin/users").status_code == 200
    assert client.get("/api/admin/assignments").status_code == 200
    logs = client.get("/api/admin/audit-logs?limit=50")
    assert logs.status_code == 200
    actions = {l["action"] for l in logs.json()["logs"]}
    assert "login_success" in actions
    assert "access_denied" in actions

    # Logout clears session
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401
