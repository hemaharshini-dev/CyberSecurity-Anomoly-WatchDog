"""Run integration tests on a temporary local cluster with PostgreSQL tools on PATH."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import unittest


def run_suite():
    suite = unittest.defaultTestLoader.discover(".", pattern="test_*.py")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.testsRun or result.skipped or not result.wasSuccessful():
        raise SystemExit("Full verification requires all backend tests to run and pass.")


def main():
    with tempfile.TemporaryDirectory(prefix="sentinel-pg-") as tmp:
        data = str(Path(tmp) / "cluster")
        password = secrets.token_hex(24)
        pwfile = Path(tmp) / "password"
        pwfile.write_text(password, encoding="ascii")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        subprocess.run(["initdb", "-D", data, "-U", "tester", "--auth=scram-sha-256",
                        f"--pwfile={pwfile}", "--no-sync", "--no-locale", "-E", "UTF8"],
                       text=True, check=True)
        ctl = ["pg_ctl", "-D", data]
        subprocess.run(ctl + ["-l", str(Path(tmp) / "pg.log"), "-o",
                              f"-h 127.0.0.1 -p {port}", "-w", "start"], check=True)
        try:
            url = f"postgresql://tester:{password}@127.0.0.1:{port}/postgres"
            full = "--full" in sys.argv
            args = [__file__, "--suite"] if full else ["-m", "unittest", "-v", "test_postgres"]
            env = dict(os.environ, SENTINELOPS_TEST_DATABASE_URL=url,
                       SENTINELOPS_AUTH_DIR=str(Path(tmp) / "auth"), SENTINELOPS_DATABASE_URL="",
                       GROQ_API_KEY="", SENTINELOPS_AUTO_REPORT_LIMIT="0",
                       SENTINELOPS_KAFKA_TEST="1" if full else "0")
            subprocess.run([sys.executable, *args], env=env, check=True)
        finally:
            subprocess.run(ctl + ["-m", "fast", "-w", "stop"], check=True)


if __name__ == "__main__":
    if "--suite" in sys.argv:
        run_suite()
    else:
        main()
