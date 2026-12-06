import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote, urlencode

from src import app as app_module


def request(method, path, body=None, cookie=None):
    async def perform_request():
        request_body = json.dumps(body).encode() if body is not None else b""
        request_received = False
        response_messages = []
        headers = [(b"host", b"testserver")]
        if body is not None:
            headers.append((b"content-type", b"application/json"))
        if cookie:
            headers.append((b"cookie", cookie.encode()))

        async def receive():
            nonlocal request_received
            if request_received:
                return {"type": "http.disconnect"}
            request_received = True
            return {
                "type": "http.request",
                "body": request_body,
                "more_body": False,
            }

        async def send(message):
            response_messages.append(message)

        raw_path, _, query = path.partition("?")
        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": unquote(raw_path),
            "raw_path": raw_path.encode(),
            "query_string": query.encode(),
            "root_path": "",
            "headers": headers,
            "client": ("testclient", 50000),
            "server": ("testserver", 80),
            "state": {},
            "extensions": {},
        }
        await app_module.app(scope, receive, send)
        start = next(
            message for message in response_messages
            if message["type"] == "http.response.start"
        )
        response_body = b"".join(
            message.get("body", b"")
            for message in response_messages
            if message["type"] == "http.response.body"
        )
        response_headers = {
            key.decode().lower(): value.decode()
            for key, value in start["headers"]
        }
        return start["status"], response_headers, response_body

    return asyncio.run(perform_request())


class TeacherAuthTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.teachers_file = Path(self.temp_dir.name) / "teachers.json"
        self.original_teachers_file = app_module.TEACHERS_FILE
        app_module.TEACHERS_FILE = self.teachers_file
        self.activity = app_module.activities["Chess Club"]
        self.original_participants = list(self.activity["participants"])
        salt = b"test-teacher-salt"
        self.teachers_file.write_text(json.dumps({
            "teachers": [{
                "username": "teacher",
                "salt": salt.hex(),
                "password_hash": app_module.hash_password("correct horse", salt).hex(),
            }],
        }), encoding="utf-8")

    def tearDown(self):
        self.activity["participants"] = self.original_participants
        app_module.TEACHERS_FILE = self.original_teachers_file
        self.temp_dir.cleanup()

    def login(self):
        status, headers, _ = request(
            "POST",
            "/auth/login",
            {"username": "teacher", "password": "correct horse"},
        )
        self.assertEqual(status, 200)
        return headers["set-cookie"].split(";", 1)[0]

    def test_public_roster_and_mutations_require_teacher_login(self):
        status, _, body = request("GET", "/activities")
        self.assertEqual(status, 200)
        self.assertIn(b"Chess Club", body)

        signup_url = "/activities/Chess%20Club/signup?" + urlencode({
            "email": "new-student@mergington.edu",
        })
        status, _, _ = request("POST", signup_url)
        self.assertEqual(status, 401)
        self.assertNotIn("new-student@mergington.edu", self.activity["participants"])

        unregister_url = "/activities/Chess%20Club/unregister?" + urlencode({
            "email": self.original_participants[0],
        })
        status, _, _ = request("DELETE", unregister_url)
        self.assertEqual(status, 401)
        self.assertEqual(self.activity["participants"], self.original_participants)

    def test_teacher_can_manage_roster_and_logout(self):
        cookie = self.login()
        status, _, body = request("GET", "/auth/me", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {
            "authenticated": True,
            "username": "teacher",
        })

        signup_url = "/activities/Chess%20Club/signup?" + urlencode({
            "email": "new-student@mergington.edu",
        })
        status, _, _ = request("POST", signup_url, cookie=cookie)
        self.assertEqual(status, 200)
        self.assertIn("new-student@mergington.edu", self.activity["participants"])

        unregister_url = "/activities/Chess%20Club/unregister?" + urlencode({
            "email": "new-student@mergington.edu",
        })
        status, _, _ = request("DELETE", unregister_url, cookie=cookie)
        self.assertEqual(status, 200)
        self.assertNotIn("new-student@mergington.edu", self.activity["participants"])

        status, headers, _ = request("POST", "/auth/logout", cookie=cookie)
        self.assertEqual(status, 204)
        self.assertIn("max-age=0", headers["set-cookie"].lower())

    def test_invalid_credentials_are_rejected(self):
        status, _, body = request(
            "POST",
            "/auth/login",
            {"username": "teacher", "password": "wrong password"},
        )
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(body)["detail"], "Invalid username or password")


if __name__ == "__main__":
    unittest.main()
