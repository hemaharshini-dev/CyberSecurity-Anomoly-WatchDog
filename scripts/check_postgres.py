"""Run integration tests on a temporary local cluster with PostgreSQL tools on PATH."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager


def run_suite():
    suite = unittest.defaultTestLoader.discover("tests", top_level_dir=".")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.testsRun or result.skipped or not result.wasSuccessful():
        raise SystemExit("Full verification requires all backend tests to run and pass.")


@contextmanager
def temporary_database():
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
        # Ubuntu's system socket directory belongs to the postgres service user.
        options = f"-h 127.0.0.1 -p {port}"
        if sys.platform == "linux":
            options += " -c unix_socket_directories=''"
        log = Path(tmp) / "pg.log"
        try:
            subprocess.run(ctl + ["-l", str(log), "-o", options, "-w", "start"], check=True)
        except subprocess.CalledProcessError:
            if log.exists():
                print(log.read_text(errors="replace")[-1500:], file=sys.stderr)
            raise
        try:
            url = f"postgresql://tester:{password}@127.0.0.1:{port}/postgres"
            yield url
        finally:
            subprocess.run(ctl + ["-m", "fast", "-w", "stop"], check=True)


def main():
    with temporary_database() as url, tempfile.TemporaryDirectory() as accounts:
        full = "--full" in sys.argv
        args = ["-m", "scripts.check_postgres", "--suite"] if full else ["-m", "unittest", "-v", "tests.test_postgres"]
        env = dict(os.environ, SENTINELOPS_TEST_DATABASE_URL=url,
                   SENTINELOPS_AUTH_DIR=accounts, SENTINELOPS_DATABASE_URL="",
                   GROQ_API_KEY="", SENTINELOPS_AUTO_REPORT_LIMIT="0",
                   SENTINELOPS_KAFKA_TEST="1" if full else "0")
        subprocess.run([sys.executable, *args], env=env, check=True)


if __name__ == "__main__":
    if "--suite" in sys.argv:
        run_suite()
    else:
        main()
