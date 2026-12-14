"""Factual local reports and optional Groq hypotheses for a fixed evidence snapshot."""
from hashlib import sha256
import json
import os
from threading import Lock

from psycopg.types.json import Jsonb
from backend.detections import RULE_OUTPUTS, CUSTOM_TYPES
from backend.investigator import collect_evidence, groq_model

generation_lock = Lock()


def fingerprint(item):
    return sha256(json.dumps(item, sort_keys=True, allow_nan=False).encode()).hexdigest()


def facts(item):
    evidence = []
    for entry in item.get("evidence", []):
        rule = entry.get("rule")
        if isinstance(rule, str) and rule.startswith("custom_"):
            row = entry["row"]
            evidence.append(dict(rule="custom" + str(len(evidence) + 1),
                                 description=CUSTOM_TYPES[row["kind"]], count=int(entry["count"]),
                                 latest=entry["latest"], observed=row["observed"]))
            continue
        if rule not in RULE_OUTPUTS:
            continue
        fact = dict(rule=rule, description=RULE_OUTPUTS[rule][1], count=int(entry["count"]),
                    latest=entry["latest"])
        if rule == "rule6":
            fact["distance_km"] = round(float(entry["row"]["distance_km"]))
            fact["elapsed_seconds"] = int(entry["row"]["time_diff_seconds"])
        evidence.append(fact)
    rules = {entry["rule"] for entry in evidence}
    checks = []
    if "rule6" in rules:
        checks.append("Check VPN use and location accuracy before treating travel as suspicious.")
    if "fail_success" in rules:
        checks.append("Confirm whether the account owner recognizes the successful login.")
    if "rule5" in rules:
        checks.append("Compare the failure burst with device retries and password changes.")
    if "rule4" in rules:
        checks.append("Check the account owner's schedule and local time zone.")
    if "rule2" in rules:
        checks.append("Verify the location policy and any approved access exceptions.")
    return dict(priority=item["priority"], window=item.get("window"), latest=item["latest"],
                evidence=evidence, checks=checks or ["Review the original sign-in records."],
                limitation="Rule counts can overlap. A shared 15-minute window does not establish a common cause or compromise.")


def analyze(report, model):
    from groq import Groq
    with Groq(timeout=20, max_retries=0) as client:
        allowed, checks = collect_evidence(client, report, model)
        response = client.chat.completions.create(
            model=model, max_completion_tokens=1500, reasoning_effort="low", include_reasoning=False,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": (
                    "Review login rule matches for one account in one 15-minute window. "
                    "Counts overlap and are not unique events. Travel measurements are from one example. "
                    "Latest match offsets do not establish causality. Use only supplied check results. "
                    "Give one possible risk, a plausible benign explanation and a verification step. "
                    "Do not assert compromise, invent actors, or recommend remediation. "
                    "Return a JSON object with keys risk, benign, check. Each value must be an object "
                    "with text (one sentence) and refs (nonempty array of exact input rule IDs)."
                )},
                {"role": "user", "content": json.dumps(dict(rules=allowed, checks=checks), allow_nan=False)},
            ])
    result = json.loads(response.choices[0].message.content)
    if not isinstance(result, dict) or set(result) != {"risk", "benign", "check"}:
        raise ValueError("Unexpected sections")
    for part in result.values():
        if not isinstance(part, dict) or set(part) != {"text", "refs"}:
            raise ValueError("Unexpected finding")
        text, refs = part["text"], part["refs"]
        if not isinstance(text, str) or not text.strip() or len(text) > 700 or "\x00" in text:
            raise ValueError("Invalid finding")
        if not isinstance(refs, list) or not refs or len(refs) != len(set(refs)) or not set(refs) <= allowed.keys():
            raise ValueError("Unknown reference")
    result["tools"] = checks
    return result


def read_report(connect, source, incident_id, version=None):
    with connect() as db:
        row = db.execute("""
            SELECT payload, report_key, withdrawn_at FROM sentinel_incidents
            WHERE source=%s AND incident_id=%s
        """, (source, incident_id)).fetchone()
        if not row:
            raise LookupError()
        payload, current, withdrawn = row
        if not current:
            current = fingerprint(payload)
            db.execute("""INSERT INTO sentinel_reports (source,incident_id,fingerprint,facts)
                          VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                       (source, incident_id, current, Jsonb(facts(payload))))
            db.execute("""UPDATE sentinel_incidents SET report_key=%s
                          WHERE source=%s AND incident_id=%s AND report_key IS NULL""",
                       (current, source, incident_id))
        version = version or current
        saved = db.execute("""
            SELECT facts,created_at,analysis,model,requested_by,analyzed_at
            FROM sentinel_reports WHERE source=%s AND incident_id=%s AND fingerprint=%s
        """, (source, incident_id, version)).fetchone()
        if not saved:
            raise LookupError()
        versions = db.execute("""SELECT fingerprint, created_at FROM sentinel_reports
            WHERE source=%s AND incident_id=%s ORDER BY created_at DESC""", (source, incident_id)).fetchall()
    return dict(facts=saved[0], created_at=saved[1].isoformat(), analysis=saved[2], model=saved[3],
                requested_by=saved[4], analyzed_at=saved[5].isoformat() if saved[5] else None,
                withdrawn=bool(withdrawn), current=current, version=version,
                versions=[dict(key=k, at=t.isoformat()) for k, t in versions])


class ReportConflict(Exception):
    pass


class ProviderUnavailable(Exception):
    pass


def investigate(connect, source, incident_id, version, actor):
    with generation_lock:
        report = read_report(connect, source, incident_id)
        if report["withdrawn"] or version != report["current"]:
            raise ReportConflict()
        if report["analysis"]:
            return report
        if not os.getenv("GROQ_API_KEY"):
            raise ProviderUnavailable()
        try:
            model = groq_model()
            analysis = analyze(report["facts"], model)
        except Exception:
            raise ProviderUnavailable() from None
        with connect() as db:
            current = db.execute("""SELECT report_key FROM sentinel_incidents
                WHERE source=%s AND incident_id=%s AND withdrawn_at IS NULL FOR UPDATE""",
                                 (source, incident_id)).fetchone()
            if not current or current[0] != version:
                raise ReportConflict()
            db.execute("""UPDATE sentinel_reports SET analysis=%s, model=%s, requested_by=%s,
                analyzed_at=clock_timestamp() WHERE source=%s AND incident_id=%s
                AND fingerprint=%s AND analysis IS NULL""",
                       (Jsonb(analysis), model, actor, source, incident_id, version))
        return read_report(connect, source, incident_id, version)
