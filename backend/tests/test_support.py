import os
import json
from datetime import datetime, timezone, timedelta
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.seed import seed_database
from app.database import db_session
from app import agents


@pytest.fixture(scope="module")
def accounts():
    seed_database()
    clients = []
    for name,role in [("rohan.verma","Student"),("meera.iyer","Student"),("ananya.kulkarni","Faculty"),("siddharth.joshi","Faculty"),("admin","Admin")]:
        c = TestClient(app,base_url="https://testserver")
        assert c.post("/api/auth/login", json={"email":name+"@acados.edu.demo","password":os.environ["ACADOS_"+role.upper()+"_PASSWORD"]}).is_success
        clients.append(c)
    yield clients
    for c in clients:
        c.close()


def private_free(response):
    assert response.is_success,response.text[:120]
    for word in ('risk_score','risk_level','scenario_tag','"risk":','impact_points','High Support Needed','Moderate Support','secretword'):
        assert word not in response.text,word


def test_flags_and_agent_traces(accounts):
    r,m,a,b,admin = accounts
    for user in (m,a,admin):
        private_free(user.get("/api/students/STU-007/dashboard"))
        for url in ("/api/agent/chat","/api/agent/chat/stream"):
            private_free(user.post(url,json={"student_id":"STU-007","query":"Give me risk flags and an intervention report"}))
        assert user.post("/api/interventions/generate",json={"student_id":"STU-007"}).status_code==403
    private_free(admin.get("/api/students"))
    assert admin.get("/api/faculty/overview").status_code==403
    assert b.get("/api/students/STU-014/dashboard").json()["risk"]["risk_score"]>0
    assert a.get("/api/faculty/overview").json()["metrics"]["total_students"]==1
    assert a.post("/api/faculty/run-review",json={}).json()["reviewed_students"]==1


def test_notes_review_and_adaptation(accounts):
    r,m,a,b,admin = accounts
    pid=b.post("/api/interventions/generate",json={"student_id":"STU-014"}).json()["report"]["id"]
    url="/api/interventions/"+pid
    check="/api/support/plans/"+pid
    assert b.post(check+"/review").status_code==409
    assert b.patch(url,json={"status":"In Progress","faculty_notes":"secretword"}).is_success
    history="/api/support/history/STU-014?q=secretword"
    assert b.get(history).json()["records"][0]["id"]==pid
    for other in (r,m,a,admin):
        assert other.get(history).status_code==403
        assert other.get(url+"/download").status_code==403
        assert other.patch(url,json={"status":"Resolved"}).status_code==403
        assert other.post(check+"/review").status_code==403
    assert b.post(check+"/review").json()["reviews"]
    draft=b.post("/api/interventions/generate",json={"student_id":"STU-014"}).json()["report"]
    assert draft["prior_references"][0]["excerpt"]=="secretword"
    assert "secretword" not in m.get("/api/policies/search?q=secretword").text
    with db_session() as db:
        db.execute("UPDATE marks SET score=max_score WHERE student_id='STU-014'")
    review=b.post(check+"/review").json()
    assert len(review["reviews"])==2 and review["reviews"][0]["marks"]==100
    assert review["reviews"][0]["recommendation"]!=review["reviews"][1]["recommendation"]
    out=r.get("/api/support/meetings")
    private_free(out)
    assert out.json()["actions"][0]["steps"]==[review["reviews"][0]["recommendation"]]
    assert b.patch(url,json={"status":"Resolved"}).is_success
    assert b.post(check+"/review").status_code==409
    assert not r.get("/api/support/meetings").json()["actions"]


def test_schedule_and_revocation(accounts):
    r,m,a,b,admin=accounts
    path="/api/support/meetings"
    base=datetime.now(timezone.utc)+timedelta(days=8)
    base=(base+timedelta(days=(7-base.weekday())%7)).replace(hour=3,minute=30,second=0,microsecond=0)
    def slot(minutes):
        return b.post(path,json={"start":(base+timedelta(minutes=minutes)).isoformat()})
    key=slot(0).json()["id"]
    assert r.post(path+"/"+key+"/book").status_code==409
    key=slot(600).json()["id"]
    assert slot(610).status_code==409
    url=path+"/"+key
    assert m.post(url+"/book").status_code==403
    assert r.post(url+"/book").is_success
    assert r.post(url+"/book").status_code==409
    assert a.post(url+"/cancel").status_code==403
    assert r.post(url+"/cancel").is_success
    assert r.post(url+"/book").is_success
    link="/api/support/assignments/STU-014"
    assert admin.put(link,json={"mentor_id":"USR-FAC-A"}).status_code==422
    assert admin.put(link,json={"mentor_id":None}).is_success
    private_free(b.get("/api/students/STU-014/dashboard"))
    assert b.get("/api/support/history/STU-014").status_code==403
    assert r.get(path).json()["slots"]==[]
    assert admin.put(link,json={"mentor_id":"USR-FAC-B"}).is_success


