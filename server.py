#!/usr/bin/env python3
"""
NexusOS Unified Sync Server
Zero-dependency Python HTTP + JSON API server for syncing:
- nexusos_command_center_media_portal.html (Main Portal: /)
- nexusos_admin_studio_master_control_panel.html (Admin Studio: /admin)
"""

import json
import os
import threading
import time
import urllib.parse
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "nexus_db.json")
PORT = int(os.environ.get("PORT", 8080))

DB_LOCK = threading.Lock()


def default_db():
    return {
        "nexus_messages": [],
        "nexus_announcements": [],
        "nexus_media": [],
        "nexus_system_status": {
            "mode": "Online",
            "banner": "All NexusOS systems operational.",
            "updatedAtMs": int(time.time() * 1000),
        },
    }


def read_db():
    with DB_LOCK:
        if not os.path.exists(DB_PATH):
            data = default_db()
            with open(DB_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            return data
        try:
            with open(DB_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            base = default_db()
            base.update(data)
            return base
        except Exception:
            return default_db()


def write_db(data):
    with DB_LOCK:
        tmp_path = DB_PATH + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, DB_PATH)


class NexusHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def log_message(self, format, *args):
        # Quiet static polling logs so terminal stays clean
        if len(args) >= 1 and "/api/sync" in str(args[0]):
            return
        super().log_message(format, *args)

    def send_json(self, payload, status=HTTPStatus.OK):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def read_json_body(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_OPTIONS(self):
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/":
            self.path = "/nexusos_command_center_media_portal.html"
            return super().do_GET()
        if path in ("/admin", "/admin/"):
            self.path = "/nexusos_admin_studio_master_control_panel.html"
            return super().do_GET()

        if path == "/api/sync":
            data = read_db()
            return self.send_json(data)

        return super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            body = self.read_json_body()
        except Exception:
            return self.send_json({"ok": False, "error": "Invalid JSON"}, HTTPStatus.BAD_REQUEST)

        now_ms = int(time.time() * 1000)
        db = read_db()

        if path == "/api/messages":
            item = {
                "id": body.get("id") or f"msg_{now_ms}",
                "visitorId": body.get("visitorId", ""),
                "uid": body.get("uid", "anon"),
                "name": body.get("name", "Visitor"),
                "email": body.get("email", ""),
                "subject": body.get("subject", "General"),
                "message": body.get("message", ""),
                "status": body.get("status", "Pending"),
                "reply": body.get("reply", ""),
                "repliedAtMs": body.get("repliedAtMs"),
                "createdAtMs": body.get("createdAtMs") or now_ms,
            }
            db["nexus_messages"].insert(0, item)
            write_db(db)
            return self.send_json({"ok": True, "item": item}, HTTPStatus.CREATED)

        if path == "/api/announcements":
            item = {
                "id": body.get("id") or f"ann_{now_ms}",
                "tag": body.get("tag", "UPDATE"),
                "title": body.get("title", ""),
                "body": body.get("body", ""),
                "createdAtMs": body.get("createdAtMs") or now_ms,
            }
            db["nexus_announcements"].insert(0, item)
            write_db(db)
            return self.send_json({"ok": True, "item": item}, HTTPStatus.CREATED)

        if path == "/api/media":
            item = {
                "id": body.get("id") or f"med_{now_ms}",
                "mediaType": body.get("mediaType", "audio"),
                "title": body.get("title", "Untitled"),
                "subtitle": body.get("subtitle", "Nexus Admin"),
                "artist": body.get("artist") or body.get("subtitle", "Nexus Admin"),
                "meta": body.get("meta") or body.get("subtitle", "Admin Studio Broadcast"),
                "url": body.get("url", ""),
                "createdAtMs": body.get("createdAtMs") or now_ms,
            }
            db["nexus_media"].insert(0, item)
            write_db(db)
            return self.send_json({"ok": True, "item": item}, HTTPStatus.CREATED)

        return self.send_json({"ok": False, "error": "Not found"}, HTTPStatus.NOT_FOUND)

    def do_PATCH(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            body = self.read_json_body()
        except Exception:
            return self.send_json({"ok": False, "error": "Invalid JSON"}, HTTPStatus.BAD_REQUEST)

        if path.startswith("/api/messages/"):
            msg_id = urllib.parse.unquote(path[len("/api/messages/"):])
            db = read_db()
            for item in db["nexus_messages"]:
                if item.get("id") == msg_id:
                    if "status" in body:
                        item["status"] = body["status"]
                    if "reply" in body:
                        item["reply"] = body["reply"]
                        item["repliedAtMs"] = body.get("repliedAtMs") or int(time.time() * 1000)
                    write_db(db)
                    return self.send_json({"ok": True, "item": item})
            return self.send_json({"ok": False, "error": "Message not found"}, HTTPStatus.NOT_FOUND)

        return self.send_json({"ok": False, "error": "Not found"}, HTTPStatus.NOT_FOUND)

    def do_PUT(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            body = self.read_json_body()
        except Exception:
            return self.send_json({"ok": False, "error": "Invalid JSON"}, HTTPStatus.BAD_REQUEST)

        if path == "/api/system-status":
            db = read_db()
            db["nexus_system_status"] = {
                "mode": body.get("mode", "Online"),
                "banner": body.get("banner", ""),
                "updatedAtMs": int(time.time() * 1000),
            }
            write_db(db)
            return self.send_json({"ok": True, "status": db["nexus_system_status"]})

        return self.send_json({"ok": False, "error": "Not found"}, HTTPStatus.NOT_FOUND)

    def do_DELETE(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        db = read_db()

        if path.startswith("/api/messages/"):
            item_id = urllib.parse.unquote(path[len("/api/messages/"):])
            db["nexus_messages"] = [m for m in db["nexus_messages"] if m.get("id") != item_id]
            write_db(db)
            return self.send_json({"ok": True})

        if path.startswith("/api/announcements/"):
            item_id = urllib.parse.unquote(path[len("/api/announcements/"):])
            db["nexus_announcements"] = [a for a in db["nexus_announcements"] if a.get("id") != item_id]
            write_db(db)
            return self.send_json({"ok": True})

        if path.startswith("/api/media/"):
            item_id = urllib.parse.unquote(path[len("/api/media/"):])
            db["nexus_media"] = [m for m in db["nexus_media"] if m.get("id") != item_id]
            write_db(db)
            return self.send_json({"ok": True})

        return self.send_json({"ok": False, "error": "Not found"}, HTTPStatus.NOT_FOUND)


def main():
    read_db()  # Ensure nexus_db.json exists on startup
    server = ThreadingHTTPServer(("0.0.0.0", PORT), NexusHandler)
    print(f"NexusOS Sync Server running on http://localhost:{PORT}")
    print(f"  -> Main Website : http://localhost:{PORT}/")
    print(f"  -> Admin Panel  : http://localhost:{PORT}/admin")
    print(f"  -> Database File: {DB_PATH}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down NexusOS Sync Server...")
        server.server_close()


if __name__ == "__main__":
    main()
