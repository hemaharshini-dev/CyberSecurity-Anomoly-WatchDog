"""Local incident inbox and opt-in SMTP delivery queue."""
from email.message import EmailMessage
import json
import os
import re
import smtplib
import ssl
import threading
import time

from backend.auth import database

changed = threading.Condition()
generation = 0


def initialize():
    with database() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS notices (
                id INTEGER PRIMARY KEY, source TEXT, incident TEXT, priority TEXT,
                details TEXT, created INTEGER, UNIQUE(source,incident,priority)
            );
            CREATE TABLE IF NOT EXISTS seen (
                username TEXT, notice INTEGER, PRIMARY KEY(username,notice)
            );
            CREATE TABLE IF NOT EXISTS outbox (
                notice INTEGER, route TEXT, recipient TEXT, body TEXT,
                state TEXT, attempts INTEGER, due INTEGER,
                PRIMARY KEY(notice,route)
            );
            CREATE INDEX IF NOT EXISTS due_mail ON outbox(state,due);
        """)


def notify():
    global generation
    with changed:
        generation += 1
        changed.notify_all()


def validate(data):
    if not isinstance(data, dict) or data.get("type") != "Email":
        raise ValueError("Choose email delivery.")
    address = data.get("recipient")
    if not isinstance(address, str) or len(address) > 254 or not re.fullmatch(
            r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", address):
        raise ValueError("Enter one valid email address.")
    template = data.get("message_template")
    if not isinstance(template, str) or not template.strip() or len(template) > 1000:
        raise ValueError("Enter a message of 1 to 1000 characters.")
    if type(data.get("enabled")) is not bool or data.get("priority") not in ("high", "all"):
        raise ValueError("Select a priority and delivery state.")
    return {k: data[k] for k in ("type", "recipient", "message_template", "enabled", "priority")}


def smtp_ready():
    return bool(os.getenv("SENTINELOPS_SMTP_HOST") and os.getenv("SENTINELOPS_SMTP_FROM"))


def publish(source, items, routes, baseline=False):
    now = int(time.time())
    inserted = 0
    with database() as db:
        for item in reversed(items):
            if item["priority"] == "medium" and db.execute(
                "SELECT 1 FROM notices WHERE source=? AND incident=? AND priority='high'",
                (source, item["id"])
            ).fetchone():
                continue
            details = {k: item[k] for k in ("user_id", "latest", "signals")}
            cur = db.execute("""INSERT OR IGNORE INTO notices(source,incident,priority,details,created)
                                VALUES (?,?,?,?,?)""",
                             (source, item["id"], item["priority"], json.dumps(details), now))
            if not cur.rowcount:
                continue
            inserted += 1
            if baseline or not smtp_ready():
                continue
            for route in routes:
                if not route.get("enabled") or route["priority"] not in ("all", item["priority"]):
                    continue
                body = route["message_template"].replace("{priority}", item["priority"]).replace(
                    "{incident_id}", item["id"]).replace("{timestamp}", item["latest"])
                db.execute("INSERT INTO outbox VALUES (?,?,?,?, 'queued',0,?)",
                           (cur.lastrowid, route["id"], route["recipient"], body, now))
    if inserted:
        notify()
    return inserted


def inbox(username, before=0):
    with database() as db:
        db.execute("BEGIN")
        join = " FROM notices n LEFT JOIN seen s ON s.notice=n.id AND s.username=? "
        unread = db.execute("SELECT count(*)" + join + "WHERE s.notice IS NULL", (username,)).fetchone()[0]
        rows = db.execute("SELECT n.id,source,incident,priority,details,created,s.notice" + join +
                          "WHERE (?=0 OR n.id<?) ORDER BY n.id DESC LIMIT 31",
                          (username, before, before)).fetchall()
    items = [dict(json.loads(details), id=i, source=source, incident=incident, priority=priority,
                  created=stamp, read=seen is not None)
             for i, source, incident, priority, details, stamp, seen in rows[:30]]
    return dict(items=items, unread=unread, more=len(rows) > 30)


def mark_read(username, number, through):
    with database() as db:
        where = "id<=?" if through else "id=?"
        db.execute("INSERT OR IGNORE INTO seen SELECT ?, id FROM notices WHERE " + where,
                   (username, number))
    notify()


def send_mail(recipient, body, notice):
    host = os.environ["SENTINELOPS_SMTP_HOST"]
    port = int(os.getenv("SENTINELOPS_SMTP_PORT") or "587")
    message = EmailMessage()
    message["From"] = os.environ["SENTINELOPS_SMTP_FROM"]
    message["To"] = recipient
    message["Subject"] = f"SentinelOps incident notification #{notice}"
    message.set_content(body)
    with smtplib.SMTP(host, port, timeout=10) as smtp:
        if host != "127.0.0.1" or os.getenv("SENTINELOPS_SMTP_USER"):
            smtp.starttls(context=ssl.create_default_context())
        if os.getenv("SENTINELOPS_SMTP_USER"):
            smtp.login(os.environ["SENTINELOPS_SMTP_USER"], os.environ["SENTINELOPS_SMTP_PASSWORD"])
        smtp.send_message(message)


def deliver_one(routes):
    now = int(time.time())
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT notice,route,recipient,body,attempts FROM outbox
                             WHERE state IN ('queued','retry','sending') AND due<=?
                             ORDER BY due,notice LIMIT 1""", (now,)).fetchone()
        if not row:
            return False
        notice, key, address, body, attempts = row
        priority = db.execute("SELECT priority FROM notices WHERE id=?", (notice,)).fetchone()[0]
        valid = any(r.get("enabled") and r["id"] == key and r["recipient"] == address
                    and r["priority"] in ("all", priority) for r in routes)
        state = "sending" if valid and smtp_ready() else "cancelled"
        if attempts >= 3:
            state = "failed"
        db.execute("UPDATE outbox SET state=?,due=?,attempts=? WHERE notice=? AND route=?",
                   (state, now + 180, attempts + int(state == "sending"), notice, key))
    if state == "sending":
        try:
            send_mail(address, body, notice)
            state = "sent"
        except Exception:
            state = "failed" if attempts >= 2 else "retry"
        with database() as db:
            db.execute("UPDATE outbox SET state=?,due=? WHERE notice=? AND route=?",
                       (state, int(time.time()) + 30 * (2 ** attempts), notice, key))
    return True


def delivery_history():
    with database() as db:
        rows = db.execute("""SELECT notice,recipient,state,attempts FROM outbox
                             ORDER BY notice DESC LIMIT 50""").fetchall()
    return [dict(notice=i, recipient=r, state=s, attempts=a) for i, r, s, a in rows]

def scan_loop(folder, source, snapshot_key, snapshot, routes):
    import logging
    previous = None
    while True:
        try:
            key = snapshot_key(folder)
            if key != previous:
                items = snapshot(*key)
                if key == snapshot_key(folder):
                    publish(source, items, routes(), baseline=previous is None)
                    previous = key
        except Exception as exc:
            logging.warning("Notification scan failed (%s)", type(exc).__name__)
        time.sleep(2)


def delivery_loop(routes):
    import logging
    while True:
        try:
            if deliver_one(routes()):
                continue
        except Exception as exc:
            logging.warning("Delivery retry deferred (%s)", type(exc).__name__)
        time.sleep(5)


def stream():
    # No sensitive content on the stream. Each refresh requires a new authenticated GET.
    version = -1
    for _ in range(12):
        with changed:
            updated = changed.wait_for(lambda: generation != version, timeout=10)
            version = generation
        yield "data: refresh\n\n" if updated else ": heartbeat\n\n"
