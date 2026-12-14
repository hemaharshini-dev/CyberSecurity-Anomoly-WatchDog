"""Persistent snapshots for a single local SentinelOps installation."""
import os
from pathlib import Path

import psycopg
from backend import reports
from psycopg.types.json import Jsonb


def connect():
    return psycopg.connect(os.environ["SENTINELOPS_DATABASE_URL"], connect_timeout=4,
                           options="-c statement_timeout=30000 -c lock_timeout=5000")


def initialize():
    with connect() as db:
        db.execute(Path(__file__).with_name("incidents.sql").read_text(encoding="utf8"))


def save_snapshot(source, items):
    """Atomically reconcile one complete dataset, retaining withdrawn incidents."""
    snapshots = [(item, reports.fingerprint(item)) for item in items]
    with connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (source,))
        with db.cursor() as cur:
            cur.executemany("""
                INSERT INTO sentinel_incidents AS old
                    (source, incident_id, latest, priority, payload, report_key)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (source, incident_id) DO UPDATE
                SET latest = excluded.latest, priority = excluded.priority,
                    payload = excluded.payload, report_key = excluded.report_key,
                    withdrawn_at = NULL, updated_at = now(), remediation = NULL
                WHERE old.report_key IS DISTINCT FROM excluded.report_key OR old.withdrawn_at IS NOT NULL
            """, [(source, item["id"], item["latest"], item["priority"], Jsonb(item), key)
                  for item, key in snapshots])
            cur.executemany("""
                INSERT INTO sentinel_reports (source,incident_id,fingerprint,facts)
                VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING
            """, [(source, item["id"], key, Jsonb(reports.facts(item))) for item, key in snapshots])
        db.execute("""
            UPDATE sentinel_incidents SET withdrawn_at = now(), updated_at = now(), remediation = NULL
            WHERE source = %s AND withdrawn_at IS NULL AND incident_id <> ALL(%s::text[])
        """, (source, [item["id"] for item in items]))


def history(priority, page, pending=False):
    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        where = " WHERE priority = %s" if priority != "all" else ""
        if pending:
            where += (" AND " if where else " WHERE ") + "remediation->>'state' = 'Pending'"
        args = (priority,) if priority != "all" else ()
        total = db.execute("SELECT count(*) FROM sentinel_incidents" + where, args).fetchone()[0]
        rows = db.execute("""
            SELECT i.source, i.payload, i.created_at, i.updated_at, i.withdrawn_at,
                   coalesce(e.status, 'Open'), coalesce(e.assignee, ''), i.remediation
            FROM sentinel_incidents i
            LEFT JOIN LATERAL (
                SELECT status, assignee FROM sentinel_case_events
                WHERE source = i.source AND incident_id = i.incident_id
                ORDER BY revision DESC LIMIT 1
            ) e ON true
        """ + where + " ORDER BY latest DESC, i.source, i.incident_id LIMIT 20 OFFSET %s",
                          (*args, (page - 1) * 20)).fetchall()
    items = [dict(payload, source=source, status=status, assignee=assignee, remediation=review, created_at=created.isoformat(),
                  updated_at=updated.isoformat(), withdrawn_at=withdrawn.isoformat() if withdrawn else None)
             for source, payload, created, updated, withdrawn, status, assignee, review in rows]
    return dict(items=items, total=total, page=page, page_size=20, missing=[])

TRANSITIONS = {
    "Open": ["Investigating"],
    "Investigating": ["Resolved"],
    "Resolved": ["Closed", "Investigating"],
    "Closed": ["Investigating"],
}


class RevisionConflict(Exception):
    pass


REMEDIATIONS = ("Verify account ownership", "Require password reset", "Revoke active sessions",
                "Temporarily suspend account")


