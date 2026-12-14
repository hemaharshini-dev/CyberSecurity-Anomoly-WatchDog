"""Bounded Groq planning over a single local report snapshot."""
from datetime import datetime
import json
import os


DEFAULT_MODEL = "openai/gpt-oss-120b"


def groq_model():
    model = os.getenv("GROQ_MODEL", "").strip()
    if model in ("", "llama-3.3-70b-versatile"):
        return DEFAULT_MODEL
    if model not in (DEFAULT_MODEL, "openai/gpt-oss-20b"):
        raise ValueError("Unsupported Groq model")
    return model


def available_tools(signals):
    tools = {"inspect_counts": "Review matching row counts and custom measurements for all rules"}
    if "rule6" in signals:
        tools["inspect_travel"] = "Check distance and elapsed seconds for the latest travel pair"
    if len(signals) > 1:
        tools["compare_timing"] = "Compare latest rule matches in seconds from the earliest of those matches"
    return tools


def run_checks(signals, calls):
    available = available_tools(signals)
    if not calls or len(calls) != 1 or calls[0].function.name != "review_evidence":
        raise ValueError("Expected one evidence review")
    args = json.loads(calls[0].function.arguments)
    if not isinstance(args, dict) or set(args) != {"checks"}:
        raise ValueError("Unexpected review arguments")
    names = args["checks"]
    if not isinstance(names, list) or not 1 <= len(names) <= len(available):
        raise ValueError("Missing or excessive checks")
    results = []
    for name in names:
        if not isinstance(name, str) or name not in available:
            raise ValueError("Invalid evidence check")
        label = available.pop(name)
        if name == "inspect_counts":
            data = {rule: {"count": int(row["count"])} for rule, row in signals.items()}
            for rule, row in signals.items():
                if "observed" in row:
                    data[rule]["observed"] = int(row["observed"])
        elif name == "inspect_travel":
            travel = signals["rule6"]
            data = {"rule6": {key: int(travel[key]) for key in ("distance_km", "elapsed_seconds")}}
        else:
            times = {rule: datetime.fromisoformat(row["latest"].replace("Z", "+00:00"))
                     for rule, row in signals.items()}
            first = min(times.values())
            data = {rule: {"offset_seconds": (when - first).total_seconds()}
                    for rule, when in times.items()}
        results.append(dict(name=name, label=label, data=data))
    return results


def collect_evidence(client, report, model):
    signals = {entry["rule"]: entry for entry in report["evidence"]}
    if not signals:
        raise ValueError("Missing evidence")
    catalog = {rule: row["description"] for rule, row in signals.items()}
    available = available_tools(signals)
    selection = dict(type="array", items=dict(type="string", enum=list(available)),
                     minItems=1, maxItems=len(available), uniqueItems=True)
    tools = [dict(type="function", function=dict(
        name="review_evidence", description="Run selected checks. " + json.dumps(available),
        parameters=dict(type="object", properties=dict(checks=selection),
                        required=["checks"], additionalProperties=False)))]
    plan = client.chat.completions.create(
        model=model, max_completion_tokens=900, reasoning_effort="low", include_reasoning=False,
        tools=tools, tool_choice="required",
        messages=[
            {"role": "system", "content": "Choose read-only checks for these login signals. "
             "Select each useful check once in this turn. Prefer travel for location changes "
             "and timing for possible sequences. Always request counts for context."},
            {"role": "user", "content": json.dumps(catalog)},
        ])
    checks = run_checks(signals, plan.choices[0].message.tool_calls)
    reviewed = {rule: catalog[rule] for check in checks for rule in check["data"]}
    return reviewed, checks
