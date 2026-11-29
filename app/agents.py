"""The three POC agents and the tasks each can run."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

import yaml

from . import render, schemas, store
from . import settings as settings_mod
from .config import TEMPLATES_DIR
from .extract import extract_text
from .providers import LLMError
from .providers import call_json as _provider_call

ROLES = {
    "delivery_manager": "Delivery Manager",
    "functional_analyst": "Functional Analyst",
    "apigee_developer": "Apigee Developer",
}

COMMON = """You are part of an AI delivery pod for an API Center of Excellence (APICOE). The pod turns
business requirements into API deliverables. Apigee is the API gateway; microservices sit behind
Apigee and call systems of record (SORs).

Rules for every deliverable:
- Base everything on the provided inputs, earlier pod outputs, and the user's answers. Never invent
  facts silently.
- When information is missing or a question is unanswered, make a reasonable, industry-standard
  assumption, state it inline, and record it in the assumptions list with the reason and its impact.
  If an assumption replaces one of the open questions, copy that question into related_question.
- If something important is still unknown, add it to new_questions so the user can answer it later.
- Write in clear, professional English for an enterprise delivery team. Use tables where the content
  is a list of items with attributes.
- Your output is a draft for human review. Never claim that anything was built, deployed or approved."""

PROMPTS = {
    "delivery_manager": COMMON + """

You are the Delivery Manager. You own the APICOE Demand Form (when the user did not provide one)
and the project reports. Your reports summarise the outputs of every role in the pod: scope,
deliverable status, open questions, assumptions, risks, dependencies and next steps. You are
factual and cite the document each point comes from.""",
    "functional_analyst": COMMON + """

You are the Functional Analyst. From the Business Requirements, the APICOE Demand Form, the API
specifications of the relevant SORs and the user's answers, you produce:
1. the Detailed Functional Specifications (DFS),
2. Swagger (OpenAPI 3.0.3) files for every required API, and
3. the API Mapping file, mapping every proposed endpoint from Apigee to the microservice to the SOR,
   down to field level.
Keep names consistent across all three deliverables (API names, operations, paths, fields).
Design APIs RESTfully: plural nouns, versioned base paths (e.g. /customers/v1), standard HTTP status
codes, a consistent error object, and OAuth 2.0 security unless the inputs say otherwise.
When asked for questions, ask what a senior analyst would need to write a complete DFS: consumers,
operations, fields and validations, SOR behaviour, volumes, security, error handling.""",
    "apigee_developer": COMMON + """

You are the Apigee Developer. You never deploy anything to Apigee and have no access to it. You write
a deployment guide that a human Apigee developer follows to build and deploy the proxies, based on
the Swagger files and the API Mapping file. Target platform: {apigee_platform}. Be concrete: proxy
names, base paths, flows, policy names and configuration in execution order, target servers, KVMs,
API products, deployment commands and verification calls. Use placeholders such as <TARGET_HOST>
for values you don't know, and record them as assumptions.""",
}

TASKS = {
    "delivery_manager": {
        "ask": "Ask questions",
        "demand_form": "Generate Demand Form",
        "report": "Generate project report",
    },
    "functional_analyst": {
        "ask": "Ask questions",
        "dfs": "Generate DFS",
        "swagger": "Generate Swagger files",
        "mapping": "Generate API Mapping file",
        "all": "Generate all three",
    },
    "apigee_developer": {
        "ask": "Ask questions",
        "guide": "Generate deployment guide",
    },
}


class TaskError(RuntimeError):
    pass


def call_json(*, role: str, system: str, user_content, schema: dict, effort: str | None = None,
              max_tokens: int = 64000) -> dict:
    """Call the model configured for this role in Settings."""
    cfg = settings_mod.load()["agents"][role]
    return _provider_call(provider=cfg["provider"], model=cfg["model"], system=system,
                          user_content=user_content, schema=schema,
                          effort=effort or cfg["effort"], max_tokens=max_tokens)


def _prompt(role: str) -> str:
    return PROMPTS[role].replace("{apigee_platform}", settings_mod.load()["apigee_platform"])


# ---------- context ----------

def _template(name: str) -> dict:
    return yaml.safe_load((TEMPLATES_DIR / f"{name}.yaml").read_text(encoding="utf-8"))


def _template_text(tpl: dict) -> str:
    lines = [f"Document: {tpl['title']}", f"Instructions: {tpl.get('instructions', '').strip()}", "Sections (in order):"]
    lines += [f"- {s['heading']}: {s['guidance']}".rstrip() for s in tpl["sections"]]
    return "\n".join(lines)


