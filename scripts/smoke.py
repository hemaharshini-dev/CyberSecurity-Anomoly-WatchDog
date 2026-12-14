"""Exercise the local live launcher with an ephemeral login, without external delivery."""
import os
import secrets
import signal
import socket
import subprocess
import tempfile
import time

import requests

from backend import auth


def run():
    for port in (3000, 5000, 9092, 9093):
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                raise SystemExit(f"Port {port} is already occupied. Stop the live app first.")
    with tempfile.TemporaryDirectory() as folder, requests.Session() as client:
        os.environ.update(SENTINELOPS_AUTH_DIR=folder, SENTINELOPS_DATABASE_URL="",
                          SENTINELOPS_AUTO_REPORT_LIMIT="0", GROQ_API_KEY="",
                          SENTINELOPS_SMTP_HOST="", SENTINELOPS_ARCHIVE_LOGS="0")
        auth.initialize()
        password = secrets.token_urlsafe(32)
        auth.set_account("SmokeTest", "admin", password)
        client.trust_env = False
        client.headers.update({"X-Sentinel": "1", "Origin": "http://localhost:3000"})
        api = "http://127.0.0.1:5000/api/"
        proc = subprocess.Popen(["bash", "scripts/sentinel.sh", "kafka"], start_new_session=True)
        try:
            deadline = time.monotonic() + 150
            logged_in = False
            first = None
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError("Live launcher exited during startup")
                time.sleep(2)
                try:
                    if not logged_in:
                        page = client.get("http://localhost:3000/", timeout=5)
                        if not page.ok or 'id="root"' not in page.text:
                            continue
                        login = client.post(api + "login", json={"username": "SmokeTest",
                                            "password": password}, timeout=5)
                        login.raise_for_status()
                        logged_in = True
                        print("Frontend and API login ready", flush=True)
                    overview = client.get(api + "incidents?view=overview", timeout=5)
                    overview.raise_for_status()
                    data = overview.json()
                    if data["input"] != "Kafka" or data["outputs"] != 7:
                        continue
                    logs = client.get(api + "logs", timeout=5)
                    logs.raise_for_status()
                    count = len(logs.json()) - 1
                    if count > 0 and first is None:
                        first = count
                    if first and count >= first + 5:
                        print(f"Live smoke passed: seven outputs, Kafka rows {first} -> {count}", flush=True)
                        return
                except (requests.ConnectionError, requests.Timeout):
                    continue
            raise TimeoutError("Live data did not advance before timeout")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=25)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()


if __name__ == "__main__":
    run()
