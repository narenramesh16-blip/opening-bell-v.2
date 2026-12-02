"""Host-local or PostgreSQL-backed persistence for one shared paper desk."""
import json
from pathlib import Path

from server import Desk


class PostgresJournal:
    def __init__(self, database_url):
        import psycopg

        self.connection_string = database_url
        self.connect = psycopg.connect
        self.error = psycopg.Error

    def load(self):
        with self.connect(self.connection_string, connect_timeout=5) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS opening_bell_journal "
                "(id integer PRIMARY KEY, snapshot jsonb NOT NULL)"
            )
            result = conn.execute("SELECT snapshot FROM opening_bell_journal WHERE id = 1").fetchone()
            return result[0] if result else None

    def save(self, snapshot):
        with self.connect(self.connection_string, connect_timeout=5) as conn:
            conn.execute(
                "INSERT INTO opening_bell_journal VALUES (1, %s::jsonb) "
                "ON CONFLICT (id) DO UPDATE SET snapshot = EXCLUDED.snapshot",
                (snapshot,),
            )


class HostedDesk(Desk):
    def __init__(self, path: Path, journal=None):
        self.journal = journal
        self.storage_error = False
        self.saved_snapshot = None
        if journal:
            data = journal.load()
            if data is not None:
                self.saved_snapshot = json.dumps(data, sort_keys=True, separators=(",", ":"))
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(self.saved_snapshot)
        super().__init__(path)

    def save(self):
        super().save()
        if not self.journal:
            return
        snapshot = json.dumps(json.loads(self.path.read_text()), sort_keys=True, separators=(",", ":"))
        if snapshot == self.saved_snapshot:
            return
        try:
            self.journal.save(snapshot)
        except self.journal.error:
            # Connection errors can include credentials. Retry on the next normal save.
            self.storage_error = True
            return
        self.saved_snapshot = snapshot
        self.storage_error = False
