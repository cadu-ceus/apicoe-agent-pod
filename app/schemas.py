"""JSON schemas the agents must answer in (Claude structured outputs)."""
from __future__ import annotations


def _obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


_str = {"type": "string"}
_strs = {"type": "array", "items": _str}

ASSUMPTION = _obj({
    "assumption": _str,
    "reason": {"type": "string", "description": "Why this was assumed: what information was missing"},
    "impact": {"type": "string", "enum": ["Low", "Medium", "High"]},
    "related_question": {"type": "string", "description": "The question this replaces, or empty"},
})

NEW_QUESTION = _obj({
    "question": _str,
    "why": {"type": "string", "description": "Why the answer matters for the deliverable"},
})

QUESTIONS = _obj({
    "summary": {"type": "string", "description": "Two or three sentences on what the inputs cover and what is missing"},
    "questions": {"type": "array", "items": _obj({
        "question": _str,
        "why": _str,
        "topic": _str,
        "priority": {"type": "string", "enum": ["High", "Medium", "Low"]},
    })},
})

BLOCK = _obj({
    "kind": {"type": "string", "enum": ["paragraph", "bullets", "numbered", "table", "code"]},
    "text": {"type": "string", "description": "Paragraph or code text; empty for other kinds"},
    "items": {"type": "array", "items": _str, "description": "List items for bullets/numbered; empty otherwise"},
    "columns": {"type": "array", "items": _str, "description": "Table header; empty unless kind is table"},
    "rows": {"type": "array", "items": _strs, "description": "Table rows; empty unless kind is table"},
})

DOCUMENT = _obj({
    "title": _str,
    "summary": {"type": "string", "description": "One-paragraph summary of the document"},
    "sections": {"type": "array", "items": _obj({
        "heading": _str,
        "level": {"type": "integer", "enum": [1, 2, 3]},
        "blocks": {"type": "array", "items": BLOCK},
    })},
    "assumptions": {"type": "array", "items": ASSUMPTION},
    "new_questions": {"type": "array", "items": NEW_QUESTION},
})

SWAGGER = _obj({
    "apis": {"type": "array", "items": _obj({
        "name": _str,
        "file_name": {"type": "string", "description": "kebab-case file name without extension"},
        "openapi_yaml": {"type": "string", "description": "Complete OpenAPI 3.0.3 document in YAML"},
    })},
    "assumptions": {"type": "array", "items": ASSUMPTION},
    "new_questions": {"type": "array", "items": NEW_QUESTION},
})


def mapping_schema(columns: list[dict], field_columns: list[dict]) -> dict:
    row = _obj({c["key"]: {"type": "string", "description": c["description"]} for c in columns})
    frow = _obj({c["key"]: {"type": "string", "description": c["description"]} for c in field_columns})
    return _obj({
        "rows": {"type": "array", "items": row},
        "field_rows": {"type": "array", "items": frow},
        "assumptions": {"type": "array", "items": ASSUMPTION},
        "new_questions": {"type": "array", "items": NEW_QUESTION},
    })
