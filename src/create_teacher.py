"""Add a teacher account to the local, git-ignored teachers.json file."""

import getpass
import json
import os
import secrets

from app import TEACHERS_FILE, hash_password


def main():
    username = input("Teacher username: ").strip()
    if not username:
        raise SystemExit("Username cannot be empty.")

    password = getpass.getpass("Teacher password: ")
    if not password:
        raise SystemExit("Password cannot be empty.")
    if password != getpass.getpass("Confirm password: "):
        raise SystemExit("Passwords do not match.")

    if TEACHERS_FILE.exists():
        try:
            configuration = json.loads(TEACHERS_FILE.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise SystemExit(f"Could not read {TEACHERS_FILE}: {error}") from error
    else:
        configuration = {"teachers": []}

    teachers = configuration.get("teachers") if isinstance(configuration, dict) else None
    if not isinstance(teachers, list):
        raise SystemExit(f"{TEACHERS_FILE} must contain a teachers list.")
    if any(
        isinstance(teacher, dict) and teacher.get("username") == username
        for teacher in teachers
    ):
        raise SystemExit(f"Teacher {username!r} already exists.")

    salt = secrets.token_bytes(16)
    teachers.append({
        "username": username,
        "salt": salt.hex(),
        "password_hash": hash_password(password, salt).hex(),
    })
    try:
        file_descriptor = os.open(
            TEACHERS_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as teacher_file:
            teacher_file.write(json.dumps(configuration, indent=2) + "\n")
        TEACHERS_FILE.chmod(0o600)
    except OSError as error:
        raise SystemExit(f"Could not write {TEACHERS_FILE}: {error}") from error

    print(f"Added teacher {username!r} to {TEACHERS_FILE}.")


if __name__ == "__main__":
    main()
