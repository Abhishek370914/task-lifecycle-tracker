# agents.md — Coding Standards for AI Agents

This file defines constraints and coding standards for AI coding agents
working in this repository. See also: `claude.md` for architecture rules.

---

## Response format contract

Every API response follows one of two shapes:

**Success:**
```json
{ "field": value, ... }
```

**Error:**
```json
{ "error": "string or {field: message} object" }
```

Never return `{"message": ...}` or `{"detail": ...}` or any other shape.
Adding a new error response? Use `{"error": "..."}`. Always.

---

## HTTP status codes — when to use each

| Code | When |
|------|------|
| 200  | Successful GET or PATCH |
| 201  | Successful POST (resource created) |
| 204  | Successful DELETE (no body) |
| 404  | Resource not found |
| 409  | Request is valid but conflicts with current state (invalid transition) |
| 422  | Request body fails schema validation |
| 500  | Unexpected server error (never expose stack traces) |

---

## Naming conventions

- Python: `snake_case` for everything
- SQL: `snake_case` for table and column names
- API routes: `/api/resources` (plural noun) and `/api/resources/:id/action` for sub-resources
- Test methods: `test_<what>_<expected_outcome>` e.g. `test_create_task_missing_name`

---

## SQL rules

- Always use parameterized queries (`?` placeholders). Never f-string SQL values.
- Always test with `:memory:` databases. Never leave test artifacts on disk.
- Schema changes go in `_init_schema()`. Never alter tables in route handlers.

---

## Validation rules

- Validate presence before type before constraints
- Return all field errors at once (not just the first one)
- Use the exact field name as the key in error dicts

---

## Test rules

- One behavior per test method
- Tests are black-box: test HTTP in, HTTP out. Don't assert on DB internals.
- All tests must be runnable with `python3 tests/test_api.py` (no external runner)
- Do not use `@unittest.skip` without a comment explaining why and when to remove it

---

## What to do when you're unsure

1. Read `claude.md` again
2. Check if there's an existing test that covers the behavior
3. If adding new behavior: write the test first, then the code
4. If changing existing behavior: update the test first, verify it fails, then fix the code
5. When in doubt, do less. A smaller correct change beats a larger uncertain one.