def review_change(edit, role, current, status, evidence, actor, revision, note):
    if role not in ("admin", "analyst"):
        raise PermissionError()
    command = edit["review"]
    if not isinstance(command, dict) or set(command) - {"operation", "action", "evidence", "request_id"}:
        raise ValueError("Invalid approval request.")
    if not evidence or command.get("evidence") != evidence or status != "Investigating":
        raise RevisionConflict()
    if not note:
        raise ValueError("Provide a reason for the request or decision.")
    operation = command.get("operation")
    if operation == "propose":
        if current and current["state"] == "Pending":
            raise RevisionConflict()
        if command.get("action") not in REMEDIATIONS:
            raise ValueError("Select a valid remediation.")
        return dict(state="Pending", requester=actor, action=command["action"], reason=note,
                    request_id=revision + 1, evidence=evidence)
    if operation not in ("approve", "reject", "cancel"):
        raise ValueError("Unknown review operation.")
    if (not current or current["state"] != "Pending" or current["evidence"] != evidence
            or type(command.get("request_id")) is not int or current["request_id"] != command["request_id"]):
        raise RevisionConflict()
    own = actor == current["requester"]
    if operation == "cancel":
        if not own:
            raise PermissionError()
    elif role != "admin" or own:
        raise PermissionError()
    state = {"approve": "Approved", "reject": "Rejected", "cancel": "Cancelled"}[operation]
    return dict(current, state=state, decided_by=actor, decision_note=note)


def case_details(source, incident_id, edit=None, role=None):
    key = (source, incident_id)
    with connect() as db:
        lock = " FOR UPDATE" if edit is not None else ""
        incident = db.execute("""
            SELECT created_at, remediation, report_key, withdrawn_at, updated_at, payload FROM sentinel_incidents
            WHERE source = %s AND incident_id = %s
        """ + lock, key).fetchone()
        if not incident:
            raise LookupError()
        review = incident[1]
        evidence = (f"{incident[2]}:{incident[4].timestamp()}"
                    if incident[2] and not incident[3] else None)
        rows = db.execute("""
            SELECT revision, recorded_at, actor, status, assignee, note, remediation
            FROM sentinel_case_events WHERE source = %s AND incident_id = %s
            ORDER BY revision
        """, key).fetchall()
        revision, status, assignee = (rows[-1][0], rows[-1][3], rows[-1][4]) if rows else (0, "Open", "")
        if edit is not None:
            if type(edit.get("revision")) is not int:
                raise ValueError("Provide the current revision.")
            if edit["revision"] != revision:
                raise RevisionConflict()
            actor = edit.get("actor")
            owner = edit.get("assignee", assignee)
            target = edit.get("status", status)
            note = edit.get("note", "")
            for value, limit in ((actor, 80), (owner, 80), (target, 20), (note, 4000)):
                if not isinstance(value, str) or len(value) > limit or "\x00" in value:
                    raise ValueError("Invalid name, status or note length.")
            actor, owner, note = actor.strip(), owner.strip(), note.strip()
            if not actor:
                raise ValueError("Enter your analyst name.")
            change = None
            if "review" in edit:
                if "status" in edit or "assignee" in edit:
                    raise ValueError("Save case changes separately from approvals.")
                change = review_change(edit, role, review, status, evidence, actor, revision, note)
                review = change
                db.execute("""UPDATE sentinel_incidents SET remediation=%s
                              WHERE source=%s AND incident_id=%s""", (Jsonb(change), *key))
            elif target != status and review and review["state"] == "Pending":
                raise ValueError("Review or cancel the pending proposal before resolving this case.")
            if target != status and target not in TRANSITIONS[status]:
                raise ValueError("Invalid status transition.")
            if target != status and (target == "Resolved" or status in ("Resolved", "Closed")) and not note:
                raise ValueError("Explain the resolution, closure or reopening in a note.")
            if target == status and owner == assignee and not note:
                raise ValueError("No changes to save.")
            rows.append(db.execute("""
                INSERT INTO sentinel_case_events
                    (source, incident_id, revision, actor, status, assignee, note, remediation)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING revision, recorded_at, actor, status, assignee, note, remediation
            """, (*key, revision + 1, actor, target, owner, note, Jsonb(change) if change else None)).fetchone())
            revision, status, assignee = revision + 1, target, owner
    events = []
    previous_status, previous_owner = "Open", ""
    for number, stamp, actor, state, owner, note, action in rows:
        events.append(dict(revision=number, at=stamp.isoformat(), actor=actor, note=note, remediation=action,
                           status=state, previous_status=previous_status,
                           assignee=owner, previous_assignee=previous_owner))
        previous_status, previous_owner = state, owner
    payload = incident[5]
    summary = " / ".join([payload["priority"], payload["latest"], *payload.get("signals", [])])
    return dict(revision=revision, status=status, assignee=assignee, transitions=TRANSITIONS[status],
                evidence_summary=summary,
                remediation=review, evidence=evidence, actions=REMEDIATIONS,
                created_at=incident[0].isoformat(), events=events[::-1])
