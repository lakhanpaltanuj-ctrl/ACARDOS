"""Public academic documents only. Never index student notes here."""
import json
import re
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .auth import require_roles
from .config import POLICIES_DIR
from .database import db_session
from .rag import _extract_text_from_file

router = APIRouter(prefix="/api/learning")
student = Depends(require_roles("student"))
shared = ("Syllabus", "Course material", "Attendance Policy", "Academic Support", "Examination Rules", "Institutional Policy")


def documents(course=True):
    with db_session() as db:
        rows = db.execute("SELECT id,title,category,filename,is_demo FROM policies ORDER BY title").fetchall()
    for r in rows:
        path = POLICIES_DIR / Path(r["filename"]).name
        if r["category"] in (shared[:2] if course else shared[2:]) and path.is_file() and not path.is_symlink():
            yield dict(r), path


def passages(doc, path, query=""):
    try:
        text = _extract_text_from_file(path)
    except Exception:
        return []
    terms = set(re.findall(r"\w+", query.casefold()))
    ranked = []
    for i, paragraph in enumerate(re.split(r"\n\s*\n", text), 1):
        if "[DEMO DOCUMENT" in paragraph or not paragraph.strip():
            continue
        score = len(terms.intersection(re.findall(r"\w+", paragraph.casefold())))
        if not terms or score:
            ranked.append((score, {"source":doc["title"], "filename":doc["filename"],
                "is_demo":bool(doc["is_demo"]), "chunk_index":i, "content":paragraph.strip()}))
    return [d for _,d in sorted(ranked,key=lambda x:-x[0])]


def condonation():
    return [d for doc,path in documents(False) for d in passages(doc,path,"condonation")
            if re.search(r"case.by.case|not automatic|discretion",d["content"],re.I)][:4]


def lookup(key, q):
    for doc, path in documents():
        if doc["id"] == key:
            return passages(doc,path,q)[:10]
    raise HTTPException(404,"Course document unavailable.")


@router.get("/sources")
def sources(user=student):
    with db_session() as db:
        attempts = db.execute("""SELECT source,created,score,json_array_length(items) AS total FROM practice
            WHERE student_id=? AND score IS NOT NULL ORDER BY created DESC LIMIT 10""",(user["student_id"],)).fetchall()
    return {"sources":[d for d,_ in documents()], "attempts":[dict(a) for a in attempts]}


@router.get("/sources/{key}")
def search(key:str, q:str="", user=student):
    return {"matches":lookup(key,q)}


class Topic(BaseModel):
    source: str
    query: str = Field("",max_length=200)


@router.post("/quiz")
def generate(body:Topic,user=student):
    if not user.get("student_id"):
        raise HTTPException(403,"No linked student.")
    items = []
    for passage in lookup(body.source,body.query):
        lines = passage["content"].splitlines()
        heading = next((x for x in lines if re.match(r"^\d+\.",x)), "")
        for line in lines:
            if line == heading or len(line.split()) < 6 or len(line)>600:
                continue
            words = [w for w in re.findall(r"\b[A-Za-z]{6,}\b",line.split(":",1)[-1])
                     if w.lower() not in ("should","before","through","during","weekly","recommended","practice","implement")]
            if not words:
                continue
            answer = secrets.choice(words)
            question = re.sub(r"\b"+answer+r"\b","____", (heading+" "+line.strip()).strip(), flags=re.I)
            items.append({"question":question,"answer":answer,"citation":{**passage,"content":line.strip()}})
            break
        if len(items)==5:
            break
    if not items:
        raise HTTPException(422,"No usable passage for that topic. Try a term from the document.")
    key = uuid.uuid4().hex
    with db_session() as db:
        db.execute("INSERT INTO practice(id,student_id,source,items,created) VALUES(?,?,?,?,?)",
            (key,user["student_id"],items[0]["citation"]["source"],json.dumps(items),datetime.now(timezone.utc).isoformat()))
    return {"id":key,"questions":[i["question"] for i in items]}


class Submission(BaseModel):
    answers:list[str] = Field(max_length=5)


@router.post("/quiz/{key}")
def grade(key:str,body:Submission,user=student):
    with db_session() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT items,score FROM practice WHERE id=? AND student_id=?", (key,user["student_id"])).fetchone()
        if not row:
            raise HTTPException(404,"Quiz unavailable.")
        if row["score"] is not None:
            raise HTTPException(409,"Quiz already submitted.")
        items = json.loads(row["items"])
        if len(body.answers)!=len(items):
            raise HTTPException(422,"Submit one answer per question.")
        for item,value in zip(items,body.answers):
            item["correct"] = item["answer"].casefold()==value.strip().casefold()
        score = sum(i["correct"] for i in items)
        db.execute("UPDATE practice SET score=? WHERE id=?", (score,key))
    return {"score":score,"feedback":items}
