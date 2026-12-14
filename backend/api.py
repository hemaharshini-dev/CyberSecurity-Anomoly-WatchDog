import os
import pandas as pd
from flask import Flask, jsonify, request
from flask_cors import CORS
import json
import uuid
import threading
import time
from datetime import datetime, timedelta
from backend import incident_store
from backend import event_archive
from backend import custom_engine
from backend import stream_state
from backend import reports
from backend.investigator import groq_model
from backend import auth
from backend import notifications
from flask import Response
from flask import g
from pathlib import Path
from dotenv import load_dotenv
from functools import lru_cache
from backend.detections import RULE_OUTPUTS
from backend.correlation import correlate_alerts

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')

app = Flask(__name__)
CORS(app, origins=list(auth.ORIGINS), supports_credentials=True)
auth.initialize()
notifications.initialize()
auth.install(app)
archive_status = "waiting"

RULES_FILE = ROOT / "custom_rules.json"
if not RULES_FILE.exists():
    RULES_FILE = ROOT / "config" / "custom_rules.json"
NOTIFICATIONS_FILE = ROOT / "instance" / "notification_configs.json"
notification_lock = threading.Lock()

@lru_cache(maxsize=128)
def explain_count(description, count, model):
    from groq import Groq
    with Groq(timeout=12, max_retries=0) as client:
        result = client.chat.completions.create(
            model=model, max_completion_tokens=800, reasoning_effort="low", include_reasoning=False,
            messages=[
                {'role': 'system', 'content': (
                    'Explain a login detection in three short sentences. Give one possible benign '
                    'cause and one concrete analyst check. Only the rule and matching row count '
                    'are known. Do not infer unique incidents, compromise, trends or severity.'
                )},
                {'role': 'user', 'content': f'{description}. Matching rows: {count}.'},
            ],
        )
    summary = (result.choices[0].message.content or '').strip()
    if not summary:
        raise ValueError('Empty summary')
    return summary


@app.post('/api/<rule>/explain')
def explain_rule(rule):
    if rule not in RULE_OUTPUTS:
        return jsonify(error='Unknown rule'), 404
    if request.origin and request.origin not in ('http://localhost:3000', 'http://127.0.0.1:3000'):
        return jsonify(error='Origin denied'), 403
    filename, description = RULE_OUTPUTS[rule]
    count = len(read_csv_safe(filename))
    if not count:
        return jsonify(count=0, source='local', summary='No matching rows to explain.')
    if os.getenv('GROQ_API_KEY'):
        try:
            summary = explain_count(description, count, groq_model())
            return jsonify(count=count, source='Groq', summary=summary)
        except Exception as exc:
            # Provider errors can include sensitive request details.
            app.logger.warning('Summary unavailable (%s)', type(exc).__name__)
    return jsonify(count=count, source='local', summary=f'{description}. AI summary unavailable.')

def read_csv_safe(file_path):
    file_path = Path(os.getenv("SENTINELOPS_DATA_DIR", ".")) / file_path
    name = stream_state.FILES.get(file_path.name)
    if name and (file_path.parent / stream_state.DB).is_file():
        return pd.DataFrame.from_records(stream_state.read(file_path.parent, name))
    if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
        try:
            df = pd.read_csv(file_path, keep_default_na=False)
        except pd.errors.EmptyDataError:
            return pd.DataFrame()
        if 'diff' not in df or df.empty:
            return df

        # Pathway emits a signed change per payload. Processing time can
        # differ between an insertion and its eventual withdrawal.
        payload = [name for name in df if name not in ('time', 'diff')]
        df['diff'] = pd.to_numeric(df['diff'], errors='coerce')
        df = df.loc[df['diff'].isin([-1, 1])]
        balance = df.groupby(payload, sort=False, dropna=False, as_index=False)['diff'].sum()
        copies = balance.pop('diff').clip(lower=0).astype(int)
        return balance.loc[balance.index.repeat(copies)]
    return pd.DataFrame()

