"""Correlate current rule snapshots for the single-organization login feed."""
from datetime import datetime
from hashlib import sha256

SIGNALS = {
    "rule1": "Failures", "rule3": "Failures", "rule5": "Failures",
    "rule2": "Blocklisted location", "rule4": "After hours",
    "fail_success": "Success after failure", "rule6": "Rapid travel",
}
CUSTOM_SIGNALS = {
    "failures": "Failures", "restricted": "Blocklisted location", "hours": "After hours",
    "recovery": "Success after failure", "locations": "Multiple locations",
}


def correlate_alerts(alerts):
    groups = {}
    for rule, rows in alerts.items():
        for row in rows:
            user = str(row["user_id"])
            stamp = row.get("timestamp2") or row.get("success_timestamp") or row["timestamp"]
            when = datetime.fromisoformat(stamp)
            start = when.replace(minute=when.minute // 15 * 15, second=0, microsecond=0)
            group = groups.setdefault((user, start), {})
            evidence = group.setdefault(rule, {"rule": rule, "count": 0, "latest": stamp, "row": row})
            evidence["count"] += 1
            if stamp > evidence["latest"]:
                evidence.update(latest=stamp, row=row)

    incidents = []
    for (user, start), group in groups.items():
        custom = [e["row"] for rule, e in group.items() if rule.startswith("custom_")]
        signals = sorted({SIGNALS[r] for r in group if r in SIGNALS} |
                         {CUSTOM_SIGNALS[row["kind"]] for row in custom})
        if len(signals) < 2:
            continue
        # A single typo followed by success is weak evidence.
        if set(group) <= {"rule1", "rule3", "fail_success"}:
            continue
        window = start.isoformat(sep=" ")
        identity = sha256(f"{user}\0{window}".encode()).hexdigest()[:20]
        evidence = sorted(group.values(), key=lambda e: (e["latest"], e["rule"]), reverse=True)
        high = ("rule6" in group or {"rule5", "fail_success"} <= group.keys()
                or any(row["severity"] == "high" for row in custom))
        incidents.append(dict(id=identity, user_id=user, window=window, latest=evidence[0]["latest"],
                              priority="high" if high else "medium", signals=signals, evidence=evidence))
    return sorted(incidents, key=lambda item: (item["latest"], item["id"]), reverse=True)