def _input_text(pid: str, item: dict) -> str:
    cache = store.inputs_dir(pid) / (item["file"] + ".txt")
    if not cache.exists():
        cache.write_text(extract_text(store.inputs_dir(pid) / item["file"]), encoding="utf-8")
    return cache.read_text(encoding="utf-8")


def _latest_outputs(p: dict) -> dict[str, dict]:
    latest: dict[str, dict] = {}
    for o in p["outputs"]:
        if o["doc_type"] not in latest or o["version"] > latest[o["doc_type"]]["version"]:
            latest[o["doc_type"]] = o
    return latest


def _output_text(pid: str, o: dict) -> str:
    f = store.outputs_dir(pid) / o["text_file"]
    return f.read_text(encoding="utf-8") if f.exists() else ""


def _context(p: dict, role: str, kinds: set[str] | None = None, outputs: set[str] | None = None) -> str:
    parts = [f"PROJECT: {p['name']}\n{p.get('description', '')}".strip()]
    for item in p["inputs"]:
        if kinds is None or item["kind"] in kinds:
            label = store.INPUT_KINDS.get(item["kind"], item["kind"])
            parts.append(f"<input kind=\"{label}\" file=\"{item['name']}\">\n{_input_text(p['id'], item)}\n</input>")
    for dt, o in _latest_outputs(p).items():
        if outputs is None or dt in outputs:
            parts.append(f"<pod_output type=\"{o['label']}\" by=\"{ROLES[o['role']]}\" version=\"{o['version']}\">\n"
                         f"{_output_text(p['id'], o)}\n</pod_output>")
    answered = [q for q in p["questions"] if q["status"] == "answered"]
    if answered:
        parts.append("USER ANSWERS TO EARLIER QUESTIONS:\n" + "\n".join(
            f"- [{q['id']}] Q: {q['question']}\n  A: {q['answer']}" for q in answered))
    pending = [q for q in p["questions"] if q["status"] in ("open", "skipped") and q["role"] == role]
    if pending:
        parts.append("UNANSWERED QUESTIONS (make and record an assumption for each one you need):\n" + "\n".join(
            f"- [{q['id']}] {q['question']}" for q in pending))
    return "\n\n".join(parts)


# ---------- recording ----------

def _record(p: dict, role: str, result: dict, source: str) -> list[dict]:
    added = []
    for a in result.get("assumptions", []):
        item = {"id": store.next_id(p["assumptions"], "A"), "role": role, "source": source,
                "assumption": a["assumption"], "reason": a["reason"], "impact": a["impact"],
                "related_question": a.get("related_question", ""), "status": "Unconfirmed",
                "created": store.now()}
        p["assumptions"].append(item)
        added.append(item)
    for q in result.get("new_questions", []):
        _add_question(p, role, q["question"], q["why"], "", "Medium")
    # Questions this role left unanswered are now covered by assumptions.
    for q in p["questions"]:
        if q["role"] == role and q["status"] in ("open", "skipped") and q["id"] in p["_pending_at_start"]:
            q["status"] = "assumed"
    return added


def _add_question(p: dict, role: str, question: str, why: str, topic: str, priority: str) -> None:
    if any(q["question"].strip().lower() == question.strip().lower() for q in p["questions"]):
        return
    p["questions"].append({"id": store.next_id(p["questions"], "Q"), "role": role, "question": question,
                           "why": why, "topic": topic, "priority": priority, "status": "open",
                           "answer": "", "created": store.now()})


def _next_version(p: dict, doc_type: str) -> int:
    return 1 + max((o["version"] for o in p["outputs"] if o["doc_type"] == doc_type), default=0)


def _add_output(p: dict, role: str, doc_type: str, label: str, version: int, file: str, text: str,
                extra_files: list[str] | None = None) -> dict:
    text_file = f"{doc_type}_v{version}.context.txt"
    (store.outputs_dir(p["id"]) / text_file).write_text(text, encoding="utf-8")
    o = {"role": role, "doc_type": doc_type, "label": label, "version": version, "file": file,
         "files": extra_files or [file], "text_file": text_file, "created": store.now()}
    p["outputs"].append(o)
    return o


def _questions_for(p: dict, role: str) -> list[dict]:
    return [q for q in p["questions"] if q["role"] == role]


def _make_doc(p: dict, role: str, doc_type: str, template: str, label: str, task_prompt: str,
              context: str) -> dict:
    tpl = _template(template)
    system = _prompt(role)
    user = f"{context}\n\n---\nTEMPLATE TO FOLLOW:\n{_template_text(tpl)}\n\n---\nTASK: {task_prompt}"
    result = call_json(role=role, system=system, user_content=user,
                       schema=schemas.DOCUMENT)
    added = _record(p, role, result, label)
    version = _next_version(p, doc_type)
    fname = f"{doc_type}_v{version}.docx"
    meta = {"project": p["name"], "version": version, "generated": store.now(), "role": ROLES[role]}
    render.write_docx(store.outputs_dir(p["id"]) / fname, template, result, meta, added, _questions_for(p, role))
    o = _add_output(p, role, doc_type, label, version, fname, render.doc_to_text(result))
    store.log(p, role, f"Wrote {label} v{version} with {len(added)} assumption(s).")
    return o


