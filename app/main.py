"""APICOE Agent Pod POC: local web app."""
from __future__ import annotations

import threading
import traceback
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from . import agents, settings, store
from .extract import extract_text
from .providers import PROVIDERS, LLMError

app = FastAPI(title="APICOE Agent Pod")
STATIC = Path(__file__).parent / "static"

_jobs: dict[str, dict] = {}
_busy: set[str] = set()
_jobs_lock = threading.Lock()


def _project(pid: str) -> dict:
    try:
        return store.load(pid)
    except (KeyError, FileNotFoundError):
        raise HTTPException(404, "Project not found")


@app.get("/", response_class=HTMLResponse)
def index():
    return (STATIC / "index.html").read_text(encoding="utf-8")


@app.get("/api/meta")
def meta():
    return {"roles": agents.ROLES, "tasks": agents.TASKS, "input_kinds": store.INPUT_KINDS,
            "providers": list(PROVIDERS), "claude_models": settings.CLAUDE_MODELS, "efforts": settings.EFFORTS}


@app.get("/api/settings")
def get_settings():
    return settings.load()


@app.put("/api/settings")
def put_settings(body: dict):
    try:
        return settings.save(body)
    except ValueError as e:
        raise HTTPException(400, str(e))


class NewProject(BaseModel):
    name: str
    description: str = ""


@app.get("/api/projects")
def projects():
    return store.list_projects()


@app.post("/api/projects")
def new_project(body: NewProject):
    if not body.name.strip():
        raise HTTPException(400, "Name is required")
    return store.create_project(body.name.strip(), body.description.strip())


@app.get("/api/projects/{pid}")
def get_project(pid: str):
    p = _project(pid)
    p["busy"] = pid in _busy
    return p


@app.post("/api/projects/{pid}/inputs")
async def upload(pid: str, kind: str = Form(...), file: UploadFile = File(...)):
    p = _project(pid)
    if kind not in store.INPUT_KINDS:
        raise HTTPException(400, "Unknown input type")
    name = Path(file.filename or "upload").name
    stem, ext = Path(name).stem, Path(name).suffix.lower()
    stored = f"{len(p['inputs']) + 1:02d}_{store.slug(stem)}{ext}"
    dest = store.inputs_dir(pid) / stored
    dest.write_bytes(await file.read())
    try:
        text = extract_text(dest)
    except Exception as e:  # unreadable file: tell the user and drop it
        dest.unlink(missing_ok=True)
        raise HTTPException(400, f"Could not read {name}: {e}")
    (store.inputs_dir(pid) / (stored + ".txt")).write_text(text, encoding="utf-8")
    p["inputs"].append({"file": stored, "name": name, "kind": kind, "chars": len(text), "added": store.now()})
    store.log(p, "user", f"Uploaded {store.INPUT_KINDS[kind]}: {name}")
    store.save(p)
    return p


@app.delete("/api/projects/{pid}/inputs/{stored}")
def remove_input(pid: str, stored: str):
    p = _project(pid)
    p["inputs"] = [i for i in p["inputs"] if i["file"] != stored]
    store.log(p, "user", f"Removed input {stored}")
    store.save(p)
    return p


class Answer(BaseModel):
    answer: str = ""
    action: str = "answer"  # answer | skip | reopen


@app.post("/api/projects/{pid}/questions/{qid}")
def answer(pid: str, qid: str, body: Answer):
    p = _project(pid)
    q = next((q for q in p["questions"] if q["id"] == qid), None)
    if q is None:
        raise HTTPException(404, "Question not found")
    if body.action == "answer":
        if not body.answer.strip():
            raise HTTPException(400, "Answer is empty")
        q["answer"], q["status"] = body.answer.strip(), "answered"
    elif body.action == "skip":
        q["status"] = "skipped"
    elif body.action == "reopen":
        q["status"] = "open"
    store.save(p)
    return p


class AssumptionUpdate(BaseModel):
    status: str  # Unconfirmed | Confirmed | Rejected


@app.post("/api/projects/{pid}/assumptions/{aid}")
def update_assumption(pid: str, aid: str, body: AssumptionUpdate):
    p = _project(pid)
    if body.status not in ("Unconfirmed", "Confirmed", "Rejected"):
        raise HTTPException(400, "Bad status")
    a = next((a for a in p["assumptions"] if a["id"] == aid), None)
    if a is None:
        raise HTTPException(404, "Assumption not found")
    a["status"] = body.status
    store.save(p)
    return p


class RunTask(BaseModel):
    role: str
    task: str


def _worker(job_id: str, pid: str, role: str, task: str) -> None:
    job = _jobs[job_id]
    try:
        job["result"] = agents.run(pid, role, task)
        job["status"] = "done"
    except (LLMError, agents.TaskError) as e:
        job["status"], job["error"] = "error", str(e)
    except Exception as e:  # unexpected: keep the app alive and show the error
        traceback.print_exc()
        job["status"], job["error"] = "error", f"Unexpected error: {e}"
    finally:
        with _jobs_lock:
            _busy.discard(pid)


@app.post("/api/projects/{pid}/run")
def run(pid: str, body: RunTask):
    _project(pid)
    if (body.role, body.task) not in agents.RUNNERS:
        raise HTTPException(400, "Unknown task")
    with _jobs_lock:
        if pid in _busy:
            raise HTTPException(409, "An agent is already working on this project. Wait for it to finish.")
        _busy.add(pid)
    job_id = uuid.uuid4().hex
    _jobs[job_id] = {"id": job_id, "project": pid, "role": body.role, "task": body.task,
                     "label": agents.TASKS[body.role][body.task], "status": "running", "started": store.now()}
    threading.Thread(target=_worker, args=(job_id, pid, body.role, body.task), daemon=True).start()
    return _jobs[job_id]


@app.get("/api/jobs/{job_id}")
def job(job_id: str):
    if job_id not in _jobs:
        raise HTTPException(404, "Job not found")
    return _jobs[job_id]


@app.get("/api/projects/{pid}/files/{name}")
def download(pid: str, name: str):
    _project(pid)
    safe = Path(name).name
    for base in (store.outputs_dir(pid), store.inputs_dir(pid)):
        f = base / safe
        if f.is_file():
            return FileResponse(f, filename=safe)
    raise HTTPException(404, "File not found")
