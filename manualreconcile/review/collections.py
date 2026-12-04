"""Store operator review collections consisting of existing snapshot-operation pairs."""

from dataclasses import dataclass
import json

from .readiness import report, totals
from .worklog import checked_text, keytime, NoteConflict


@dataclass(frozen=True)
class Collection:
    id: int
    title: str
    purpose: str
    owner: str
    selected: tuple[tuple[str, str], ...]
    updated: str
    generation: int


class Collections:
    def __init__(self, log):
        self.log = log
        with log.connection() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS review_collection (
                    id INTEGER PRIMARY KEY,
                    title TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    owner TEXT NOT NULL,
                    selected TEXT NOT NULL,
                    updated TEXT NOT NULL,
                    generation INTEGER NOT NULL
                )
            """)

    @staticmethod
    def read(row):
        data = dict(row)
        data["selected"] = tuple(tuple(item) for item in json.loads(data["selected"]))
        return Collection(**data)

    def find(self, text=""):
        terms = text.casefold().split()
        with self.log.connection() as db:
            rows = db.execute("SELECT * FROM review_collection ORDER BY title COLLATE NOCASE, id").fetchall()
        return tuple(self.read(row) for row in rows if all(
            term in " ".join((row["title"], row["owner"], row["purpose"])).casefold() for term in terms
        ))

    def save(self, title, purpose, owner, selected, prior=None):
        title = checked_text(title, "a collection name", 140)
        purpose = checked_text(purpose, "a purpose", 1200)
        owner = checked_text(owner, "an owner", 120)
        if not 1 <= len(selected) <= 100 or len(set(selected)) != len(selected):
            raise ValueError("Choose between 1 and 100 different snapshot and operation pairs.")
        allowed = self.log.manuals.operations()
        for snapshot, operation in selected:
            try:
                self.log.snapshots.get(snapshot)
            except KeyError as error:
                raise ValueError(f"Unknown snapshot: {snapshot}") from error
            if operation not in allowed:
                raise ValueError(f"Unknown operation: {operation}")
        payload = json.dumps(selected, ensure_ascii=False, separators=(",", ":"))
        updated = keytime()
        values = (title, purpose, owner, payload, updated)
        with self.log.connection() as db:
            if prior is None:
                cursor = db.execute("""
                    INSERT INTO review_collection (title, purpose, owner, selected, updated, generation)
                    VALUES (?, ?, ?, ?, ?, 1)""", values)
                ident = cursor.lastrowid
            else:
                ident = prior.id
                cursor = db.execute("""
                    UPDATE review_collection
                    SET title=?, purpose=?, owner=?, selected=?, updated=?, generation=generation+1
                    WHERE id=? AND generation=?
                """, (*values, ident, prior.generation))
                if cursor.rowcount != 1:
                    raise NoteConflict("Reload the collection before saving overlapping changes.")
            row = db.execute("SELECT * FROM review_collection WHERE id=?", (ident,)).fetchone()
        return self.read(row)

    def remove(self, prior):
        with self.log.connection() as db:
            cursor = db.execute("DELETE FROM review_collection WHERE id=? AND generation=?",
                                (prior.id, prior.generation))
            if cursor.rowcount != 1:
                raise NoteConflict("Reload the collection before removing it.")

    def evaluate(self, pairs):
        results = []
        missing = []
        for snapshot, operation in pairs:
            try:
                checks = report(self.log.snapshots, self.log.manuals, snapshot=snapshot, operation=operation)
            except KeyError:
                missing.append((snapshot, operation))
            else:
                results.extend(checks)
        return tuple(results), tuple(missing), totals(results)