def test_practice_source_and_ownership(accounts):
    r,m,a,b,admin=accounts
    url="/api/learning/quiz"
    data={"source":"POL-DEMO-03","query":"SQL"}
    assert r.post(url,json={**data,"query":"unlistedxyz"}).status_code==422
    assert r.post(url,json={**data,"source":"POL-DEMO-01"}).status_code==404
    assert b.post(url,json=data).status_code==403
    quiz=r.post(url,json=data).json()
    assert len(quiz["questions"])==1 and "____" in quiz["questions"][0]
    submit=url+"/"+quiz["id"]
    with db_session() as db:
        correct=json.loads(db.execute("SELECT items FROM practice WHERE id=?",(quiz["id"],)).fetchone()[0])[0]["answer"]
    body={"answers":[correct.upper()]}
    assert m.post(submit,json=body).status_code==404
    result=r.post(submit,json=body).json()
    assert result["score"]==1 and correct in result["feedback"][0]["citation"]["content"]
    assert r.post(submit,json=body).status_code==409


def test_qualified_policy(accounts,monkeypatch):
    m=accounts[1]
    for route in ("","/stream"):
        response=m.post("/api/agent/chat"+route,json={"query":"Attendance condonation policy?"})
        result=json.loads(response.text.splitlines()[-1])
        assert "case-by-case" in result["answer"] and "not automatic" in result["answer"]
        assert "maximum" not in result["answer"].lower()
        assert result["citations"] and not result["llm_used"]
    monkeypatch.setattr("app.learning.condonation",lambda:[])
    result=m.post("/api/agent/chat",json={"query":"Condonation?"}).json()
    assert not result["citations"] and "could not verify" in result["answer"]


def test_reject_unsupported_stream(accounts,monkeypatch):
    class Fake:
        async def astream(self,prompt):
            from types import SimpleNamespace
            yield SimpleNamespace(content="Maximum attendance is 75%",response_metadata={"done_reason":"stop"})
    monkeypatch.setattr(agents,"check_ollama_models",lambda:{"ollama_online":True,"models":[agents.OLLAMA_FAST_MODEL]})
    monkeypatch.setattr(agents,"_make_llm",lambda *a,**kw:Fake())
    packets=list(agents.stream_copilot_query("Suggest study habits","STU-007"))
    assert packets[-1]["done_reason"]=="unsupported_claim"
    assert "Maximum attendance is 75%" not in json.dumps(packets)


def test_maximum_is_not_threshold(accounts):
    m=accounts[1]
    result=m.post("/api/agent/chat",json={"query":"Maximum possible attendance?"}).json()
    stats=result["structured_data"]["attendance_snapshot"]
    expected=round(100*(stats["attended_lectures"]+stats["remaining_lectures"])/(stats["conducted_lectures"]+stats["remaining_lectures"]),2)
    assert expected>75 and stats["max_possible_percentage"]==expected and str(expected) in result["answer"]


def test_published_course_material(accounts):
    r,m,a,b,admin=accounts
    data={"category":"Course material","title":"Synthetic extract"}
    files={"file":("lesson.txt", b"Practice writing relational queries and testing database transactions.", "text/plain")}
    assert a.post("/api/policies/upload",files=files,data=data).status_code==403
    result=admin.post("/api/policies/upload",files=files,data=data).json()["policy"]
    url="/api/learning/sources/"+result["id"]
    assert "relational" in m.get(url+"?q=relational").json()["matches"][0]["content"]
    assert m.post("/api/learning/quiz",json={"source":result["id"]}).is_success
    assert admin.delete("/api/policies/"+result["id"]).is_success
    assert r.get(url).status_code==404