@lru_cache(maxsize=1)
def incident_snapshot(versions, custom=None):
    return correlate_alerts({
        rule: read_csv_safe(path).to_dict("records")
        for rule, path, _, _ in versions
    } | custom_engine.matches(custom))


def dataset_versions(folder):
    if (folder / stream_state.DB).is_file():
        latest = stream_state.versions(folder)
        return tuple((name, folder / spec[0], latest[name], None) for name, spec in RULE_OUTPUTS.items())
    versions = []
    for rule, (filename, _) in RULE_OUTPUTS.items():
        path = folder / filename
        if path.exists():
            stat = path.stat()
            versions.append((rule, path, stat.st_mtime_ns, stat.st_size))
    return tuple(versions)


def persist_current(folder, previous=None):
    versions = dataset_versions(folder)
    custom = custom_engine.inputs(folder, RULES_FILE)
    if (versions, custom) == previous or len(versions) != len(RULE_OUTPUTS):
        return previous
    for _, path, _, size in versions:
        if size is None:
            continue  # SQLite transactions expose only committed batches.
        if not size:
            return previous
        with path.open("rb") as stream:
            header = stream.readline().decode("utf-8-sig").replace('"', '').strip().split(',')
            timestamp = "timestamp2" if path.name == RULE_OUTPUTS["rule6"][0] else "timestamp"
            if "user_id" not in header or timestamp not in header:
                raise ValueError("Unexpected detection header")
            stream.seek(-1, 2)
            if stream.read() != b"\n":
                return previous
    items = incident_snapshot(versions, custom)
    if dataset_versions(folder) != versions or custom_engine.inputs(folder, RULES_FILE) != custom:
        return previous
    source = os.getenv("SENTINELOPS_SOURCE") or folder.name
    incident_store.save_snapshot(source, items)
    return versions, custom


def archive_loop():
    global archive_status
    folder = Path(os.getenv("SENTINELOPS_DATA_DIR", ".")).resolve()
    previous = None
    while True:
        try:
            previous = persist_current(folder, previous)
            archive_status = "synced" if previous and dataset_versions(folder) == previous[0] else "waiting"
        except Exception as exc:
            archive_status = "error"
            app.logger.error("Incident persistence failed (%s), retrying", type(exc).__name__)
        time.sleep(5)


