"""Local progress, isolated by Telegram account. No chat text or media is stored."""

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def open_progress(path: Path, account: int, *, preview: bool = False):
    # Preview uses a disposable SQLite snapshot so duplicates within the preview
    # are counted exactly as in a real run, even for very large histories.
    with closing(sqlite3.connect("" if preview else path)) as db:
        if preview and path.exists():
            with closing(
                sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
            ) as original:
                original.execute("SELECT * FROM sqlite_schema LIMIT 1").fetchone()
                original.backup(db)
        if not preview:
            # A second sender must not race the first between sending and recording.
            db.execute("PRAGMA locking_mode=EXCLUSIVE")
            db.execute("BEGIN EXCLUSIVE")
        yield Progress(db, account, preview)


class Progress:
    def __init__(self, db: sqlite3.Connection, account: int, preview: bool):
        self.db = db
        self.account = account
        self.preview = preview
        db.executescript("""
            CREATE TABLE IF NOT EXISTS cursors (
                account INTEGER, mode TEXT, source INTEGER, destination INTEGER, last_id INTEGER,
                PRIMARY KEY (account, mode, source, destination)
            ) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS deliveries (
                account INTEGER, destination INTEGER, media TEXT,
                PRIMARY KEY (account, destination, media)
            ) WITHOUT ROWID;
        """)

    def positions(self, mode, source):
        return dict(
            self.db.execute(
                "SELECT destination, last_id FROM cursors WHERE account=? AND mode=? AND source=?",
                (self.account, mode, source),
            )
        )

    def advance(self, mode, source, destinations, last_id):
        with self.db:
            self.db.executemany(
                """INSERT INTO cursors VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT DO UPDATE SET last_id = max(last_id, excluded.last_id)""",
                ((self.account, mode, source, dest, last_id) for dest in destinations),
            )

    def delivered(self, destination, media):
        return (
            self.db.execute(
                "SELECT 1 FROM deliveries WHERE account=? AND destination=? AND media=?",
                (self.account, destination, media),
            ).fetchone()
            is not None
        )

    def record(self, destination, media):
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO deliveries VALUES (?, ?, ?)",
                (self.account, destination, media),
            )
