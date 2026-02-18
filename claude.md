# claude.md — AI Agent Guidance for Task Queue Manager

This file tells AI coding assistants how to work safely in this codebase.
Read it before making any changes.

---

## What this project is

A small Flask + SQLite + React app for managing background job state.
Tasks move through a state machine: `pending → running → done/failed`.

The evaluation criteria prioritize **correctness and resilience over features**.
Write less, write better.

---

## Architecture boundaries

```
frontend/index.html     ← React UI (single file, no build step)
backend/
  models.py             ← Domain layer: state machine + Database class
  schemas.py            ← Validation layer: validate_* functions
  app.py                ← Routes: thin handlers only, no business logic
  tests/test_api.py     ← Tests: must all pass before any change ships
```

### Non-negotiable boundary rules

1. **Business logic belongs in `models.py`**, not in routes.
   - The state machine (`VALID_TRANSITIONS`, `validate_transition`) must not move.
   - Adding a new status? Update `VALID_TRANSITIONS` first, then the DB CHECK constraint.

2. **All external input passes through `schemas.py`**.
   - Routes call `validate_*` before doing anything else.
   - Never trust `request.get_json()` directly.

3. **Routes stay thin** — no SQL, no state machine logic, no business rules.

4. **Tests must pass** before committing. Run: `python3 tests/test_api.py`

---

## State machine (core invariant)

```
PENDING  →  RUNNING   (start processing)
PENDING  →  FAILED    (rejected before start)
RUNNING  →  DONE      (success)
RUNNING  →  FAILED    (error)
DONE     →  (nothing) ← terminal
FAILED   →  (nothing) ← terminal
```

**Do not add transitions without updating this table and the tests.**

If a caller tries an invalid transition, return HTTP 409.

---

## Adding a new field to tasks

1. Add column to `_init_schema()` in `Database.__init__`
2. Add to INSERT in `create_task()`
3. Add to UPDATE if it can change
4. Add to SELECT / `dict(row)` return
5. Add validation in `schemas.py` if it's user-supplied
6. Add a test for the new field
7. Do NOT touch existing fields unless required

---

## What NOT to do

- Do not add business logic to route handlers
- Do not introduce ORMs or new frameworks without approval
- Do not change the state machine without updating tests
- Do not add `VALID_TRANSITIONS` shortcuts (e.g. done → pending "to retry") without explicit discussion — this breaks idempotency assumptions
- Do not store secrets or credentials in source files
- Do not remove the DB-level CHECK constraint on `status`
- Do not catch `ValueError` from `validate_transition` and silently ignore it

---

## Testing rules

- Every new route needs at least one test per HTTP status code it can return
- State machine: test every edge in `VALID_TRANSITIONS` (valid paths) and the illegal ones
- Schema validation: test missing fields, wrong types, boundary values

Run all tests: `cd backend && python3 tests/test_api.py`
Expected: `OK` with all tests passing.

---

## Error response format

All errors must use this shape:
```json
{"error": "Human-readable message or {field: message} dict"}
```

HTTP status codes:
- `422` — schema validation failed (wrong input shape)
- `409` — valid input but illegal state transition
- `404` — resource not found
- `500` — unexpected server error (log it, don't expose details)

---

## Reviewing AI-generated code

Before accepting any AI suggestion, check:
1. Does it add logic to a route that belongs in `models.py`?
2. Does it skip input validation?
3. Does it touch the state machine without updating tests?
4. Does it introduce a new dependency? (Only stdlib + Flask allowed without discussion)
5. Does it handle errors, or does it swallow them?

When in doubt, keep it simple. A 10-line addition that does one thing clearly
beats a 50-line addition that's clever.
