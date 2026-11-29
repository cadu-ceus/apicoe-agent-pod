"""Projects live as folders on disk: data/projects/<id>/{project.json, inputs/, outputs/}."""
from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .config import DATA_DIR

PROJECTS = DATA_DIR / "projects"
PROJECTS.mkdir(parents=True, exist_ok=True)
_lock = threading.RLock()

INPUT_KINDS = {
    "business_requirements": "Business Requirements",
    "demand_form": "APICOE Demand Form",
    "sor_spec": "SOR API specification",
    "swagger": "Swagger / OpenAPI file",
    "api_mapping": "API Mapping file",
    "other": "Other notes",
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def slug(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return s[:60] or "item"


def _dir(pid: str) -> Path:
    if not re.fullmatch(r"[a-z0-9-]+", pid):
        raise KeyError(pid)
    d = PROJECTS / pid
    if not d.exists():
        raise KeyError(pid)
    return d


def create_project(name: str, description: str = "") -> dict:
    pid = f"{slug(name)}-{uuid.uuid4().hex[:6]}"
    d = PROJECTS / pid
    (d / "inputs").mkdir(parents=True)
    (d / "outputs").mkdir()
    p = {
        "id": pid, "name": name, "description": description, "created": now(),
        "inputs": [], "questions": [], "assumptions": [], "outputs": [], "activity": [],
    }
    save(p)
    return p


def list_projects() -> list[dict]:
    out = []
    for d in sorted(PROJECTS.iterdir()):
        f = d / "project.json"
        if f.exists():
            p = json.loads(f.read_text(encoding="utf-8"))
            out.append({"id": p["id"], "name": p["name"], "created": p["created"]})
    return sorted(out, key=lambda x: x["created"], reverse=True)


def load(pid: str) -> dict:
    with _lock:
        return json.loads((_dir(pid) / "project.json").read_text(encoding="utf-8"))


def save(p: dict) -> None:
    with _lock:
        f = PROJECTS / p["id"] / "project.json"
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(p, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(f)


def inputs_dir(pid: str) -> Path:
    return _dir(pid) / "inputs"


def outputs_dir(pid: str) -> Path:
    return _dir(pid) / "outputs"


def log(p: dict, role: str, text: str) -> None:
    p["activity"].insert(0, {"at": now(), "role": role, "text": text})


def next_id(items: list[dict], prefix: str) -> str:
    n = 1 + max((int(i["id"].split("-")[-1]) for i in items if i["id"].startswith(prefix)), default=0)
    return f"{prefix}-{n:03d}"