def dashboard_snapshot(items, folder, versions, hours):
    # Anchor replay charts to the dataset clock, including historical demo runs.
    step = 1 if hours == 24 else 24
    count = hours // step
    buckets = []
    if items:
        latest = max(datetime.fromisoformat(item["latest"]) for item in items)
        end = latest.replace(hour=latest.hour // step * step, minute=0, second=0, microsecond=0)
        start = end - timedelta(hours=(count - 1) * step)
        buckets = [dict(start=(start + timedelta(hours=i * step)).isoformat(), high=0, medium=0)
                   for i in range(count)]
        for item in items:
            index = (datetime.fromisoformat(item["latest"]) - start) // timedelta(hours=step)
            if 0 <= index < len(buckets):
                buckets[index][item["priority"]] += 1
    source = os.getenv("SENTINELOPS_SOURCE") or folder.name
    recent = []
    for item in items[:6]:
        summary = {k: item[k] for k in ("id", "user_id", "latest", "priority", "signals")}
        summary["timeline"] = [dict(rule=e["rule"], latest=e["latest"], count=e["count"])
                               for e in reversed(item["evidence"])]
        recent.append(dict(summary, source=source, version=reports.fingerprint(item)))
    return jsonify(total=len(items), high=sum(i["priority"] == "high" for i in items),
                   accounts=len({i["user_id"] for i in items}), recent=recent, buckets=buckets,
                   source=source, outputs=len(versions), expected=len(RULE_OUTPUTS),
                   input="Kafka" if stream_state.kafka_logs(folder) else "CSV",
                   archive=archive_status if os.getenv("SENTINELOPS_DATABASE_URL") else "disabled")


@app.get('/api/incidents')
def get_incidents():
    page = request.args.get("page", 1, type=int)
    priority = request.args.get("priority", "all")
    view = request.args.get("view", "live")
    if not 1 <= page <= 100000000 or priority not in ("all", "high", "medium") or view not in ("live", "history", "overview"):
        return jsonify(error="Invalid page or priority"), 400
    if view == "history":
        if not os.getenv("SENTINELOPS_DATABASE_URL"):
            return jsonify(error="PostgreSQL is not configured"), 503
        try:
            return jsonify(incident_store.history(priority, page, request.args.get("pending") == "1"))
        except incident_store.psycopg.Error:
            return jsonify(error="PostgreSQL history unavailable"), 503
    folder = Path(os.getenv("SENTINELOPS_DATA_DIR", ".")).resolve()
    try:
        versions = dataset_versions(folder)
        items = incident_snapshot(versions, custom_engine.inputs(folder, RULES_FILE))
        if view == "overview":
            hours = request.args.get("hours", "24")
            if hours not in ("24", "168"):
                return jsonify(error="Invalid time range"), 400
            return dashboard_snapshot(items, folder, versions, int(hours))
    except (ValueError, KeyError, OSError, TypeError, incident_store.psycopg.Error):
        return jsonify(error="Detection data unavailable. Retry after the next update."), 503
    if priority != "all":
        items = [item for item in items if item["priority"] == priority]
    offset = (page - 1) * 20
    return jsonify(items=items[offset:offset + 20], total=len(items), page=page, page_size=20,
                   history_enabled=bool(os.getenv("SENTINELOPS_DATABASE_URL")),
                   archive_status=archive_status,
                   missing=sorted(set(RULE_OUTPUTS) - {v[0] for v in versions}))


@app.route("/api/incidents/<incident_id>/case", methods=["GET", "POST"])
def incident_case(incident_id):
    if not os.getenv("SENTINELOPS_DATABASE_URL"):
        return jsonify(error="PostgreSQL is not configured"), 503
    source = request.args.get("source", "")
    if not source or "\x00" in source:
        return jsonify(error="Specify an incident source."), 400
    edit = None
    if request.method == "POST":
        edit = request.get_json(silent=True)
        if not isinstance(edit, dict) or set(edit) - {"revision", "status", "assignee", "note", "review"}:
            return jsonify(error="Invalid case update."), 400
        edit["actor"] = g.username
    try:
        return jsonify(incident_store.case_details(source, incident_id, edit, g.role))
    except PermissionError:
        return jsonify(error="Only the requester may cancel. Only a different admin may decide."), 403
    except incident_store.RevisionConflict:
        return jsonify(error="Case or evidence changed, or review unavailable. Reload before continuing."), 409
    except LookupError:
        return jsonify(error="Incident not found."), 404
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except incident_store.psycopg.Error:
        return jsonify(error="Case storage unavailable."), 503


@app.route("/api/incidents/<incident_id>/report", methods=["GET", "POST"])
def investigation_report(incident_id):
    if not os.getenv("SENTINELOPS_DATABASE_URL"):
        return jsonify(error="PostgreSQL is not configured"), 503
    source = request.args.get("source", "")
    version = request.args.get("version")
    if not source or "\x00" in source or "\x00" in incident_id or (version and "\x00" in version):
        return jsonify(error="Invalid report request"), 400
    try:
        if request.method == "POST":
            if not version:
                return jsonify(error="Specify the reviewed evidence version."), 400
            result = reports.investigate(incident_store.connect, source, incident_id, version, g.username)
        else:
            result = reports.read_report(incident_store.connect, source, incident_id, version)
        return jsonify(result)
    except LookupError:
        return jsonify(error="Report not found."), 404
    except reports.ReportConflict:
        return jsonify(error="Incident changed or was withdrawn. Reload the current report."), 409
    except reports.ProviderUnavailable:
        return jsonify(error="Groq analysis unavailable or invalid. The local report is still available."), 503
    except incident_store.psycopg.Error:
        return jsonify(error="Report storage unavailable."), 503


def auto_reports(limit):
    folder = Path(os.getenv("SENTINELOPS_DATA_DIR", ".")).resolve()
    source = os.getenv("SENTINELOPS_SOURCE") or folder.name
    attempted = set()
    while len(attempted) < limit:
        try:
            with incident_store.connect() as db:
                candidate = db.execute("""
                    SELECT i.incident_id, i.report_key FROM sentinel_incidents i
                    JOIN sentinel_reports r ON r.source=i.source AND r.incident_id=i.incident_id
                        AND r.fingerprint=i.report_key
                    WHERE i.source=%s AND i.priority='high' AND i.withdrawn_at IS NULL
                        AND r.analysis IS NULL AND i.incident_id <> ALL(%s::text[])
                    ORDER BY i.latest DESC LIMIT 1
                """, (source, list(attempted))).fetchone()
            if candidate:
                attempted.add(candidate[0])
                reports.investigate(incident_store.connect, source, *candidate, "system:auto")
        except Exception as exc:
            app.logger.warning("Automatic report unavailable (%s)", type(exc).__name__)
        time.sleep(15)


def read_notifications():
    if NOTIFICATIONS_FILE.exists():
        return json.loads(NOTIFICATIONS_FILE.read_text(encoding="utf8"))
    legacy = ROOT / "notification_configs.json"
    if not legacy.exists():
        legacy = ROOT / "config" / "notification_configs.json"
    if legacy.exists():
        return [dict(row, enabled=False, priority="high") for row in json.loads(legacy.read_text(encoding="utf8"))]
    return []


def write_notifications(routes):
    NOTIFICATIONS_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = NOTIFICATIONS_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(routes, indent=2), encoding="utf8")
    temp.replace(NOTIFICATIONS_FILE)


