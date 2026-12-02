import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DEFAULT_DB = Path(__file__).with_name("coach.db")

@contextmanager
def connect(path=DEFAULT_DB):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS plans (
                    id INTEGER PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP,
                    profile TEXT NOT NULL, plan TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS attempts (
                    id INTEGER PRIMARY KEY, token TEXT UNIQUE NOT NULL,
                    plan_id INTEGER NOT NULL REFERENCES plans(id), lesson INTEGER NOT NULL,
                    created TEXT DEFAULT CURRENT_TIMESTAMP, quiz TEXT NOT NULL,
                    choices TEXT NOT NULL, points INTEGER NOT NULL, status TEXT NOT NULL);
            """)
            yield db
    finally:
        db.close()

def add_plan(db, profile, plan):
    return db.execute("INSERT INTO plans(profile, plan) VALUES (?,?)",
                      (profile.model_dump_json(), plan.model_dump_json())).lastrowid

def save_attempt(db, token, plan_id, lesson, quiz, choices):
    from coach import score, status
    points = score(quiz, choices)
    db.execute("""INSERT INTO attempts(token,plan_id,lesson,quiz,choices,points,status)
                  VALUES (?,?,?,?,?,?,?) ON CONFLICT(token) DO NOTHING""",
               (token, plan_id, lesson, quiz.model_dump_json(), json.dumps(choices), points, status(points)))

def history(db, plan_id):
    return db.execute("SELECT * FROM attempts WHERE plan_id=? ORDER BY id DESC", (plan_id,)).fetchall()
