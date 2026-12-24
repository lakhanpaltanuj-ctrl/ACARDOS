"""Isolate all tests before app imports, including collection-time setup."""
import os
import shutil
import sys
import tempfile
from pathlib import Path
import pytest

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
sandbox = tempfile.TemporaryDirectory(prefix="acados-synthetic-")
os.environ["ACADOS_DATA_ROOT"] = sandbox.name
if "app.config" in sys.modules:
    raise RuntimeError("Run the backend suite in a fresh process for test isolation.")
from app import config, agents, rag
assert Path(sandbox.name) in config.DB_PATH.parents
for name in ("demo_syllabus_overview.txt","demo_academic_support_guidelines.txt","demo_attendance_policy.txt"):
    shutil.copyfile(root/"data"/"policies"/name,config.POLICIES_DIR/name)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def down():
        return {"ollama_online":False,"models":[],"embedding_model_available":False}
    monkeypatch.setattr(agents,"check_ollama_models",down)
    monkeypatch.setattr(rag,"check_ollama_models",down)


import secrets
for role in ("STUDENT","FACULTY","ADMIN"):
    os.environ["ACADOS_"+role+"_PASSWORD"]=secrets.token_urlsafe(24)
