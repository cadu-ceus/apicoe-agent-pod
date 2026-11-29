"""Fake LLM output for trying the app without an API key (MOCK_LLM=1)."""
from __future__ import annotations


def mock_from_schema(schema: dict, key: str = "value") -> object:
    t = schema.get("type")
    if t == "object":
        return {k: mock_from_schema(v, k) for k, v in schema.get("properties", {}).items()}
    if t == "array":
        return [mock_from_schema(schema["items"], key) for _ in range(2)]
    if t == "integer":
        return 1
    if t == "boolean":
        return True
    if "enum" in schema:
        return schema["enum"][0]
    if key == "openapi_yaml":
        return (
            "openapi: 3.0.3\ninfo:\n  title: Sample API\n  version: 1.0.0\n"
            "paths:\n  /customers/{id}:\n    get:\n      summary: Get customer\n"
            "      parameters:\n        - name: id\n          in: path\n          required: true\n"
            "          schema: {type: string}\n      responses:\n        '200':\n          description: OK\n"
        )
    if key == "file_name":
        return "sample-api"
    return f"Sample {key.replace('_', ' ')}"
