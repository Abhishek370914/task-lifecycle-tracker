"""
Flask application factory and API routes.

Design decisions:
- App factory pattern: makes testing straightforward (pass test config).
- Routes are thin: validate input, call domain, return response.
  No business logic lives in route handlers.
- All errors return JSON with consistent shape: {"error": "..."}.
- HTTP status codes: 400 bad input, 404 not found,
  409 invalid state transition, 422 schema validation failure.
"""
import json
import logging
import os

from flask import Flask, jsonify, request

from models import Database, TaskStatus
from schemas import validate_create_task, validate_list_query, validate_transition

logger = logging.getLogger(__name__)


def create_app(config: dict = None) -> Flask:
    app = Flask(__name__)

    db_path = (config or {}).get("DB_PATH") or os.getenv("DB_PATH", "taskqueue.db")
    db = Database(db_path)

    # Store db on app for test access
    app.db = db

    # --- CORS (manual, no flask-cors needed) ---
    @app.after_request
    def add_cors(response):
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        response.headers["Access-Control-Allow-Methods"] = "GET,POST,PATCH,DELETE,OPTIONS"
        return response

    @app.route("/api/<path:p>", methods=["OPTIONS"])
    @app.route("/api/", methods=["OPTIONS"])
    def options_handler(p=""):
        return "", 204

    # --- Error handlers ---
    @app.errorhandler(404)
    def not_found(_e):
        return jsonify({"error": "Not found"}), 404

    @app.errorhandler(405)
    def method_not_allowed(_e):
        return jsonify({"error": "Method not allowed"}), 405

    @app.errorhandler(Exception)
    def unhandled(e):
        logger.exception("Unhandled exception: %s", e)
        return jsonify({"error": "Internal server error"}), 500

    # --- Health ---
    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok"})

    # --- Tasks ---

    @app.get("/api/tasks")
    def list_tasks():
        params, errors = validate_list_query(request.args)
        if errors:
            return jsonify({"error": errors}), 422

        tasks, total = db.list_tasks(
            status=params["status"],
            limit=params["limit"],
            offset=params["offset"],
        )
        return jsonify({
            "tasks": tasks,
            "total": total,
            "limit": params["limit"],
            "offset": params["offset"],
        })

    @app.post("/api/tasks")
    def create_task():
        body = request.get_json(silent=True) or {}
        data, errors = validate_create_task(body)
        if errors:
            return jsonify({"error": errors}), 422

        task = db.create_task(name=data["name"], payload=data.get("payload"))
        logger.info("Created task id=%s name=%r", task["id"], task["name"])
        return jsonify(task), 201

    @app.get("/api/tasks/<int:task_id>")
    def get_task(task_id):
        task = db.get_task(task_id)
        if task is None:
            return jsonify({"error": f"Task {task_id} not found"}), 404
        return jsonify(task)

    @app.patch("/api/tasks/<int:task_id>/status")
    def transition_task(task_id):
        task = db.get_task(task_id)
        if task is None:
            return jsonify({"error": f"Task {task_id} not found"}), 404

        body = request.get_json(silent=True) or {}
        data, errors = validate_transition(body)
        if errors:
            return jsonify({"error": errors}), 422

        new_status = TaskStatus(data["status"])
        try:
            updated = db.transition_task(
                task_id, new_status, error_message=data.get("error_message")
            )
        except ValueError as e:
            return jsonify({"error": str(e)}), 409

        logger.info("Task id=%s -> status=%s", task_id, new_status.value)
        return jsonify(updated)

    @app.delete("/api/tasks/<int:task_id>")
    def delete_task(task_id):
        deleted = db.delete_task(task_id)
        if not deleted:
            return jsonify({"error": f"Task {task_id} not found"}), 404
        logger.info("Deleted task id=%s", task_id)
        return "", 204

    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    application = create_app()
    application.run(debug=True, port=5000)
