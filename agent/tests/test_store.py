"""Repository layer against local JSON and a fake Supabase client (no network)."""

from agent import autonomy
from agent.store import JsonBackend, Repository, SupabaseBackend


class FakeQuery:
    def __init__(self, db, table):
        self.db, self.table, self.op, self.payload, self.filters, self.kw = db, table, None, None, [], {}

    def insert(self, row):
        self.op, self.payload = "insert", row
        return self

    def upsert(self, rows, **kw):
        self.op, self.payload, self.kw = "upsert", rows, kw
        return self

    def update(self, fields):
        self.op, self.payload = "update", fields
        return self

    def select(self, cols):
        self.op = "select"
        return self

    def eq(self, k, v):
        self.filters.append((k, v))
        return self

    def execute(self):
        self.db.log.append((self.op, self.table, self.payload, list(self.filters), self.kw))
        rows = self.db.tables.setdefault(self.table, [])
        if self.op == "insert":
            rows.append(dict(self.payload))
        elif self.op == "upsert":
            keys = self.kw["on_conflict"].split(",")
            for r in self.payload:
                m = next((x for x in rows if all(x[k] == r[k] for k in keys)), None)
                m.update(r) if m else rows.append(dict(r))
        elif self.op == "update":
            for r in rows:
                if all(r.get(k) == v for k, v in self.filters):
                    r.update(self.payload)
        data = [r for r in rows if all(r.get(k) == v for k, v in self.filters)] if self.op == "select" else []
        return type("Resp", (), {"data": data})()


class FakeSupabase:
    def __init__(self):
        self.tables, self.log = {}, []

    def table(self, name):
        return FakeQuery(self, name)


RESULT = {
    "classification": {"topic": "repair", "urgency": "normal", "disputes_money": False, "reason": "x"},
    "draft": {"reply": "Hi (lease §6.2)", "citations": ["§6.2"], "needs_landlord": False},
    "validation": {"passed": True, "code_issues": [], "model_issues": []},
    "decision": {"outcome": "held", "level": 1, "reason": "x"},
    "cost_usd": 0.0123,
}


def _exercise(repo):
    states = repo.load_autonomy()
    assert states == autonomy.seed()  # first load seeds the starting records
    autonomy.record(states["repair"], "edit")
    repo.save_autonomy(states)
    assert repo.load_autonomy()["repair"]["decisions"] == 40
    ids = repo.save_run(tenant_message="Tap leaks, call 0612345678", result=RESULT, trace_id="t1")
    repo.save_decision(ids["draft_id"], "edit", "Hi, fixed (lease §6.2)", 7)
    repo.audit("landlord", "edit", "repair", {"edit_distance": 7})
    return ids


def test_supabase_backend_writes_the_same_rows():
    fake = FakeSupabase()
    ids = _exercise(Repository(SupabaseBackend(fake), landlord_id="L1"))
    t = fake.tables
    assert len(t["autonomy_state"]) == 5 and all(r["landlord_id"] == "L1" for r in t["autonomy_state"])
    assert t["messages"][0]["body"] == "Tap leaks, call 0612345678"  # system of record keeps the original
    draft = t["drafts"][0]
    assert draft["id"] == ids["draft_id"] and draft["status"] == "sent" and draft["citations"] == ["§6.2"]
    assert t["landlord_decisions"][0]["edit_distance"] == 7
    assert t["audit_log"][0]["event"] == "edit"
    upserts = [entry for entry in fake.log if entry[0] == "upsert"]
    assert upserts[0][4] == {"on_conflict": "landlord_id,topic"}


def test_json_backend(tmp_path):
    path = tmp_path / "state.json"
    ids = _exercise(Repository(JsonBackend(path)))
    again = Repository(JsonBackend(path))
    assert again.load_autonomy()["repair"]["decisions"] == 40
    assert again.db.select("drafts", id=ids["draft_id"])[0]["status"] == "sent"


def test_reject_marks_draft_rejected(tmp_path):
    repo = Repository(JsonBackend(tmp_path / "s.json"))
    ids = repo.save_run(tenant_message="x", result=RESULT, trace_id=None)
    repo.save_decision(ids["draft_id"], "reject", None, None)
    assert repo.db.select("drafts", id=ids["draft_id"])[0]["status"] == "rejected"


def test_safety_alert_stores_message_without_draft(tmp_path):
    repo = Repository(JsonBackend(tmp_path / "s.json"))
    ids = repo.save_run(tenant_message="gas!", result={"decision": {"outcome": "alert"}}, trace_id=None)
    assert ids["draft_id"] is None and repo.db.select("drafts") == []
