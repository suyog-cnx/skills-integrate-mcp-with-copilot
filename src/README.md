# Mergington High School Activities API

A super simple FastAPI application that allows students to view extracurricular activities and teachers to manage registrations.

## Features

- View all available extracurricular activities
- Teacher-only student signup and unregister actions
- Teacher login with hashed passwords and signed sessions

## Getting Started

1. Install the dependencies:

   ```
   pip install fastapi uvicorn
   ```

2. Create a teacher account. The password is stored as a salted hash in a
   local file that Git ignores:

   ```
   python src/create_teacher.py
   ```

3. Start the application from the repository root:

   ```
   uvicorn src.app:app --reload
   ```

4. Open your browser and go to:
   - API documentation: http://localhost:8000/docs
   - Alternative documentation: http://localhost:8000/redoc

## API Endpoints

| Method | Endpoint                                                          | Description                                                               |
| ------ | ----------------------------------------------------------------- | ------------------------------------------------------------------------- |
| GET    | `/activities`                                                     | Get all activities and their current participants                         |
| GET    | `/auth/me`                                                        | Check whether the current browser session is authenticated as a teacher   |
| POST   | `/auth/login`                                                     | Log in with a teacher username and password                               |
| POST   | `/auth/logout`                                                    | End the current teacher session                                           |
| POST   | `/activities/{activity_name}/signup?email=student@mergington.edu` | Add a student to an activity (teacher login required)                     |
| DELETE | `/activities/{activity_name}/unregister?email=student@mergington.edu` | Remove a student from an activity (teacher login required)             |

For deployments served over HTTPS, set `COOKIE_SECURE=true` and provide a
persistent random `SESSION_SECRET` environment variable. Sessions expire after
eight hours. Students can still view activities and rosters without logging in.

## Data Model

The application uses a simple data model with meaningful identifiers:

1. **Activities** - Uses activity name as identifier:

   - Description
   - Schedule
   - Maximum number of participants allowed
   - List of student emails who are signed up

2. **Students** - Uses email as identifier:
   - Name
   - Grade level

All data is stored in memory, which means data will be reset when the server restarts.
