"""Run integration tests on a temporary local cluster with PostgreSQL tools on PATH."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile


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
            subprocess.run([sys.executable, "-m", "unittest", "-v", "test_postgres"],
                           env=dict(os.environ, SENTINELOPS_TEST_DATABASE_URL=url), check=True)
        finally:
            subprocess.run(ctl + ["-m", "fast", "-w", "stop"], check=True)


if __name__ == "__main__":
    main()
