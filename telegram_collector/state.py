"""Local progress, isolated by Telegram account. No chat text or media is stored."""

import sqlite3
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path


def status_lines(settings):
    """Report only configured routes. Never open a Telegram session to look up names."""
    path = settings.database
    empty = "No saved progress for these chats yet."
    if not path.exists():
        yield empty
        return
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='cursors'").fetchone():
            yield empty
            return
        routes = db.execute(
            """SELECT account, destination, source, mode, last_id FROM cursors
               ORDER BY account, destination, source, mode"""
        )
        counts = db.execute(
            "SELECT account, destination, count(*) FROM deliveries GROUP BY account, destination"
        )
        targets = {
            (account, dest): [f"  Saved deliveries: {count}"]
            for account, dest, count in counts
            if dest in settings.destinations
        }
        for account, dest, source, mode, last_id in routes:
            if dest in settings.destinations and source in settings.sources:
                targets.setdefault((account, dest), ["  Saved deliveries: 0"]).append(
                    f"  From {source} | {mode} | Last scanned ID: {last_id}"
                )
    if not targets:
        yield empty
    for (account, dest), lines in sorted(targets.items()):
        yield f"Account {account} | Destination {dest}"
        yield from lines


@contextmanager
def open_progress(path: Path, account: int, *, preview: bool = False):
    # Preview uses a disposable SQLite snapshot so duplicates within the preview
    # are counted exactly as in a real run, even for very large histories.
    with ExitStack() as stack:
        if not preview:
            # Keep the sender lock across commits without blocking read-only status.
            # SQLite releases it on process exit, even after an interrupted send.
            lock = stack.enter_context(closing(sqlite3.connect(f"{path}.lock", timeout=0)))
            lock.execute("BEGIN EXCLUSIVE")
        db = stack.enter_context(closing(sqlite3.connect("" if preview else path)))
        if preview and path.exists():
            with closing(
                sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
            ) as original:
                original.execute("SELECT * FROM sqlite_schema LIMIT 1").fetchone()
                original.backup(db)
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
