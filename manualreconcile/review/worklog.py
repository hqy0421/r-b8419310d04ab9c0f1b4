"""Keep local review notes and bookmarked source passages in a separate ledger."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import sqlite3
from pathlib import Path

from ..evidence import collect


TOPICS = ("Missing observation", "Manual ambiguity", "Training note", "Packet check")
STATES = ("Open", "Waiting", "Closed")


@dataclass(frozen=True)
class WorkNote:
    id: int
    snapshot: str
    operation: str
    slot: str
    citation: str
    title: str
    topic: str
    state: str
    owner: str
    notes: str
    created: str
    updated: str
    revision: int


class NoteConflict(ValueError):
    """The displayed note was no longer the latest revision."""


def checked_text(item, label, limit):
    if not isinstance(item, str) or not item.strip() or len(item) > limit:
        raise ValueError(f"Enter {label} using at most {limit} characters.")
    return item.strip()


def keytime():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Log:
    def __init__(self, path, snapshots, manuals):
        self.path = Path(path)
        self.snapshots = snapshots
        self.manuals = manuals
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS work_note (
                    id INTEGER PRIMARY KEY,
                    snapshot TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    slot TEXT NOT NULL,
                    citation TEXT NOT NULL,
                    title TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    state TEXT NOT NULL,
                    owner TEXT NOT NULL,
                    notes TEXT NOT NULL,
                    created TEXT NOT NULL,
                    updated TEXT NOT NULL,
                    revision INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS work_note_context ON work_note(snapshot, operation, slot);
            """)

    @contextmanager
    def connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=8)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def context(self, data):
        try:
            snapshot = self.snapshots.get(data["snapshot"])
            operation = data["operation"]
            slot = data["slot"]
            citation = data["citation"]
        except KeyError as error:
            raise ValueError("Choose a registered snapshot and operation.") from error
        if operation not in self.manuals.operations():
            raise ValueError("Choose an operation in the catalog.")
        slots = tuple(item.slot for item in snapshot.components)
        if slot and slot not in slots:
            raise ValueError("Choose a slot in the selected snapshot.")
        if citation:
            if not slot:
                raise ValueError("Choose the component slot before attaching a passage.")
            findings = (finding for unit in collect(snapshot, operation, self.manuals)
                        if unit.slot == slot for finding in unit.findings)
            if not any(finding.passage.id == citation for finding in findings):
                raise ValueError("The passage is outside this slot's review.")
        return snapshot.id, operation, slot, citation

    def form(self, data):
        topic = data.get("topic")
        state = data.get("state")
        if topic not in TOPICS or state not in STATES:
            raise ValueError("Choose a note topic and status.")
        return (
            *self.context(data), checked_text(data.get("title"), "a title", 140),
            topic, state, checked_text(data.get("owner"), "an owner", 120),
            checked_text(data.get("notes"), "review notes", 3500),
        )

    def save(self, data, previous=None):
        form = self.form(data)
        now = keytime()
        with self.connection() as db:
            if previous is None:
                cursor = db.execute("""
                    INSERT INTO work_note (snapshot, operation, slot, citation, title, topic,
                        state, owner, notes, created, updated, revision)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                """, (*form, now, now))
                key = cursor.lastrowid
            else:
                key = previous.id
                cursor = db.execute("""
                    UPDATE work_note SET snapshot=?, operation=?, slot=?, citation=?, title=?, topic=?,
                        state=?, owner=?, notes=?, updated=?, revision=revision+1
                    WHERE id=? AND revision=?
                """, (*form, now, previous.id, previous.revision))
                if cursor.rowcount != 1:
                    raise NoteConflict("This note was changed. Reload before adding edits.")
            record = db.execute("SELECT * FROM work_note WHERE id = ?", (key,)).fetchone()
        return WorkNote(**dict(record))

    def find(self, *, snapshot=None, operation=None, state=None, topic=None, query=""):
        filters = [(column, value) for column, value in (("snapshot", snapshot), ("operation", operation),
                    ("state", state), ("topic", topic)) if value]
        where = " AND ".join(f"{column} = ?" for column, _ in filters)
        clause = f"WHERE {where}" if where else ""
        with self.connection() as db:
            rows = db.execute(
                f"SELECT * FROM work_note {clause} ORDER BY updated DESC, id DESC",
                tuple(value for _, value in filters),
            ).fetchall()
        words = query.casefold().split()
        result = []
        for row in rows:
            haystack = " ".join(str(row[key]) for key in ("title", "owner", "notes", "slot", "citation")).casefold()
            if all(word in haystack for word in words):
                result.append(WorkNote(**dict(row)))
        return tuple(result)

    def candidates(self, snapshot, operation, slot):
        if not snapshot or not operation or not slot:
            return ()
        try:
            equipment = self.snapshots.get(snapshot)
        except KeyError:
            return ()
        return tuple(finding.passage.id for unit in collect(equipment, operation, self.manuals)
                     if unit.slot == slot for finding in unit.findings)
