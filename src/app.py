"""
High School Management System API

A super simple FastAPI application that allows students to view extracurricular
activities at Mergington High School and teachers to manage registrations.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel

app = FastAPI(title="Mergington High School API",
              description="API for viewing activities and managing registrations")

current_dir = Path(__file__).parent
TEACHERS_FILE = Path(os.environ.get(
    "TEACHERS_FILE", current_dir / "teachers.json"))
PASSWORD_HASH_ITERATIONS = 600_000
SESSION_COOKIE = "teacher_session"
SESSION_MAX_AGE_SECONDS = 8 * 60 * 60
SESSION_SECRET = (
    os.environ.get("SESSION_SECRET") or secrets.token_urlsafe(32)
).encode()
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "false").lower() == "true"


class TeacherLogin(BaseModel):
    username: str
    password: str


def hash_password(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt, PASSWORD_HASH_ITERATIONS)


def load_teachers() -> dict[str, dict[str, str]]:
    try:
        configuration = json.loads(TEACHERS_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=503,
            detail="Teacher accounts are not configured. Run src/create_teacher.py.",
        ) from error
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=503,
            detail="Teacher account configuration could not be read.",
        ) from error

    records = (
        configuration.get("teachers")
        if isinstance(configuration, dict)
        else None
    )
    if not isinstance(records, list):
        raise HTTPException(
            status_code=503,
            detail="Teacher account configuration must contain a teachers list.",
        )

    teachers = {}
    for record in records:
        if not isinstance(record, dict):
            raise HTTPException(
                status_code=503, detail="Invalid teacher account configuration.")
        username = record.get("username")
        salt = record.get("salt")
        password_hash = record.get("password_hash")
        if (
            not isinstance(username, str)
            or not username
            or not isinstance(salt, str)
            or not isinstance(password_hash, str)
        ):
            raise HTTPException(
                status_code=503, detail="Invalid teacher account configuration.")
        try:
            salt_bytes = bytes.fromhex(salt)
            password_hash_bytes = bytes.fromhex(password_hash)
        except ValueError as error:
            raise HTTPException(
                status_code=503, detail="Invalid teacher account configuration."
            ) from error
        if len(salt_bytes) < 16 or len(password_hash_bytes) != 32:
            raise HTTPException(
                status_code=503, detail="Invalid teacher account configuration.")
        teachers[username] = record

    return teachers


def create_session_token(username: str) -> str:
    payload = json.dumps({
        "username": username,
        "expires": int(time.time()) + SESSION_MAX_AGE_SECONDS,
    }).encode()
    encoded_payload = base64.urlsafe_b64encode(payload).rstrip(b"=").decode()
    signature = hmac.new(
        SESSION_SECRET, encoded_payload.encode(), hashlib.sha256).digest()
    encoded_signature = base64.urlsafe_b64encode(signature).rstrip(b"=").decode()
    return f"{encoded_payload}.{encoded_signature}"


def get_current_teacher(request: Request) -> str | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    try:
        encoded_payload, encoded_signature = token.split(".", 1)
        signature = base64.urlsafe_b64decode(
            encoded_signature + "=" * (-len(encoded_signature) % 4))
        expected_signature = hmac.new(
            SESSION_SECRET, encoded_payload.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(signature, expected_signature):
            return None
        payload = json.loads(base64.urlsafe_b64decode(
            encoded_payload + "=" * (-len(encoded_payload) % 4)))
        username = payload["username"]
        if not isinstance(username, str) or payload["expires"] < time.time():
            return None
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        return None

    return username if username in load_teachers() else None


def require_teacher(request: Request) -> str:
    username = get_current_teacher(request)
    if username is None:
        raise HTTPException(status_code=401, detail="Teacher login required")
    return username


@app.post("/auth/login")
def login(credentials: TeacherLogin, response: Response):
    teachers = load_teachers()
    teacher = teachers.get(credentials.username)
    salt = bytes.fromhex(teacher["salt"]) if teacher else bytes(16)
    password_hash = hash_password(credentials.password, salt).hex()
    if not teacher or not hmac.compare_digest(
        password_hash, teacher["password_hash"]
    ):
        raise HTTPException(status_code=401, detail="Invalid username or password")

    response.set_cookie(
        key=SESSION_COOKIE,
        value=create_session_token(credentials.username),
        max_age=SESSION_MAX_AGE_SECONDS,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
    )
    return {"username": credentials.username}


@app.post("/auth/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(
        key=SESSION_COOKIE,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
    )


@app.get("/auth/me")
def current_teacher(request: Request):
    username = get_current_teacher(request)
    return {"authenticated": username is not None, "username": username}


app.mount("/static", StaticFiles(directory=os.path.join(Path(__file__).parent,
          "static")), name="static")

# In-memory activity database
activities = {
    "Chess Club": {
        "description": "Learn strategies and compete in chess tournaments",
        "schedule": "Fridays, 3:30 PM - 5:00 PM",
        "max_participants": 12,
        "participants": ["michael@mergington.edu", "daniel@mergington.edu"]
    },
    "Programming Class": {
        "description": "Learn programming fundamentals and build software projects",
        "schedule": "Tuesdays and Thursdays, 3:30 PM - 4:30 PM",
        "max_participants": 20,
        "participants": ["emma@mergington.edu", "sophia@mergington.edu"]
    },
    "Gym Class": {
        "description": "Physical education and sports activities",
        "schedule": "Mondays, Wednesdays, Fridays, 2:00 PM - 3:00 PM",
        "max_participants": 30,
        "participants": ["john@mergington.edu", "olivia@mergington.edu"]
    },
    "Soccer Team": {
        "description": "Join the school soccer team and compete in matches",
        "schedule": "Tuesdays and Thursdays, 4:00 PM - 5:30 PM",
        "max_participants": 22,
        "participants": ["liam@mergington.edu", "noah@mergington.edu"]
    },
    "Basketball Team": {
        "description": "Practice and play basketball with the school team",
        "schedule": "Wednesdays and Fridays, 3:30 PM - 5:00 PM",
        "max_participants": 15,
        "participants": ["ava@mergington.edu", "mia@mergington.edu"]
    },
    "Art Club": {
        "description": "Explore your creativity through painting and drawing",
        "schedule": "Thursdays, 3:30 PM - 5:00 PM",
        "max_participants": 15,
        "participants": ["amelia@mergington.edu", "harper@mergington.edu"]
    },
    "Drama Club": {
        "description": "Act, direct, and produce plays and performances",
        "schedule": "Mondays and Wednesdays, 4:00 PM - 5:30 PM",
        "max_participants": 20,
        "participants": ["ella@mergington.edu", "scarlett@mergington.edu"]
    },
    "Math Club": {
        "description": "Solve challenging problems and participate in math competitions",
        "schedule": "Tuesdays, 3:30 PM - 4:30 PM",
        "max_participants": 10,
        "participants": ["james@mergington.edu", "benjamin@mergington.edu"]
    },
    "Debate Team": {
        "description": "Develop public speaking and argumentation skills",
        "schedule": "Fridays, 4:00 PM - 5:30 PM",
        "max_participants": 12,
        "participants": ["charlotte@mergington.edu", "henry@mergington.edu"]
    }
}


@app.get("/")
def root():
    return RedirectResponse(url="/static/index.html")


@app.get("/activities")
def get_activities():
    return activities


@app.post("/activities/{activity_name}/signup")
def signup_for_activity(
    activity_name: str, email: str, _teacher: str = Depends(require_teacher)
):
    """Sign up a student for an activity"""
    # Validate activity exists
    if activity_name not in activities:
        raise HTTPException(status_code=404, detail="Activity not found")

    # Get the specific activity
    activity = activities[activity_name]

    # Validate student is not already signed up
    if email in activity["participants"]:
        raise HTTPException(
            status_code=400,
            detail="Student is already signed up"
        )

    # Add student
    activity["participants"].append(email)
    return {"message": f"Signed up {email} for {activity_name}"}


@app.delete("/activities/{activity_name}/unregister")
def unregister_from_activity(
    activity_name: str, email: str, _teacher: str = Depends(require_teacher)
):
    """Unregister a student from an activity"""
    # Validate activity exists
    if activity_name not in activities:
        raise HTTPException(status_code=404, detail="Activity not found")

    # Get the specific activity
    activity = activities[activity_name]

    # Validate student is signed up
    if email not in activity["participants"]:
        raise HTTPException(
            status_code=400,
            detail="Student is not signed up for this activity"
        )

    # Remove student
    activity["participants"].remove(email)
    return {"message": f"Unregistered {email} from {activity_name}"}
