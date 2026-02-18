# Task Queue Manager

A small, well-structured web app for managing background job state.
Tasks move through a lifecycle: `pending → running → done/failed`.

**Stack:** Python + Flask · SQLite · React (single HTML file)

---

## Running it

```bash
# Backend
cd backend
python3 app.py        # starts on http://localhost:5000

# Frontend
# Open frontend/index.html in a browser
# (or: python3 -m http.server 8080 in frontend/, then visit http://localhost:8080)

# Tests
python3 tests/test_api.py
```

No dependencies beyond Flask and stdlib. SQLite database is created on first run.

---

## Key technical decisions

### 1. State machine enforced in the domain layer

The transitions table (`VALID_TRANSITIONS`) and the `validate_transition()` function
live in `models.py`, not in route handlers. This means:

- Any caller (route, test, future CLI) gets the same enforcement
- The DB schema has a matching `CHECK` constraint as a second defense
- Invalid transitions return HTTP 409 with a clear message

Adding a new status or transition requires changing exactly one place:
`VALID_TRANSITIONS` in `models.py`, plus the DB constraint and the tests.

### 2. Layered validation

External input passes through `schemas.py` before reaching domain code.
Routes only call `validate_*` and never inspect raw JSON directly.
This means schema changes (e.g. new fields, new constraints) happen in one file.

### 3. Thin routes

Route handlers do three things: validate input, call domain, return response.
No SQL queries, no business logic in `app.py`. This makes routes easy to read
and keeps domain logic testable without HTTP overhead.

### 4. No external dependencies

Only Flask (+ stdlib) on the backend. This avoids version conflicts and makes
the project runnable anywhere Python 3.10+ is installed. The tradeoff is
slightly more boilerplate in `schemas.py` (no marshmallow) and `models.py`
(no SQLAlchemy). Both files are small enough that this is acceptable.

### 5. Single-file frontend

The React app is a single HTML file with Babel loaded from CDN.
No build step, no `node_modules`. The tradeoff is that it's not production-ready
(Babel in-browser is slow to start), but it's immediately runnable and easy to
inspect.

### 6. App factory pattern

`create_app(config)` accepts a config dict, making it easy to pass `":memory:"`
as the DB path in tests. Each test suite gets a fresh database.

---

## Tradeoffs and weaknesses

| Area | Decision | Tradeoff |
|------|----------|----------|
| DB | SQLite | Simple, zero-config. Doesn't scale past one server. Swap for Postgres by changing the connection string. |
| Validation | Stdlib only | More lines than marshmallow. All in one file, easy to audit. |
| Frontend | Single HTML | No module system, no TypeScript. Fine for demos; not for teams. |
| Concurrency | SQLite WAL mode | Better than default, but still not great under heavy write load. |
| Auth | None | No auth at all. Would add an API key header check in a middleware layer. |
| Pagination | Offset-based | Simpler than cursor-based; inconsistent under concurrent inserts. |
| Error messages | Exposed to client | 500 errors are generic; other error details are intentionally user-visible. |

---

## How to extend

**Add a new status (e.g. `cancelled`):**
1. Add `CANCELLED = "cancelled"` to `TaskStatus` in `models.py`
2. Add transition edges to `VALID_TRANSITIONS`
3. Update the DB `CHECK` constraint in `_init_schema()`
4. Add `"cancelled"` to `ALLOWED_TRANSITION_TARGETS` in `schemas.py`
5. Add tests for the new transitions

**Add a new field (e.g. `priority`):**
1. Add column to `_init_schema()` and the INSERT/SELECT in `models.py`
2. Add validation in `validate_create_task()` in `schemas.py`
3. Add a test for it

**Swap SQLite for Postgres:**
Replace the `Database` class's connection setup. The rest of the code is
standard SQL and won't change.

---

## Project structure

```
taskqueue/
  claude.md             ← AI agent guidance (read this first)
  README.md
  backend/
    app.py              ← Flask app factory + routes (thin)
    models.py           ← Domain: state machine + Database class
    schemas.py          ← Input validation
    tests/
      test_api.py       ← 27 tests covering all behaviors
  frontend/
    index.html          ← React app (single file, no build step)
```

---

## AI usage in this project

Claude was used to:
- Draft the initial structure of `models.py`, `schemas.py`, `app.py`
- Generate the test suite skeleton
- Write the React frontend

What was verified/changed after generation:
- The state machine logic was checked against the product spec manually
- The in-memory SQLite connection-sharing bug (each `connect()` gets a new
  empty DB) was caught during test runs and fixed
- Test assertions were reviewed to ensure they test behavior, not implementation
- The `claude.md` guidance file was written to prevent common AI mistakes
  in future sessions (especially: adding business logic to routes)