def notification_key(folder):
    return dataset_versions(folder), custom_engine.inputs(folder, RULES_FILE)


@app.get("/api/inbox")
def get_inbox():
    before = request.args.get("before", 0, type=int)
    if not 0 <= before < 2**63:
        return jsonify(error="Invalid cursor"), 400
    return jsonify(notifications.inbox(g.username, before))


@app.post("/api/inbox/read")
def read_inbox():
    data = request.get_json(silent=True)
    if (not isinstance(data, dict) or type(data.get("id")) is not int or
            not 0 < data["id"] < 2**63 or type(data.get("through", False)) is not bool):
        return jsonify(error="Invalid notice"), 400
    notifications.mark_read(g.username, data["id"], data.get("through", False))
    return jsonify(ok=True)


@app.get("/api/inbox/stream")
def inbox_stream():
    return Response(notifications.stream(), mimetype="text/event-stream", headers={"X-Accel-Buffering": "no"})


@app.get("/api/notifications/status")
def mail_status():
    return jsonify(configured=notifications.smtp_ready(), deliveries=notifications.delivery_history())


@app.route('/api/rule1')
def get_rule1_data():
    df = read_csv_safe(RULE_OUTPUTS['rule1'][0])
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/rule1_with_llm')
def get_rule1_with_llm_data():
    df = read_csv_safe('failed_logins_with_explanations.csv')
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/rule2')
def get_rule2_data():
    df = read_csv_safe(RULE_OUTPUTS['rule2'][0])
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/rule3')
def get_rule3_data():
    df = read_csv_safe(RULE_OUTPUTS['rule3'][0])
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/rule4')
def get_rule4_data():
    df = read_csv_safe(RULE_OUTPUTS['rule4'][0])
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/rule5')
def get_rule5_data():
    df = read_csv_safe(RULE_OUTPUTS['rule5'][0])
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/fail_success')
def get_fail_success_data():
    df = read_csv_safe(RULE_OUTPUTS['fail_success'][0])
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/rule6')
def get_rule6_data():
    df = read_csv_safe(RULE_OUTPUTS['rule6'][0])
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/logs/history')
def log_history():
    if not event_archive.enabled():
        return jsonify(error="Raw login archiving is disabled."), 503
    source = request.args.get("source", "")
    account = request.args.get("account", "")
    try:
        before = int(request.args.get("before", "0"))
        if not 0 <= before < 2**63 or "\x00" in source + account:
            raise ValueError()
    except ValueError:
        return jsonify(error="Invalid archive filter."), 400
    try:
        return jsonify(event_archive.history(source, account, before))
    except incident_store.psycopg.Error:
        return jsonify(error="Login archive unavailable."), 503


