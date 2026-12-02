"""Where the app's own data lives: local JSON by default, Supabase (Postgres) when configured.

Both backends take the same rows, shaped like the tables in
supabase/migrations/001_init.sql, so switching is one environment variable.
Langfuse gets masked traces; this is the system of record.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import autonomy

# Fixed ids for the sample landlord, home and tenant. supabase/seed.sql inserts the same ones.
DEMO_LANDLORD_ID = "00000000-0000-4000-8000-000000000001"
DEMO_PROPERTY_ID = "00000000-0000-4000-8000-000000000101"
DEMO_TENANT_ID = "00000000-0000-4000-8000-000000000201"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _id() -> str:
    return str(uuid.uuid4())


class JsonBackend:
    name = "local JSON"

    def __init__(self, path: Path):
        self.path = Path(path)

    def _load(self) -> dict:
        return json.loads(self.path.read_text()) if self.path.exists() else {}

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=2, ensure_ascii=False))

    def insert(self, table: str, row: dict) -> None:
        data = self._load()
        data.setdefault(table, []).append(row)
        self._save(data)

    def upsert(self, table: str, rows: list[dict], key: tuple[str, ...]) -> None:
        data = self._load()
        existing = data.setdefault(table, [])
        for row in rows:
            match = next((r for r in existing if all(r.get(k) == row[k] for k in key)), None)
            if match:
                match.update(row)
            else:
                existing.append(row)
        self._save(data)

    def update(self, table: str, row_id: str, fields: dict) -> None:
        data = self._load()
        for r in data.get(table, []):
            if r.get("id") == row_id:
                r.update(fields)
        self._save(data)

    def select(self, table: str, **eq) -> list[dict]:
        return [r for r in self._load().get(table, []) if all(r.get(k) == v for k, v in eq.items())]


class SupabaseBackend:
    name = "Supabase"

    def __init__(self, client):
        self.client = client

    def insert(self, table: str, row: dict) -> None:
        self.client.table(table).insert(row).execute()

    def upsert(self, table: str, rows: list[dict], key: tuple[str, ...]) -> None:
        self.client.table(table).upsert(rows, on_conflict=",".join(key)).execute()

    def update(self, table: str, row_id: str, fields: dict) -> None:
        self.client.table(table).update(fields).eq("id", row_id).execute()

    def select(self, table: str, **eq) -> list[dict]:
        q = self.client.table(table).select("*")
        for k, v in eq.items():
            q = q.eq(k, v)
        return q.execute().data


class Repository:
    def __init__(self, backend, landlord_id: str = DEMO_LANDLORD_ID):
        self.db = backend
        self.landlord_id = landlord_id

    @classmethod
    def from_env(cls, state_file: Path) -> "Repository":
        url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        landlord = os.environ.get("LINTEL_LANDLORD_ID", DEMO_LANDLORD_ID)
        if url and key:
            from supabase import create_client

            return cls(SupabaseBackend(create_client(url, key)), landlord)
        return cls(JsonBackend(state_file), landlord)

    # autonomy -------------------------------------------------------------
    def load_autonomy(self) -> dict:
        rows = self.db.select("autonomy_state", landlord_id=self.landlord_id)
        if not rows:
            states = autonomy.seed()
            self.save_autonomy(states)
            return states
        return {r["topic"]: {k: r[k] for k in ("level", "decisions", "approved", "errors")} for r in rows}

    def save_autonomy(self, states: dict) -> None:
        rows = [{"landlord_id": self.landlord_id, "topic": t, **s, "updated_at": _now()} for t, s in states.items()]
        self.db.upsert("autonomy_state", rows, key=("landlord_id", "topic"))

    # one tenant message and what the agent did with it ---------------------
    def save_run(self, *, tenant_message: str, result: dict, trace_id: str | None) -> dict:
        """Stores the conversation, the tenant's message, and the draft (if any). Returns their ids."""
        ids = {"conversation_id": _id(), "message_id": _id(), "draft_id": None}
        self.db.insert("conversations", {"id": ids["conversation_id"], "landlord_id": self.landlord_id,
                                         "tenant_id": DEMO_TENANT_ID, "channel": "cli", "started_at": _now()})
        self.db.insert("messages", {"id": ids["message_id"], "conversation_id": ids["conversation_id"],
                                    "landlord_id": self.landlord_id, "sender": "tenant", "body": tenant_message,
                                    "trace_id": trace_id, "created_at": _now()})
        if result.get("draft"):
            ids["draft_id"] = _id()
            d, c = result["draft"], result["classification"]
            self.db.insert("drafts", {
                "id": ids["draft_id"], "message_id": ids["message_id"], "landlord_id": self.landlord_id,
                "topic": c["topic"], "urgency": c["urgency"], "body": d["reply"], "citations": d["citations"],
                "status": {"suggest": "suggested", "held": "held", "sent": "sent"}[result["decision"]["outcome"]],
                "validator_result": result["validation"], "trace_id": trace_id,
                "cost_usd": result.get("cost_usd"), "created_at": _now()})
        return ids

    def save_decision(self, draft_id: str, decision: str, final_body: str | None, distance: int | None) -> None:
        self.db.insert("landlord_decisions", {"id": _id(), "draft_id": draft_id, "landlord_id": self.landlord_id,
                                              "decision": decision, "final_body": final_body,
                                              "edit_distance": distance, "decided_at": _now()})
        self.db.update("drafts", draft_id, {"status": "rejected" if decision == "reject" else "sent"})

    # every run, with its cost: the record budgets and metrics are read from ---
    def save_agent_run(self, result: dict, trace_id: str | None) -> None:
        self.db.insert("run_costs", {
            "id": _id(), "landlord_id": self.landlord_id, "created_at": _now(),
            "topic": (result.get("classification") or {}).get("topic"),
            "outcome": result["decision"]["outcome"], "cost_usd": result.get("cost_usd", 0.0),
            "budget_level": (result.get("budget") or {}).get("level", "normal"),
            "draft_model": (result.get("budget") or {}).get("draft_model"), "trace_id": trace_id})

    def month_spend(self, month: str | None = None) -> float:
        """Spend so far in a calendar month (YYYY-MM, UTC). Defaults to the current month."""
        month = month or _now()[:7]
        rows = self.db.select("run_costs", landlord_id=self.landlord_id)
        return round(sum(float(r["cost_usd"] or 0) for r in rows if str(r["created_at"])[:7] == month), 6)

    def rows(self, table: str) -> list[dict]:
        return self.db.select(table, landlord_id=self.landlord_id)

    def audit(self, actor: str, event: str, topic: str | None = None, detail: dict | None = None) -> None:
        self.db.insert("audit_log", {"id": _id(), "landlord_id": self.landlord_id, "at": _now(), "actor": actor,
                                     "topic": topic, "event": event, "detail": detail or {}})
