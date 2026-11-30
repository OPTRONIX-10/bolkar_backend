"""SQLite document store and audit log. Document images are never written here."""

import json
import re
import sqlite3
from threading import RLock
from typing import Any

from ..domain.models import Application, Scheme, now


class Store:
    def __init__(self, path: str):
        self._lock = RLock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.executescript("""
            create table if not exists items (kind text, id text, body text not null, primary key (kind, id));
            create table if not exists audit (id integer primary key, at text, event text, engine text, body text not null);
        """)

    def save_scheme(self, scheme: Scheme) -> None:
        scheme.updated_at = now()
        self._save("scheme", scheme)

    def schemes(self, published_only: bool = False) -> list[Scheme]:
        found = [Scheme.model_validate_json(b) for b in self._all("scheme")]
        return [s for s in found if s.status == "published" or not published_only]

    def scheme(self, scheme_id: str) -> Scheme | None:
        return next((s for s in self.schemes() if s.id == scheme_id), None)

    def save_application(self, application: Application, expect: tuple[str, int] | None = None) -> bool:
        """Save; with `expect`, only if the stored (status, version) still matches."""
        with self._lock:
            current = self.application(application.id)
            if expect and (current is None or (current.status, current.version) != expect):
                return False
            self._save("application", application)
            return True

    def applications(self) -> list[Application]:
        found = [Application.model_validate_json(b) for b in self._all("application")]
        return sorted(found, key=lambda a: a.submitted_at, reverse=True)

    def application(self, application_id: str) -> Application | None:
        return next((a for a in self.applications() if a.id == application_id), None)

    def latest_for(self, citizen_id: str) -> Application | None:
        return next((a for a in self.applications() if a.citizen_id == citizen_id), None)

    def audit(self, event: str, engine: str, **body: Any) -> None:
        with self._lock, self._db:
            self._db.execute("insert into audit (at, event, engine, body) values (?, ?, ?, ?)",
                             (now().isoformat(), event, engine, mask(json.dumps(body, ensure_ascii=False, default=str))))

    def audit_entries(self, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute("select id, at, event, engine, body from audit order by id desc limit ?", (limit,)).fetchall()
        return [{"id": r[0], "at": r[1], "event": r[2], "engine": r[3], "body": json.loads(r[4])} for r in rows]

    def _save(self, kind: str, item: Scheme | Application) -> None:
        with self._lock, self._db:
            self._db.execute("insert or replace into items values (?, ?, ?)", (kind, item.id, item.model_dump_json()))

    def _all(self, kind: str) -> list[str]:
        with self._lock:
            return [r[0] for r in self._db.execute("select body from items where kind = ? order by rowid", (kind,))]


def mask(text: str) -> str:
    """Hide all but the last four digits of identity and account numbers."""
    return re.sub(r"(?<![\w-])\d(?:[ ]?\d){7,}(?![\w-])", lambda m: "XXXX" + re.sub(r"\D", "", m[0])[-4:], text)