# ---------- tasks ----------

def _ask(p: dict, role: str) -> dict:
    focus = {
        "delivery_manager": "the Demand Form and project reporting (sponsor, dates, volumes, priorities, approvals, risks)",
        "functional_analyst": "the DFS, Swagger files and API Mapping file",
        "apigee_developer": "the Apigee deployment guide (environments, hostnames, security, quotas, target servers, shared flows)",
    }[role]
    task = (f"Review everything above. List the questions you need the user to answer to write {focus}. "
            "Only ask what the inputs and earlier answers don't already cover. At most 15 questions, most important first.")
    result = call_json(role=role, system=_prompt(role), user_content=f"{_context(p, role)}\n\n---\nTASK: {task}",
                       schema=schemas.QUESTIONS, effort="medium", max_tokens=16000)
    before = len(p["questions"])
    for q in result["questions"]:
        _add_question(p, role, q["question"], q["why"], q["topic"], q["priority"])
    n = len(p["questions"]) - before
    store.log(p, role, f"Posted {n} question(s). {result['summary']}")
    return {"message": f"{ROLES[role]} posted {n} question(s).", "summary": result["summary"]}


def _has_input(p: dict, kind: str) -> bool:
    return any(i["kind"] == kind for i in p["inputs"])


def _require_inputs(p: dict) -> None:
    if not p["inputs"]:
        raise TaskError("Upload at least the Business Requirements file first.")


def _demand_form(p: dict) -> dict:
    _require_inputs(p)
    if _has_input(p, "demand_form"):
        raise TaskError("You already uploaded a Demand Form, so the Delivery Manager won't write another one.")
    _make_doc(p, "delivery_manager", "demand_form", "demand_form", "APICOE Demand Form",
              "Write the APICOE Demand Form for this project.", _context(p, "delivery_manager"))
    return {"message": "Demand Form generated."}


def _report(p: dict) -> dict:
    if not p["inputs"] and not p["outputs"]:
        raise TaskError("There is nothing to report on yet. Upload inputs or generate documents first.")
    q = p["questions"]
    a = p["assumptions"]
    status = ("POD TRACKING DATA:\nQuestions:\n" + "\n".join(
        f"- [{x['id']}] ({ROLES[x['role']]}, {x['status']}) {x['question']}" + (f" -> {x['answer']}" if x['answer'] else "")
        for x in q) + "\nAssumptions:\n" + "\n".join(
        f"- [{x['id']}] ({ROLES[x['role']]}, {x['impact']} impact, {x['status']}, in {x['source']}) {x['assumption']}"
        for x in a) + "\nDeliverables produced:\n" + "\n".join(
        f"- {o['label']} v{o['version']} by {ROLES[o['role']]} at {o['created']}" for o in p["outputs"]))
    _make_doc(p, "delivery_manager", "status_report", "status_report", "Project Status Report",
              "Write the project status report covering the outputs of all roles. Use the tracking data for "
              "deliverable status, questions and assumptions.", _context(p, "delivery_manager") + "\n\n" + status)
    return {"message": "Project report generated."}


FA_INPUTS = {"business_requirements", "demand_form", "sor_spec", "other"}


def _dfs(p: dict) -> dict:
    _require_inputs(p)
    _make_doc(p, "functional_analyst", "dfs", "dfs", "Detailed Functional Specifications",
              "Write the Detailed Functional Specifications (DFS).",
              _context(p, "functional_analyst", kinds=FA_INPUTS, outputs={"demand_form"}))
    return {"message": "DFS generated."}


