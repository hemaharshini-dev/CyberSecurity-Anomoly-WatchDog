"""Portable finite replay and reference results for the Pathway graph."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path
from backend.detections import RULE_OUTPUTS, seconds, distance_km

BASIC = ("user_id", "location", "timestamp")
FULL = BASIC + ("login_success",)
HEADERS = {"rule1": BASIC, "rule2": FULL, "rule3": FULL + ("fail_count",),
           "rule4": BASIC, "rule5": FULL, "fail_success": BASIC + ("success_timestamp",),
           "rule6": ("user_id", "location1", "timestamp1", "location2", "timestamp2",
                     "distance_km", "time_diff_seconds")}


def detect(rows):
    results = {rule: [] for rule in HEADERS}
    users = defaultdict(list)
    for row in rows:
        user, city, stamp, ok = (row[k] for k in FULL)
        users[user].append((seconds(stamp), city, stamp, int(ok)))
    for user, history in users.items():
        history.sort()
        failures = sum(ok == 0 for _, _, _, ok in history)
        bursts = set()
        for i, (sec, city, stamp, ok) in enumerate(history):
            basic = (user, city, stamp)
            full = basic + (ok,)
            if city in ("Russia", "USA"):
                results["rule2"].append(full)
            if not ok:
                results["rule1"].append(basic)
                if failures >= 3:
                    results["rule3"].append(full + (failures,))
            elif not 9 <= sec % 86400 // 3600 < 18:
                results["rule4"].append(basic)
            n = 0
            # Include all failures tied at the anchor timestamp.
            first = i
            while first and history[first - 1][0] == sec:
                first -= 1
            for j in range(first, len(history)):
                later, other, end, success = history[j]
                delta = later - sec
                if delta >= 3600:
                    break
                if not ok and delta <= 300:
                    if not success:
                        n += 1
                    elif delta:
                        results["fail_success"].append(basic + (end,))
                if delta and (km := distance_km(city, other)) > 3000:
                    results["rule6"].append(basic + (other, end, km, delta))
            if n >= 3 and full not in bursts:
                bursts.add(full)
                results["rule5"].append(full)
    return results


def replay(folder):
    with (folder / "logs.csv").open(newline="", encoding="utf-8") as stream:
        results = detect(csv.DictReader(stream))
    paths = {key: folder / spec[0] for key, spec in RULE_OUTPUTS.items()}
    if any(path.exists() for path in paths.values()):
        raise FileExistsError("Use a fresh directory to avoid mixing runs")
    for key, path in paths.items():
        with path.open("x", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(HEADERS[key])
            writer.writerows(results[key])
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path("simulation"))
    print({key: len(rows) for key, rows in replay(parser.parse_args().folder).items()})
