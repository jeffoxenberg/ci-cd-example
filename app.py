#!/usr/bin/env python3
"""A tiny todo app with a JSON API and a static frontend.

Uses only the Python standard library so the container image stays tiny.
Todos are stored in a small SQLite database (path set by DATA_DIR).
"""

import json
import os
import sqlite3
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"))
DB_PATH = os.path.join(DATA_DIR, "todos.db")
PORT = int(os.environ.get("PORT", "8080"))

_lock = threading.Lock()


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    with connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS todos (
                id      TEXT PRIMARY KEY,
                text    TEXT NOT NULL,
                done    INTEGER NOT NULL DEFAULT 0,
                created REAL NOT NULL
            )
            """
        )


def _row(row):
    return {"id": row["id"], "text": row["text"], "done": bool(row["done"]), "created": row["created"]}


def list_todos():
    with _lock, connect() as conn:
        rows = conn.execute("SELECT * FROM todos ORDER BY created, rowid").fetchall()
    return [_row(r) for r in rows]


def create_todo(text):
    text = (text or "").strip()
    if not text:
        return None, "text is required"
    todo = {"id": uuid.uuid4().hex[:8], "text": text[:500], "done": False, "created": time.time()}
    with _lock, connect() as conn:
        conn.execute(
            "INSERT INTO todos (id, text, done, created) VALUES (?, ?, ?, ?)",
            (todo["id"], todo["text"], 0, todo["created"]),
        )
    return todo, None


def update_todo(todo_id, changes):
    with _lock, connect() as conn:
        row = conn.execute("SELECT * FROM todos WHERE id = ?", (todo_id,)).fetchone()
        if row is None:
            return None
        done = row["done"]
        text = row["text"]
        if "done" in changes:
            done = 1 if changes["done"] else 0
        if "text" in changes:
            new_text = str(changes["text"]).strip()
            if new_text:
                text = new_text[:500]
        conn.execute("UPDATE todos SET done = ?, text = ? WHERE id = ?", (done, text, todo_id))
        row = conn.execute("SELECT * FROM todos WHERE id = ?", (todo_id,)).fetchone()
    return _row(row)


def delete_todo(todo_id):
    with _lock, connect() as conn:
        cur = conn.execute("DELETE FROM todos WHERE id = ?", (todo_id,))
    return cur.rowcount > 0


CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}


class Handler(BaseHTTPRequestHandler):
    server_version = "todos/1.0"

    def log_message(self, fmt, *args):  # quieter logs
        print("%s - %s" % (self.address_string(), fmt % args), flush=True)

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, status, text):
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None

    def _path_parts(self):
        path = self.path.split("?", 1)[0]
        return [p for p in path.split("/") if p]

    def _serve_static(self, parts):
        name = parts[1] if len(parts) > 1 else "index.html"
        # Reject anything that could escape the static directory.
        if name not in ("index.html", "app.js", "style.css"):
            return self._send_text(404, "not found")
        full = os.path.join(STATIC_DIR, name)
        if not os.path.isfile(full):
            return self._send_text(404, "not found")
        ext = os.path.splitext(name)[1]
        with open(full, "rb") as fh:
            body = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parts = self._path_parts()
        if not parts:
            return self._serve_static(["static", "index.html"])
        if parts[0] == "healthz":
            return self._send_text(200, "ok")
        if parts[0] == "readyz":
            return self._send_text(200, "ok")
        if parts[0] == "api" and len(parts) == 2 and parts[1] == "todos":
            return self._send_json(200, {"todos": list_todos()})
        if parts[0] == "static":
            return self._serve_static(parts)
        return self._send_text(404, "not found")

    def do_POST(self):
        parts = self._path_parts()
        if parts == ["api", "todos"]:
            data = self._read_json()
            if data is None:
                return self._send_json(400, {"error": "invalid json"})
            todo, err = create_todo(data.get("text"))
            if err:
                return self._send_json(400, {"error": err})
            return self._send_json(201, todo)
        return self._send_text(404, "not found")

    def do_PATCH(self):
        parts = self._path_parts()
        if len(parts) == 3 and parts[:2] == ["api", "todos"]:
            data = self._read_json()
            if data is None:
                return self._send_json(400, {"error": "invalid json"})
            todo = update_todo(parts[2], data)
            if todo is None:
                return self._send_json(404, {"error": "not found"})
            return self._send_json(200, todo)
        return self._send_text(404, "not found")

    def do_DELETE(self):
        parts = self._path_parts()
        if len(parts) == 3 and parts[:2] == ["api", "todos"]:
            if not delete_todo(parts[2]):
                return self._send_json(404, {"error": "not found"})
            return self._send_json(200, {"deleted": parts[2]})
        return self._send_text(404, "not found")


def main():
    init_db()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print("todos listening on :%d" % PORT, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
