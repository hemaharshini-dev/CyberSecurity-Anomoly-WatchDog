from datetime import datetime
from functools import lru_cache

RULE_OUTPUTS = {
    'rule1': ('failed_logins.csv', 'Failed login attempts'),
    'rule2': ('failed_rule2.csv', 'Logins from blocklisted locations'),
    'rule3': ('failed_rule3.csv', 'Failed attempts for accounts with at least three failures across the stream'),
    'rule4': ('rule4_outside_hours.csv', 'Successful logins before 09:00 or from 18:00 onward'),
    'rule5': ('failed_rule5.csv', 'Starts of five-minute windows with at least three login failures'),
    'fail_success': ('rule5_failed_then_success.csv', 'Failure and subsequent success pairs within five minutes'),
    'rule6': ('failed_rule6.csv', 'Login pairs flagged for potentially impossible travel'),
}

COORDS = {"Delhi": (28.7041, 77.1025), "Mumbai": (19.0760, 72.8777),
          "Russia": (55.7558, 37.6173), "USA": (38.9072, -77.0369)}


def seconds(timestamp: str) -> int:
    return int((datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S") - datetime(1970, 1, 1)).total_seconds())


@lru_cache(maxsize=32)
def distance_km(first: str, second: str) -> float:
    from geopy.distance import geodesic
    if first == second or first not in COORDS or second not in COORDS:
        return 0.0
    return geodesic(COORDS[first], COORDS[second]).km


CUSTOM_TYPES = {
    "failures": "Repeated login failures",
    "recovery": "Successful login after repeated failures",
    "locations": "Distinct successful login locations",
    "restricted": "Login from a restricted location",
    "hours": "Successful login during restricted hours",
}