@app.route('/api/logs')
def get_logs():
    folder = Path(os.getenv("SENTINELOPS_DATA_DIR", ".")).resolve()
    if stream_state.kafka_logs(folder):
        return jsonify(stream_state.log_lines(folder))
    try:
        with open(Path(os.getenv('SENTINELOPS_DATA_DIR', '.')) / 'logs.csv', 'r') as f:
            logs = f.readlines()
        return jsonify(logs)
    except FileNotFoundError:
        return jsonify([])

@app.route("/api/rules", methods=["GET", "POST"])
@app.route("/api/rules/<rule_id>", methods=["PUT", "DELETE"])
def handle_rules(rule_id=None):
    try:
        result = custom_engine.policies(RULES_FILE, request.method, rule_id, request.get_json(silent=True))
    except LookupError:
        return jsonify(error="Rule not found"), 404
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except (OSError, incident_store.psycopg.Error):
        return jsonify(error="Rule storage unavailable"), 503
    if request.method == "DELETE":
        return "", 204
    return jsonify(result), 201 if request.method == "POST" else 200


@app.get("/api/custom-alerts")
def custom_alerts():
    folder = Path(os.getenv("SENTINELOPS_DATA_DIR", ".")).resolve()
    try:
        alerts = custom_engine.matches(custom_engine.inputs(folder, RULES_FILE))
        return jsonify(sorted((row for group in alerts.values() for row in group),
                              key=lambda row: row["timestamp"], reverse=True))
    except (ValueError, KeyError, OSError, TypeError, incident_store.psycopg.Error):
        return jsonify(error="Custom detection data unavailable"), 503


@app.route("/api/notifications", methods=["GET", "POST"])
@app.route("/api/notifications/<notification_id>", methods=["PUT", "DELETE"])
def handle_notifications(notification_id=None):
    with notification_lock:
        routes = read_notifications()
        if request.method == "GET":
            return jsonify(routes)
        if notification_id:
            old = next((r for r in routes if r["id"] == notification_id), None)
            if not old:
                return jsonify(error="Recipient not found"), 404
            routes.remove(old)
        if request.method == "DELETE":
            write_notifications(routes)
            return "", 204
        try:
            route = notifications.validate(request.get_json(silent=True))
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        if any(r["recipient"].casefold() == route["recipient"].casefold() for r in routes):
            return jsonify(error="Recipient already configured."), 400
        route["id"] = notification_id or str(uuid.uuid4())
        write_notifications(routes + [route])
        return jsonify(route), 200 if notification_id else 201


if __name__ == '__main__':
    if os.getenv("SENTINELOPS_DATABASE_URL"):
        try:
            incident_store.initialize()
        except incident_store.psycopg.Error:
            raise SystemExit("Cannot initialize PostgreSQL. Check SENTINELOPS_DATABASE_URL and database permissions.") from None
        threading.Thread(target=archive_loop, daemon=True).start()
        limit = int(os.getenv("SENTINELOPS_AUTO_REPORT_LIMIT") or "0")
        if limit > 0 and os.getenv("GROQ_API_KEY"):
            threading.Thread(target=auto_reports, args=(limit,), daemon=True).start()
    folder = Path(os.getenv("SENTINELOPS_DATA_DIR", ".")).resolve()
    source = os.getenv("SENTINELOPS_SOURCE") or folder.name
    if event_archive.enabled():
        threading.Thread(target=event_archive.worker, daemon=True, args=(folder, source, app.logger)).start()
    threading.Thread(target=notifications.scan_loop, daemon=True,
                     args=(folder, source, notification_key, incident_snapshot, read_notifications)).start()
    threading.Thread(target=notifications.delivery_loop, daemon=True, args=(read_notifications,)).start()
    app.run()