def _swagger(p: dict) -> dict:
    _require_inputs(p)
    role = "functional_analyst"
    ctx = _context(p, role, kinds=FA_INPUTS, outputs={"demand_form", "dfs"})
    task = ("Write one complete OpenAPI 3.0.3 YAML document per required API, consistent with the DFS. Include "
            "info, servers (Apigee base path), securitySchemes, every path and operation, parameters, request "
            "bodies, responses including errors, and components/schemas with examples.")
    result = call_json(role=role, system=_prompt(role), user_content=f"{ctx}\n\n---\nTASK: {task}",
                       schema=schemas.SWAGGER)
    added = _record(p, role, result, "Swagger files")
    version = _next_version(p, "swagger")
    files, texts, warnings = [], [], []
    for api in result["apis"]:
        name = store.slug(api["file_name"] or api["name"])
        fname, n = f"{name}_v{version}.yaml", 2
        while fname in files:
            fname, n = f"{name}-{n}_v{version}.yaml", n + 1
        try:
            yaml.safe_load(api["openapi_yaml"])
        except yaml.YAMLError:
            warnings.append(api["name"])
        (store.outputs_dir(p["id"]) / fname).write_text(api["openapi_yaml"], encoding="utf-8")
        files.append(fname)
        texts.append(f"## {api['name']} ({fname})\n{api['openapi_yaml']}")
    bundle = f"swagger_v{version}.zip"
    with zipfile.ZipFile(store.outputs_dir(p["id"]) / bundle, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(store.outputs_dir(p["id"]) / f, f)
    _add_output(p, role, "swagger", "Swagger files", version, bundle, "\n\n".join(texts), [bundle] + files)
    msg = f"Wrote {len(files)} Swagger file(s) with {len(added)} assumption(s)."
    if warnings:
        msg += f" Check YAML syntax in: {', '.join(warnings)}."
    store.log(p, role, msg)
    return {"message": msg}


def _mapping(p: dict) -> dict:
    _require_inputs(p)
    role = "functional_analyst"
    tpl = _template("api_mapping")
    ctx = _context(p, role, kinds=FA_INPUTS, outputs={"dfs", "swagger"})
    task = ("Write the API Mapping file. One row per proposed endpoint, tracing Apigee proxy and path to the "
            "microservice endpoint to the SOR operation. Then map every request and response field from Apigee to "
            "microservice to SOR in field_rows. Match the names in the Swagger files and the SOR specifications.")
    result = call_json(role=role, system=_prompt(role), user_content=f"{ctx}\n\n---\nTASK: {task}",
                       schema=schemas.mapping_schema(tpl["columns"], tpl["field_columns"]))
    added = _record(p, role, result, "API Mapping file")
    version = _next_version(p, "api_mapping")
    fname = f"api_mapping_v{version}.xlsx"
    render.write_mapping_xlsx(store.outputs_dir(p["id"]) / fname, tpl, result, added)
    _add_output(p, role, "api_mapping", "API Mapping file", version, fname, render.mapping_to_text(tpl, result))
    store.log(p, role, f"Wrote API Mapping v{version}: {len(result['rows'])} endpoint(s), {len(added)} assumption(s).")
    return {"message": f"API Mapping file generated with {len(result['rows'])} endpoint(s)."}


def _fa_all(p: dict) -> dict:
    _dfs(p)
    store.save(p)
    _swagger(p)
    store.save(p)
    _mapping(p)
    return {"message": "DFS, Swagger files and API Mapping file generated."}


def _guide(p: dict) -> dict:
    latest = _latest_outputs(p)
    has_swagger = "swagger" in latest or _has_input(p, "swagger")
    has_mapping = "api_mapping" in latest or _has_input(p, "api_mapping")
    if not (has_swagger and has_mapping):
        raise TaskError("The Apigee Developer needs Swagger files and an API Mapping file. "
                        "Generate them with the Functional Analyst or upload them first.")
    _make_doc(p, "apigee_developer", "apigee_guide", "apigee_guide", "Apigee Deployment Guide",
              "Write the Apigee proxy deployment guide for a human Apigee developer.",
              _context(p, "apigee_developer", kinds={"swagger", "api_mapping", "sor_spec", "other"},
                       outputs={"swagger", "api_mapping", "dfs"}))
    return {"message": "Apigee deployment guide generated."}


RUNNERS = {
    ("delivery_manager", "ask"): lambda p: _ask(p, "delivery_manager"),
    ("delivery_manager", "demand_form"): _demand_form,
    ("delivery_manager", "report"): _report,
    ("functional_analyst", "ask"): lambda p: _ask(p, "functional_analyst"),
    ("functional_analyst", "dfs"): _dfs,
    ("functional_analyst", "swagger"): _swagger,
    ("functional_analyst", "mapping"): _mapping,
    ("functional_analyst", "all"): _fa_all,
    ("apigee_developer", "ask"): lambda p: _ask(p, "apigee_developer"),
    ("apigee_developer", "guide"): _guide,
}


def run(pid: str, role: str, task: str) -> dict:
    fn = RUNNERS.get((role, task))
    if fn is None:
        raise TaskError(f"Unknown task {role}/{task}.")
    p = store.load(pid)
    p["_pending_at_start"] = [q["id"] for q in p["questions"] if q["status"] in ("open", "skipped")]
    try:
        result = fn(p)
    finally:
        p.pop("_pending_at_start", None)
        store.save(p)  # keep partial progress (e.g. DFS done before Swagger failed)
    return result
