"""CBSE Exam Tracker: Flask backend.

Run:  python app.py      then open http://127.0.0.1:5000
"""
import os
import re
import secrets
import sqlite3
import time
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

from flask import Flask, g, jsonify, render_template, request, session
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

import cbse_data
import database
from database import get_db
from planner import build_plan

BASE = Path(__file__).resolve().parent
IST = timezone(timedelta(hours=5, minutes=30))
HASH_METHOD = "pbkdf2:sha256:600000"
EXAM_TYPES = ("Board", "Pre-board", "Practical", "Unit test")
DATE_CATEGORIES = ("Practical", "Admit card", "Pre-board", "Result", "Other")
MAX_FAILED_LOGINS = 5
LOCK_SECONDS = 15 * 60
# Per-student caps stop one account from filling the disk.
LIMITS = {"exams": 200, "my_dates": 200, "subjects": 20, "chapters": 100}


class BadInput(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def today_ist():
    return datetime.now(IST).date()


def load_secret(data_dir):
    """Create the session signing key once and reuse it after restarts."""
    path = data_dir / "secret_key"
    if not path.exists():
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as handle:
            handle.write(secrets.token_hex(32))
    return path.read_text().strip()


# ---------- input validation ----------

def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise BadInput("Send the form data as JSON.")
    return data


def text(data, key, label, limit=80, required=True):
    value = data.get(key, "")
    if not isinstance(value, str):
        raise BadInput(f"{label} must be text.")
    value = value.strip()
    if required and not value:
        raise BadInput(f"Please enter the {label.lower()}.")
    if len(value) > limit:
        raise BadInput(f"{label} must be at most {limit} characters.")
    return value


def date_value(data, key, label):
    value = text(data, key, label, 10)
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError
        parsed = date.fromisoformat(value)
    except ValueError:
        raise BadInput(f"{label} is not a valid date.") from None
    if not 2020 <= parsed.year <= 2100:
        raise BadInput(f"{label} is out of range.")
    return value


def time_value(data, key, label):
    value = text(data, key, label, 5)
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
        raise BadInput(f"{label} is not a valid time.")
    return value


def choice(data, key, label, options):
    value = data.get(key)
    if value not in options:
        raise BadInput(f"Please choose a valid {label.lower()}.")
    return value


def class_value(data):
    value = data.get("class_level")
    if value not in (10, 12):
        raise BadInput("Choose class 10 or class 12.")
    return value


def check_limit(kind, count, adding=1):
    if count + adding > LIMITS[kind]:
        raise BadInput(f"Limit reached ({LIMITS[kind]}). Delete some old entries first.")


# ---------- app ----------

def create_app(data_dir=None):
    data_dir = Path(data_dir or os.environ.get("TRACKER_DATA_DIR") or BASE / "data")
    data_dir.mkdir(parents=True, exist_ok=True)

    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=load_secret(data_dir),
        DATABASE=str(data_dir / "tracker.db"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_SECURE=os.environ.get("TRACKER_HTTPS") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(days=7),
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    database.init_db(app.config["DATABASE"])
    app.teardown_appcontext(database.close_db)
    dummy_hash = generate_password_hash("not-a-real-password", HASH_METHOD)

    @app.before_request
    def csrf_protect():
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            sent = request.headers.get("X-CSRF-Token", "")
            expected = session.get("csrf", "")
            if not expected or not secrets.compare_digest(sent.encode(), expected.encode()):
                raise BadInput("Your session expired. Refresh the page and try again.", 403)

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        if app.config["SESSION_COOKIE_SECURE"]:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.errorhandler(BadInput)
    def bad_input(error):
        return jsonify(error=str(error)), error.status

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error=error.description), error.code

    def current_user():
        if "uid" not in session:
            return None
        user = get_db().execute("SELECT * FROM users WHERE id = ?", (session["uid"],)).fetchone()
        if user is None or user["session_version"] != session.get("ver"):
            return None
        return user

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            g.user = current_user()
            if g.user is None:
                raise BadInput("Please log in.", 401)
            return view(*args, **kwargs)
        return wrapped

    def start_session(user):
        session.clear()  # new session on login prevents session fixation
        session.permanent = True
        session["uid"] = user["id"]
        session["ver"] = user["session_version"]
        session["csrf"] = secrets.token_hex(32)

    def me_payload():
        session.setdefault("csrf", secrets.token_hex(32))
        user = current_user()
        return jsonify(
            csrf=session["csrf"],
            today=today_ist().isoformat(),
            user={"username": user["username"], "class_level": user["class_level"]} if user else None,
        )

    def owned(table, row_id):
        # `table` is always a constant from this file, never user input.
        row = get_db().execute(
            f"SELECT * FROM {table} WHERE id = ? AND user_id = ?", (row_id, g.user["id"])).fetchone()
        if row is None:
            raise BadInput("Not found.", 404)
        return row

    def count(table):
        return get_db().execute(
            f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (g.user["id"],)).fetchone()[0]

    def user_exams():
        return [dict(r) for r in get_db().execute(
            "SELECT id, subject, exam_type, exam_date, exam_time, notes FROM exams "
            "WHERE user_id = ? ORDER BY exam_date, exam_time", (g.user["id"],))]

    def user_subjects():
        db = get_db()
        subjects = [dict(r) for r in db.execute(
            "SELECT id, name, study_time, minutes, target_date FROM subjects "
            "WHERE user_id = ? ORDER BY study_time, name", (g.user["id"],))]
        for s in subjects:
            s["chapters"] = [dict(r) for r in db.execute(
                "SELECT id, title, done_on FROM chapters WHERE subject_id = ? ORDER BY id", (s["id"],))]
            done = sum(1 for c in s["chapters"] if c["done_on"])
            s["progress"] = round(100 * done / len(s["chapters"])) if s["chapters"] else 0
        return subjects

    @app.get("/")
    def index():
        return render_template("index.html")

    # ----- accounts -----

    @app.get("/api/me")
    def me():
        return me_payload()

    @app.post("/api/register")
    def register():
        data = body()
        username = text(data, "username", "Username", 30)
        if not re.fullmatch(r"[A-Za-z0-9_.]{3,30}", username):
            raise BadInput("Username: 3 to 30 letters, numbers, dots or underscores.")
        password = data.get("password")
        if not isinstance(password, str) or not 8 <= len(password) <= 128:
            raise BadInput("Password must be 8 to 128 characters.")
        level = class_value(data)
        db = get_db()
        try:
            with db:
                cursor = db.execute(
                    "INSERT INTO users (username, password_hash, class_level) VALUES (?, ?, ?)",
                    (username, generate_password_hash(password, HASH_METHOD), level))
        except sqlite3.IntegrityError:
            raise BadInput("That username is taken.", 409) from None
        start_session(db.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone())
        return me_payload(), 201

    @app.post("/api/login")
    def login():
        data = body()
        username = text(data, "username", "Username", 30)
        password = data.get("password")
        if not isinstance(password, str) or len(password) > 128:
            raise BadInput("Wrong username or password.", 401)
        db = get_db()
        key = f"{request.remote_addr}|{username.lower()}"
        now = time.time()
        with db:
            db.execute("DELETE FROM login_attempts WHERE attempted_at < ?", (now - LOCK_SECONDS,))
        failed = db.execute("SELECT COUNT(*) FROM login_attempts WHERE key = ?", (key,)).fetchone()[0]
        if failed >= MAX_FAILED_LOGINS:
            raise BadInput("Too many wrong attempts. Try again in 15 minutes.", 429)
        user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        # Hash even for unknown users so response time does not reveal who exists.
        valid = check_password_hash(user["password_hash"] if user else dummy_hash, password)
        if not (user and valid):
            with db:
                db.execute("INSERT INTO login_attempts VALUES (?, ?)", (key, now))
            raise BadInput("Wrong username or password.", 401)
        with db:
            db.execute("DELETE FROM login_attempts WHERE key = ?", (key,))
        start_session(user)
        return me_payload()

    @app.post("/api/logout")
    def logout():
        session.clear()
        return me_payload()

    @app.patch("/api/me")
    @login_required
    def update_me():
        level = class_value(body())
        with get_db() as db:
            db.execute("UPDATE users SET class_level = ? WHERE id = ?", (level, g.user["id"]))
        return me_payload()

    # ----- exams -----

    def exam_fields(data):
        return (text(data, "subject", "Subject"),
                choice(data, "exam_type", "Exam type", EXAM_TYPES),
                date_value(data, "exam_date", "Exam date"),
                time_value(data, "exam_time", "Exam time"),
                text(data, "notes", "Notes", 200, required=False))

    @app.get("/api/exams")
    @login_required
    def list_exams():
        return jsonify(exams=user_exams())

    @app.post("/api/exams")
    @login_required
    def add_exam():
        fields = exam_fields(body())
        check_limit("exams", count("exams"))
        with get_db() as db:
            db.execute("INSERT INTO exams (user_id, subject, exam_type, exam_date, exam_time, notes) "
                       "VALUES (?, ?, ?, ?, ?, ?)", (g.user["id"], *fields))
        return jsonify(ok=True), 201

    @app.put("/api/exams/<int:exam_id>")
    @login_required
    def edit_exam(exam_id):
        owned("exams", exam_id)
        fields = exam_fields(body())
        with get_db() as db:
            db.execute("UPDATE exams SET subject=?, exam_type=?, exam_date=?, exam_time=?, notes=? "
                       "WHERE id=? AND user_id=?", (*fields, exam_id, g.user["id"]))
        return jsonify(ok=True)

    @app.delete("/api/exams/<int:exam_id>")
    @login_required
    def delete_exam(exam_id):
        owned("exams", exam_id)
        with get_db() as db:
            db.execute("DELETE FROM exams WHERE id=? AND user_id=?", (exam_id, g.user["id"]))
        return jsonify(ok=True)

    @app.get("/api/datesheet")
    @login_required
    def datesheet():
        rows = cbse_data.DATESHEET[g.user["class_level"]]
        return jsonify(url=cbse_data.DATESHEET_URL,
                       papers=[{"subject": s, "exam_date": d} for s, d in rows])

    @app.post("/api/datesheet/import")
    @login_required
    def import_datesheet():
        wanted = body().get("subjects")
        if not isinstance(wanted, list) or not wanted or not all(isinstance(w, str) for w in wanted):
            raise BadInput("Tick at least one subject.")
        papers = dict(cbse_data.DATESHEET[g.user["class_level"]])
        if any(w not in papers for w in wanted):
            raise BadInput("Unknown subject for your class.")
        existing = {(e["subject"], e["exam_date"]) for e in user_exams() if e["exam_type"] == "Board"}
        new = [w for w in dict.fromkeys(wanted) if (w, papers[w]) not in existing]
        check_limit("exams", count("exams"), len(new))
        with get_db() as db:
            for name in new:
                db.execute("INSERT INTO exams (user_id, subject, exam_type, exam_date, exam_time, notes) "
                           "VALUES (?, ?, 'Board', ?, '10:30', ?)",
                           (g.user["id"], name, papers[name], "Confirm with your admit card"))
        return jsonify(added=len(new)), 201

    # ----- important dates -----

    @app.get("/api/dates")
    @login_required
    def list_dates():
        level = g.user["class_level"]
        items = [{"id": None, "source": "cbse", "category": cat, "title": title, "start": start,
                  "end": end, "status": status, "note": note}
                 for classes, cat, title, start, end, status, note in cbse_data.OFFICIAL_DATES
                 if level in classes]
        items += [{"id": r["id"], "source": "mine", "category": r["category"], "title": r["title"],
                   "start": r["event_date"], "end": None, "status": "mine", "note": ""}
                  for r in get_db().execute("SELECT * FROM my_dates WHERE user_id = ?", (g.user["id"],))]
        items += [{"id": None, "source": "exam", "category": e["exam_type"],
                   "title": f"{e['subject']} {e['exam_type'].lower()} exam", "start": e["exam_date"],
                   "end": None, "status": "mine", "note": f"Starts at {e['exam_time']}"}
                  for e in user_exams() if e["exam_type"] in ("Pre-board", "Practical")]
        items.sort(key=lambda i: i["start"])
        return jsonify(dates=items, datesheet_url=cbse_data.DATESHEET_URL)

    @app.post("/api/dates")
    @login_required
    def add_date():
        data = body()
        fields = (text(data, "title", "Title"),
                  choice(data, "category", "Category", DATE_CATEGORIES),
                  date_value(data, "event_date", "Date"))
        check_limit("my_dates", count("my_dates"))
        with get_db() as db:
            db.execute("INSERT INTO my_dates (user_id, title, category, event_date) VALUES (?, ?, ?, ?)",
                       (g.user["id"], *fields))
        return jsonify(ok=True), 201

    @app.delete("/api/dates/<int:date_id>")
    @login_required
    def delete_date(date_id):
        owned("my_dates", date_id)
        with get_db() as db:
            db.execute("DELETE FROM my_dates WHERE id=? AND user_id=?", (date_id, g.user["id"]))
        return jsonify(ok=True)

    # ----- preparation timetable -----

    def subject_fields(data):
        minutes = data.get("minutes")
        if type(minutes) is not int or not 15 <= minutes <= 360:
            raise BadInput("Study minutes must be between 15 and 360.")
        return (text(data, "name", "Subject"),
                time_value(data, "study_time", "Study time"),
                minutes,
                date_value(data, "target_date", "Target date"))

    def chapter_titles(data):
        raw = data.get("chapters", [])
        if not isinstance(raw, list):
            raise BadInput("Chapters must be a list.")
        titles = [text({"t": t}, "t", "Chapter name", 100, required=False) for t in raw]
        return [t for t in titles if t]

    def add_chapters(db, subject_id, titles):
        have = db.execute("SELECT COUNT(*) FROM chapters WHERE subject_id = ?", (subject_id,)).fetchone()[0]
        check_limit("chapters", have, len(titles))
        db.executemany("INSERT INTO chapters (subject_id, title) VALUES (?, ?)",
                       [(subject_id, t) for t in titles])

    @app.get("/api/subjects")
    @login_required
    def list_subjects():
        return jsonify(subjects=user_subjects())

    @app.post("/api/subjects")
    @login_required
    def add_subject():
        data = body()
        fields = subject_fields(data)
        titles = chapter_titles(data)
        check_limit("subjects", count("subjects"))
        try:
            with get_db() as db:  # one transaction: subject and chapters together
                cursor = db.execute(
                    "INSERT INTO subjects (user_id, name, study_time, minutes, target_date) "
                    "VALUES (?, ?, ?, ?, ?)", (g.user["id"], *fields))
                add_chapters(db, cursor.lastrowid, titles)
        except sqlite3.IntegrityError:
            raise BadInput("That subject is already in your timetable.", 409) from None
        return jsonify(ok=True), 201

    @app.put("/api/subjects/<int:subject_id>")
    @login_required
    def edit_subject(subject_id):
        owned("subjects", subject_id)
        fields = subject_fields(body())
        try:
            with get_db() as db:
                db.execute("UPDATE subjects SET name=?, study_time=?, minutes=?, target_date=? "
                           "WHERE id=? AND user_id=?", (*fields, subject_id, g.user["id"]))
        except sqlite3.IntegrityError:
            raise BadInput("That subject is already in your timetable.", 409) from None
        return jsonify(ok=True)

    @app.delete("/api/subjects/<int:subject_id>")
    @login_required
    def delete_subject(subject_id):
        owned("subjects", subject_id)
        with get_db() as db:
            db.execute("DELETE FROM subjects WHERE id=? AND user_id=?", (subject_id, g.user["id"]))
        return jsonify(ok=True)

    @app.post("/api/subjects/<int:subject_id>/chapters")
    @login_required
    def new_chapters(subject_id):
        owned("subjects", subject_id)
        titles = chapter_titles(body())
        if not titles:
            raise BadInput("Enter a chapter name.")
        with get_db() as db:
            add_chapters(db, subject_id, titles)
        return jsonify(ok=True), 201

    def owned_chapter(chapter_id):
        row = get_db().execute(
            "SELECT c.id FROM chapters c JOIN subjects s ON s.id = c.subject_id "
            "WHERE c.id = ? AND s.user_id = ?", (chapter_id, g.user["id"])).fetchone()
        if row is None:
            raise BadInput("Not found.", 404)

    @app.patch("/api/chapters/<int:chapter_id>")
    @login_required
    def toggle_chapter(chapter_id):
        owned_chapter(chapter_id)
        done = body().get("done")
        if not isinstance(done, bool):
            raise BadInput("'done' must be true or false.")
        with get_db() as db:
            # Keep the first completion date if it is ticked twice.
            if done:
                db.execute("UPDATE chapters SET done_on = COALESCE(done_on, ?) WHERE id = ?",
                           (today_ist().isoformat(), chapter_id))
            else:
                db.execute("UPDATE chapters SET done_on = NULL WHERE id = ?", (chapter_id,))
        return jsonify(ok=True)

    @app.delete("/api/chapters/<int:chapter_id>")
    @login_required
    def delete_chapter(chapter_id):
        owned_chapter(chapter_id)
        with get_db() as db:
            db.execute("DELETE FROM chapters WHERE id = ?", (chapter_id,))
        return jsonify(ok=True)

    @app.get("/api/today")
    @login_required
    def today_plan():
        today = today_ist()
        return jsonify(today=today.isoformat(),
                       blocks=build_plan(user_subjects(), user_exams(), today))

    return app


if __name__ == "__main__":
    from waitress import serve
    host = os.environ.get("TRACKER_HOST", "127.0.0.1")
    port = int(os.environ.get("TRACKER_PORT", "5000"))
    print(f"CBSE Exam Tracker running at http://{host}:{port}  (Ctrl+C to stop)")
    serve(create_app(), host=host, port=port)
