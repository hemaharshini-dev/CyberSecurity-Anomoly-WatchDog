"""SQLite materialization for the live Pathway graph. Static replay keeps CSV outputs."""
from contextlib import contextmanager
import csv
import io
from datetime import datetime, timedelta
import json
from pathlib import Path
import sqlite3
from threading import Lock

from backend.detections import RULE_OUTPUTS
from backend.log_generator import FIELDS

DB = "stream.sqlite3"
FILES = {filename: rule for rule, (filename, _) in RULE_OUTPUTS.items()}
FORMAT = 1


@contextmanager
def connection(folder, create=False):
    path = (Path(folder) / (DB + ".new" if create else DB)).resolve()
    mode = "rwc" if create else "rw"
    db = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=15)
    try:
        with db:
            yield db
    finally:
        db.close()


def metadata(folder):
    with connection(folder) as db:
        return json.loads(db.execute("SELECT config FROM stream_info").fetchone()[0])


def prepare(folder, topic, lateness, resume=False):
    config = dict(format=FORMAT, directory=str(folder.resolve()), topic=topic, lateness=lateness)
    if not topic:
        config["input_inode"] = (folder / "logs.csv").stat().st_ino
    if resume:
        if not (folder / DB).is_file() or metadata(folder) != config:
            raise ValueError("Run directory, source or lateness does not match saved state")
        if not (folder / "checkpoints").is_dir() or not any((folder / "checkpoints").iterdir()):
            raise ValueError("Missing Pathway checkpoint. Replay the source in a fresh directory.")
        return
    pending = folder / (DB + ".new")
    if (folder / "checkpoints").exists() or (folder / DB).exists() or pending.exists():
        raise FileExistsError("Existing state requires --resume or a fresh directory")
    with connection(folder, create=True) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
            CREATE TABLE stream_info(config TEXT NOT NULL);
            CREATE TABLE results (
                name TEXT NOT NULL, identity TEXT NOT NULL, payload TEXT NOT NULL,
                UNIQUE(name, identity)
            );
            CREATE TABLE versions (name TEXT PRIMARY KEY, revision INTEGER NOT NULL);
        """)
        db.execute("INSERT INTO stream_info VALUES (?)", (json.dumps(config),))
        db.executemany("INSERT INTO versions VALUES (?,0)", [(key,) for key in (*RULE_OUTPUTS, "logs")])
    pending.rename(folder / DB)
    (folder / "checkpoints").mkdir()


def restart_info(folder):
    saved = metadata(folder)
    topic = saved["topic"]
    prepare(folder, topic, saved["lateness"], resume=True)
    if topic:
        from backend.kafka_feed import validate_topic
        validate_topic(topic)
        with connection(folder) as db:
            last = db.execute("""SELECT max(json_extract(payload,'$.timestamp'))
                                 FROM results WHERE name='logs'""").fetchone()[0]
    else:
        path = folder / "logs.csv"
        with path.open("rb") as stream:
            stream.seek(-1, 2)
            if stream.read() != b"\n":
                raise ValueError("CSV ends with an incomplete event. Inspect the file before resuming.")
        with path.open(newline="", encoding="utf8") as stream:
            last = max((row["timestamp"] for row in csv.DictReader(stream)), default=None)
    if not last:
        raise ValueError("No saved events. Start a fresh run.")
    next_time = datetime.strptime(last, "%Y-%m-%d %H:%M:%S") + timedelta(seconds=1)
    return topic or "csv", saved["lateness"], next_time.isoformat()


def versions(folder):
    with connection(folder) as db:
        return dict(db.execute("SELECT name,revision FROM versions"))


def kafka_logs(folder):
    return (folder / DB).is_file() and bool(metadata(folder)["topic"])


def log_lines(folder):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=FIELDS)
    writer.writeheader()
    writer.writerows(read(folder, "logs"))
    return stream.getvalue().splitlines(keepends=True)


def read(folder, name):
    with connection(folder) as db:
        if name == "rule3":
            # Join one current count per user to the retained rule 1 rows on demand.
            db.execute("BEGIN")
            counts = {r["user_id"]: r["fail_count"] for r in _rows(db, "rule3")}
            return [dict(r, login_success=0, fail_count=counts[r["user_id"]])
                    for r in _rows(db, "rule1") if r["user_id"] in counts]
        return list(_rows(db, name))


def _rows(db, name):
    for row, in db.execute("SELECT payload FROM results WHERE name=? ORDER BY rowid", (name,)):
        yield json.loads(row)


class Sink:
    """Apply withdrawals before additions at each closed Pathway processing time."""
    def __init__(self, folder, name):
        self.folder = folder
        self.name = name
        self.pending = {}
        self.lock = Lock()

    def change(self, key, row, time, is_addition):
        identity = str(key)
        payload = json.dumps(row, sort_keys=True, allow_nan=False)
        with self.lock:
            deletes, upserts = self.pending.setdefault(time, ([], []))
            (upserts if is_addition else deletes).append((self.name, identity, payload))

    def commit(self, time):
        with self.lock:
            if time not in self.pending:
                return
            deletes, upserts = self.pending[time]
            with connection(self.folder) as db:
                db.executemany("DELETE FROM results WHERE name=? AND identity=? AND payload=?", deletes)
                db.executemany("""
                    INSERT INTO results VALUES (?,?,?)
                    ON CONFLICT(name,identity) DO UPDATE SET payload=excluded.payload
                    WHERE results.payload != excluded.payload
                """, upserts)
                if db.total_changes:
                    db.execute("UPDATE versions SET revision=revision+1 WHERE name=?", (self.name,))
            del self.pending[time]

    def finish(self):
        for stamp in sorted(self.pending):
            self.commit(stamp)


if __name__ == "__main__":
    import sys
    print(*restart_info(Path(sys.argv[1]).resolve()))
