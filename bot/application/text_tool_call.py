"""Reads the tool call a model wrote as text instead of calling the tool."""

import ast
import json
import re
from collections.abc import Collection
from typing import Any


def read_tool_call(content: str, tool_names: Collection[str]) -> dict[str, str] | None:
    """The call as LLMResponse.tool_call holds it, or None when the text is no known call."""
    text = re.sub(r'^`+(?:json)?|`+$', '', content.strip()).strip()
    name, arguments = _json_call(text) or _function_call(text) or ('', None)
    if name not in tool_names or not isinstance(arguments, dict):
        return None
    try:
        return {'name': name, 'arguments': json.dumps(arguments)}
    except TypeError:  # a Python literal JSON has no form for, such as bytes
        return None


def _json_call(text: str) -> tuple[str, Any] | None:
    # {"name": ..., "arguments": ...}, also inside a list or a "function" key.
    try:
        payload = json.loads(text)
        if isinstance(payload, list) and payload:
            payload = payload[0]
        if not isinstance(payload, dict):
            return None
        call = payload.get('function', payload)
        if not isinstance(call, dict) or not isinstance(call.get('name'), str):
            return None
        arguments = call.get('arguments', call.get('parameters', {}))
        return call['name'], json.loads(arguments) if isinstance(arguments, str) else arguments
    except ValueError:
        return None


def _function_call(text: str) -> tuple[str, Any] | None:
    # clarify(question="..."), the form the system prompt spells its examples in.
    try:
        call = ast.parse(text, mode='eval').body
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
            return None
        return call.func.id, {str(k.arg): _literal(k.value) for k in call.keywords}
    except SyntaxError, TypeError, ValueError:
        return None


def _literal(value: ast.expr) -> Any:
    if isinstance(value, ast.Name) and value.id in {'true', 'false'}:
        return value.id == 'true'
    return ast.literal_eval(value)
