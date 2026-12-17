"""Tiny JSON-file backed store for the POC.

Production: replace with PostgreSQL (see docs/DESIGN.md section 9) and object storage.
Audit events are append-only.
"""
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class Store:
    def __init__(self, data_dir: str):
        self.dir = Path(data_dir)
        (self.dir / "uploads").mkdir(parents=True, exist_ok=True)
        (self.dir / "runs").mkdir(parents=True, exist_ok=True)
        (self.dir / "outputs").mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self._state_file = self.dir / "state.json"
        self.state: dict = {"files": {}, "rules": {}, "templates": {}, "runs": {}, "audit": [], "transformations": {}}
        if self._state_file.exists():
            self.state.update(json.loads(self._state_file.read_text()))
        self.state.setdefault("transformations", {})

    def save(self) -> None:
        with self.lock:
            tmp = self._state_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.state))
            tmp.replace(self._state_file)

    def audit(self, actor: str, action: str, entity_type: str, entity_id: str, detail: dict | None = None):
        with self.lock:
            self.state["audit"].append(
                {"id": new_id(), "timestamp": now(), "actor": actor, "action": action,
                 "entityType": entity_type, "entityId": entity_id, "detail": detail or {}}
            )
            self.save()

    # run results (exceptions, anomalies, corrections) live in their own file
    def _run_path(self, run_id: str) -> Path:
        return self.dir / "runs" / f"{run_id}.json"

    def load_results(self, run_id: str) -> dict:
        p = self._run_path(run_id)
        if not p.exists():
            return {"exceptions": [], "anomalies": [], "corrections": []}
        return json.loads(p.read_text())

    def save_results(self, run_id: str, results: dict) -> None:
        with self.lock:
            p = self._run_path(run_id)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(results))
            tmp.replace(p)


from app.config import settings  # noqa: E402

store = Store(settings.data_dir)
