"""
Tests for the Task Queue Manager API.

Test philosophy:
- Each test covers one behavior.
- Tests use an in-memory SQLite DB (`:memory:`) — fast and isolated.
- State machine transitions are tested exhaustively (core invariant).
- Schema validation tests ensure the interface safety layer holds.
"""
import sys
import os
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app


def make_client():
    app = create_app({"DB_PATH": ":memory:"})
    app.config["TESTING"] = True
    return app.test_client(), app


class TestHealth(unittest.TestCase):
    def setUp(self):
        self.client, _ = make_client()

    def test_health(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["status"], "ok")


class TestCreateTask(unittest.TestCase):
    def setUp(self):
        self.client, _ = make_client()

    def test_create_minimal(self):
        r = self.client.post("/api/tasks", json={"name": "send-email"})
        self.assertEqual(r.status_code, 201)
        body = r.get_json()
        self.assertEqual(body["name"], "send-email")
        self.assertEqual(body["status"], "pending")
        self.assertIsNotNone(body["id"])

    def test_create_with_payload(self):
        r = self.client.post("/api/tasks", json={"name": "resize", "payload": '{"w":800}'})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()["payload"], '{"w":800}')

    def test_missing_name(self):
        r = self.client.post("/api/tasks", json={})
        self.assertEqual(r.status_code, 422)
        self.assertIn("name", r.get_json()["error"])

    def test_empty_name(self):
        r = self.client.post("/api/tasks", json={"name": ""})
        self.assertEqual(r.status_code, 422)

    def test_name_too_long(self):
        r = self.client.post("/api/tasks", json={"name": "x" * 201})
        self.assertEqual(r.status_code, 422)

    def test_payload_not_valid_json(self):
        r = self.client.post("/api/tasks", json={"name": "x", "payload": "not-json"})
        self.assertEqual(r.status_code, 422)
        self.assertIn("payload", r.get_json()["error"])


class TestListTasks(unittest.TestCase):
    def setUp(self):
        self.client, _ = make_client()

    def test_empty(self):
        r = self.client.get("/api/tasks")
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertEqual(body["tasks"], [])
        self.assertEqual(body["total"], 0)

    def test_returns_all(self):
        self.client.post("/api/tasks", json={"name": "a"})
        self.client.post("/api/tasks", json={"name": "b"})
        r = self.client.get("/api/tasks")
        self.assertEqual(r.get_json()["total"], 2)

    def test_filter_by_status(self):
        t = self.client.post("/api/tasks", json={"name": "a"}).get_json()
        self.client.post("/api/tasks", json={"name": "b"})
        self.client.patch(f"/api/tasks/{t['id']}/status", json={"status": "running"})

        r = self.client.get("/api/tasks?status=running")
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["tasks"][0]["status"], "running")

    def test_invalid_status_filter(self):
        r = self.client.get("/api/tasks?status=bogus")
        self.assertEqual(r.status_code, 422)

    def test_pagination(self):
        for i in range(5):
            self.client.post("/api/tasks", json={"name": f"task-{i}"})
        r = self.client.get("/api/tasks?limit=2&offset=0")
        self.assertEqual(len(r.get_json()["tasks"]), 2)
        self.assertEqual(r.get_json()["total"], 5)

    def test_invalid_limit(self):
        r = self.client.get("/api/tasks?limit=abc")
        self.assertEqual(r.status_code, 422)


class TestGetTask(unittest.TestCase):
    def setUp(self):
        self.client, _ = make_client()

    def test_get_existing(self):
        created = self.client.post("/api/tasks", json={"name": "fetch-me"}).get_json()
        r = self.client.get(f"/api/tasks/{created['id']}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["name"], "fetch-me")

    def test_get_not_found(self):
        r = self.client.get("/api/tasks/9999")
        self.assertEqual(r.status_code, 404)


class TestStateMachine(unittest.TestCase):
    """
    Exhaustive state machine tests.
    These are the most important tests — they verify correctness of the core invariant.
    """

    def setUp(self):
        self.client, _ = make_client()

    def _make_task(self):
        return self.client.post("/api/tasks", json={"name": "x"}).get_json()

    def _advance(self, task_id, *statuses):
        for s in statuses:
            self.client.patch(f"/api/tasks/{task_id}/status", json={"status": s})

    # --- Valid transitions ---

    def test_pending_to_running(self):
        t = self._make_task()
        r = self.client.patch(f"/api/tasks/{t['id']}/status", json={"status": "running"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["status"], "running")

    def test_running_to_done(self):
        t = self._make_task()
        self._advance(t["id"], "running")
        r = self.client.patch(f"/api/tasks/{t['id']}/status", json={"status": "done"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["status"], "done")

    def test_running_to_failed_with_message(self):
        t = self._make_task()
        self._advance(t["id"], "running")
        r = self.client.patch(
            f"/api/tasks/{t['id']}/status",
            json={"status": "failed", "error_message": "timeout"},
        )
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertEqual(body["status"], "failed")
        self.assertEqual(body["error_message"], "timeout")

    def test_pending_to_failed(self):
        t = self._make_task()
        r = self.client.patch(f"/api/tasks/{t['id']}/status", json={"status": "failed"})
        self.assertEqual(r.status_code, 200)

    # --- Invalid transitions (must be rejected with 409) ---

    def test_pending_cannot_go_to_done(self):
        t = self._make_task()
        r = self.client.patch(f"/api/tasks/{t['id']}/status", json={"status": "done"})
        self.assertEqual(r.status_code, 409)

    def test_done_is_terminal(self):
        t = self._make_task()
        self._advance(t["id"], "running", "done")
        for target in ["running", "failed", "done"]:
            r = self.client.patch(f"/api/tasks/{t['id']}/status", json={"status": target})
            self.assertEqual(r.status_code, 409, f"done -> {target} should be 409")

    def test_failed_is_terminal(self):
        t = self._make_task()
        self._advance(t["id"], "running", "failed")
        for target in ["running", "done", "failed"]:
            r = self.client.patch(f"/api/tasks/{t['id']}/status", json={"status": target})
            self.assertEqual(r.status_code, 409, f"failed -> {target} should be 409")

    # --- Schema validation ---

    def test_invalid_status_value(self):
        t = self._make_task()
        r = self.client.patch(f"/api/tasks/{t['id']}/status", json={"status": "exploded"})
        self.assertEqual(r.status_code, 422)

    def test_missing_status(self):
        t = self._make_task()
        r = self.client.patch(f"/api/tasks/{t['id']}/status", json={})
        self.assertEqual(r.status_code, 422)

    def test_transition_nonexistent_task(self):
        r = self.client.patch("/api/tasks/9999/status", json={"status": "running"})
        self.assertEqual(r.status_code, 404)


class TestDeleteTask(unittest.TestCase):
    def setUp(self):
        self.client, _ = make_client()

    def test_delete_existing(self):
        t = self.client.post("/api/tasks", json={"name": "delete-me"}).get_json()
        r = self.client.delete(f"/api/tasks/{t['id']}")
        self.assertEqual(r.status_code, 204)
        self.assertEqual(self.client.get(f"/api/tasks/{t['id']}").status_code, 404)

    def test_delete_not_found(self):
        r = self.client.delete("/api/tasks/9999")
        self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
