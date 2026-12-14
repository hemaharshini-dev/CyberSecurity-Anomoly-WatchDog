"""Local account administration and revocable sessions for the WSL launcher."""
import argparse
from contextlib import contextmanager
from getpass import getpass
import hashlib
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time

from flask import g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

ROLES = ("viewer", "analyst", "admin")
ORIGINS = ("http://localhost:3000", "http://127.0.0.1:3000")
COOKIE = "sentinel_session"
TTL = 8 * 3600
METHOD = "scrypt:32768:8:3"
DUMMY = generate_password_hash(secrets.token_urlsafe(), method=METHOD)


@contextmanager
def database():
    folder = Path(os.getenv("SENTINELOPS_AUTH_DIR") or Path(__file__).resolve().parents[1] / "instance")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / "accounts.sqlite3"
    if not path.exists():
        path.touch(mode=0o600, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize():
    with database() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                name TEXT PRIMARY KEY, password TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('viewer','analyst','admin'))
            );
            CREATE TABLE IF NOT EXISTS sessions (
                digest TEXT PRIMARY KEY, name TEXT NOT NULL, expires INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS attempts (address TEXT, at INTEGER);
        """)


def set_account(name, role, password):
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", name) or role not in ROLES:
        raise ValueError("Invalid username or role")
    if not 15 <= len(password) <= 256 or not password.strip():
        raise ValueError("Choose a password of 15 to 256 characters")
    encoded = generate_password_hash(password, method=METHOD)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR REPLACE INTO users VALUES (?,?,?)", (name, encoded, role))
        db.execute("DELETE FROM sessions WHERE name=?", (name,))


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def install(app):
    @app.before_request
    def authorize():
        if request.method == "OPTIONS":
            return
        if request.origin and request.origin not in ORIGINS:
            return jsonify(error="Origin denied"), 403
        if request.method not in ("GET", "HEAD") and request.headers.get("X-Sentinel") != "1":
            return jsonify(error="Missing request header"), 403
        if request.endpoint == "login":
            return
        g.session_key = digest(request.cookies.get(COOKIE, ""))
        with database() as db:
            row = db.execute("""SELECT users.name, role FROM users JOIN sessions USING(name)
                                WHERE digest=? AND expires>?""", (g.session_key, time.time())).fetchone()
        if not row:
            return jsonify(error="Sign in required"), 401
        g.username, g.role = row
        if request.endpoint in {"handle_rules", "handle_single_rule", "handle_notifications",
                                "handle_single_notification", "mail_status"}:
            required = "admin"
        elif request.endpoint in {"get_logs", "log_history", "explain_rule"} or (
                request.method not in ("GET", "HEAD") and request.endpoint not in {"logout", "read_inbox"}):
            required = "analyst"
        else:
            required = "viewer"
        if ROLES.index(g.role) < ROLES.index(required):
            return jsonify(error="Insufficient permissions"), 403

    @app.after_request
    def private_response(response):
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/api/login")
    def login():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="Invalid sign-in request"), 400
        name, password = data.get("username"), data.get("password")
        if not isinstance(name, str) or not isinstance(password, str) or len(password) > 256 or len(name) > 64:
            return jsonify(error="Invalid sign-in request"), 400
        now, address = int(time.time()), request.remote_addr
        with database() as db:
            db.execute("DELETE FROM attempts WHERE at <= ?", (now - 60,))
            if db.execute("SELECT count(*) FROM attempts WHERE address=?", (address,)).fetchone()[0] >= 10:
                return jsonify(error="Too many attempts. Wait a minute."), 429
            attempt = db.execute("INSERT INTO attempts VALUES (?,?)", (address, now)).lastrowid
            user = db.execute("SELECT password, role FROM users WHERE name=?", (name,)).fetchone()
        if not check_password_hash(user[0] if user else DUMMY, password) or not user:
            return jsonify(error="Invalid username or password"), 401
        token = secrets.token_urlsafe(32)
        with database() as db:
            db.execute("DELETE FROM attempts WHERE rowid=?", (attempt,))
            db.execute("DELETE FROM sessions WHERE expires<=? OR digest=?",
                       (now, digest(request.cookies.get(COOKIE, ""))))
            if not db.execute("""INSERT INTO sessions SELECT ?,name,? FROM users
                                 WHERE name=? AND password=?""",
                              (digest(token), now + TTL, name, user[0])).rowcount:
                return jsonify(error="Sign in again"), 401
        response = jsonify(username=name, role=user[1])
        response.set_cookie(COOKIE, token, httponly=True, samesite="Strict", max_age=TTL, path="/api")
        return response

    @app.get("/api/session")
    def session_info():
        return jsonify(username=g.username, role=g.role)

    @app.post("/api/logout")
    def logout():
        with database() as db:
            db.execute("DELETE FROM sessions WHERE digest=?", (g.session_key,))
        response = jsonify(ok=True)
        response.delete_cookie(COOKIE, path="/api")
        return response


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["bootstrap", "set", "disable", "list"])
    parser.add_argument("name", nargs="?")
    parser.add_argument("role", nargs="?", choices=ROLES)
    args = parser.parse_args()
    initialize()
    with database() as db:
        if args.action == "list":
            for user in db.execute("SELECT name,role FROM users ORDER BY name"):
                print(*user)
            raise SystemExit()
        if args.action == "bootstrap":
            if db.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
                raise SystemExit()
            args.name = input("Create first admin username: ").strip()
            args.role = "admin"
            if db.execute("SELECT 1 FROM users WHERE name=?", (args.name,)).fetchone():
                parser.error("Username already in use")
        if not args.name:
            parser.error("Username required")
        if args.action == "disable":
            db.execute("DELETE FROM users WHERE name=?", (args.name,))
            db.execute("DELETE FROM sessions WHERE name=?", (args.name,))
    if args.action == "disable":
        raise SystemExit()
    if not args.role:
        parser.error("Role required")
    password = getpass("Password (minimum 15 characters): ")
    if password != getpass("Repeat password: "):
        parser.error("Passwords differ")
    try:
        set_account(args.name, args.role, password)
    except ValueError as error:
        parser.error(str(error))
