"""
Input validation — pure Python, no external libs.

All external input passes through validate_* functions before reaching
the domain. Returns (data, errors) tuples; errors is a dict or None.
"""
import json


def validate_create_task(body: dict):
    errors = {}
    name = body.get("name")
    if not name:
        errors["name"] = "Task name is required."
    elif not isinstance(name, str) or not (1 <= len(name) <= 200):
        errors["name"] = "name must be a string between 1 and 200 characters."

    payload = body.get("payload")
    if payload is not None:
        if not isinstance(payload, str):
            errors["payload"] = "payload must be a JSON string."
        else:
            try:
                json.loads(payload)
            except (json.JSONDecodeError, ValueError):
                errors["payload"] = "payload must be valid JSON if provided."

    if errors:
        return None, errors
    return {"name": name, "payload": payload}, None


ALLOWED_TRANSITION_TARGETS = {"running", "done", "failed"}


def validate_transition(body: dict):
    errors = {}
    status = body.get("status")
    if not status:
        errors["status"] = "status is required."
    elif status not in ALLOWED_TRANSITION_TARGETS:
        errors["status"] = f"status must be one of: {sorted(ALLOWED_TRANSITION_TARGETS)}."

    error_message = body.get("error_message")
    if error_message is not None:
        if not isinstance(error_message, str):
            errors["error_message"] = "error_message must be a string."
        elif len(error_message) > 2000:
            errors["error_message"] = "error_message must be 2000 characters or fewer."

    if errors:
        return None, errors
    return {"status": status, "error_message": error_message}, None


ALLOWED_STATUSES = {"pending", "running", "done", "failed"}


def validate_list_query(args: dict):
    errors = {}
    status = args.get("status")
    if status and status not in ALLOWED_STATUSES:
        errors["status"] = f"status must be one of: {sorted(ALLOWED_STATUSES)}."

    try:
        limit = int(args.get("limit", 50))
        if not (1 <= limit <= 200):
            errors["limit"] = "limit must be between 1 and 200."
    except (ValueError, TypeError):
        errors["limit"] = "limit must be an integer."
        limit = 50

    try:
        offset = int(args.get("offset", 0))
        if offset < 0:
            errors["offset"] = "offset must be >= 0."
    except (ValueError, TypeError):
        errors["offset"] = "offset must be an integer."
        offset = 0

    if errors:
        return None, errors
    return {"status": status, "limit": limit, "offset": offset}, None
