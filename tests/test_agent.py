import pytest
from repair_agent.domain import seed
from repair_agent.cases import CASES
from repair_agent.graph import run_visit
from repair_agent.extraction import extract
from repair_agent.rag import answer

@pytest.mark.parametrize("case",CASES)
def test_required_cases(case):
    no,key,reply,question,outcome=case
    data=seed()
    out=run_visit(visit_id="V03",keypad=key,reply=reply,question=question,schedule=data["schedule"],waiting=data["waiting"],visit_date=data["visits"][0]["visit_date"])
    assert out["outcome"]==outcome
    assert len({(r["technician_id"],r["visit_date"],r["slot"]) for r in out["schedule"]})==len(out["schedule"])
    assert len(out["audit"])>=2
    if outcome!="cancelled_waitlist_filled": assert out["human"]

def test_hindi():
    d=extract("समस्या: फ्रिज ठंडा नहीं; लैंडमार्क: मंदिर; समय: शाम 4","reschedule")
    assert d.preferred_slot=="16:00" and d.landmark=="मंदिर" and d.problem=="फ्रिज ठंडा नहीं"
def test_faq():
    a,source=answer("What is the inspection visit fee?")
    assert source=="inspection" and "199" in a
    assert answer("How much will the repair cost?")[1] is None
def test_reschedule_to_available_slot():
    data=seed()
    out=run_visit(visit_id="V01",keypad="3",reply="problem: washer leaking; landmark: blue gate; 16:00",schedule=data["schedule"],waiting=data["waiting"],visit_date=data["visits"][0]["visit_date"])
    assert out["outcome"]=="rescheduled" and len(out["schedule"])==11 and len(out["waiting"])==3
def test_confirm():
    d=seed()
    out=run_visit(visit_id="V01",keypad="1",reply="problem: washer leaking; landmark: blue gate; 09:00",schedule=d["schedule"],waiting=d["waiting"],visit_date=d["visits"][0]["visit_date"])
    assert out["outcome"]=="confirmed" and len(out["schedule"])==10

def test_training_examples():
    import json
    from pathlib import Path
    for line in Path("data/training_examples.jsonl").read_text(encoding="utf-8").splitlines():
        row=json.loads(line)
        assert extract(row["input"],row["keypad_intent"]).model_dump()==row["output"]

def test_optout_persists():
    from repair_agent.storage import MemoryStore
    db=MemoryStore();db.execute(visit_id="V03",keypad="1",reply="Do not call me again")
    with pytest.raises(ValueError,match="opted out"):
        db.execute(visit_id="V03",keypad="1",reply="confirmed")
    assert len(db.responses)==1

def test_every_call_has_a_document():
    import mongomock
    from repair_agent.storage import MemoryStore
    db=MemoryStore(mongomock.MongoClient().repair.calls)
    for i in range(1,11):
        db.execute(visit_id=f"V{i:02}",keypad="no_answer")
    assert db.documents.count_documents({"sent_to_human":True})==10
    assert len(db.responses)==10

def test_model_timeout_handoff():
    d=seed()
    o=run_visit(visit_id="V03",keypad="1",reply="problem: washer; landmark: gate; 14:00",schedule=d["schedule"],waiting=d["waiting"],visit_date=d["visits"][0]["visit_date"],model_mode="fault")
    assert o["outcome"]=="extraction_failed" and o["human"]
    assert o["schedule"]==d["schedule"]

def test_full_day():
    from repair_agent.storage import MemoryStore
    from repair_agent.batch import run_day
    db=MemoryStore()
    result=run_day(db)
    assert len(result["calls"])==10
    assert all(r["outcome"] in {"cancelled_waitlist_filled","no_answer","confirmed"} for r in result["calls"])
    assert len(result["schedule"])==10 and len(result["waiting_list"])==3
    assert len(db.responses)==10


def test_local_model_guard_and_schema(monkeypatch):
    import json
    import io
    import urllib.request
    from repair_agent.extraction import extract
    def mock_urlopen(request, timeout):
        body=json.loads(request.data)
        assert body["response_format"]["type"]=="json_object"
        assert body["response_format"]["schema"]["properties"]["intent"]
        result={"problem":"imaginary damage","landmark":"invented landmark","preferred_slot":"16:00","intent":"cancel","urgent":False}
        payload={"choices":[{"message":{"content":json.dumps(result)}}]}
        return io.BytesIO(json.dumps(payload).encode())
    monkeypatch.setattr(urllib.request,"urlopen",mock_urlopen)
    result=extract("problem: washer leaking; landmark: blue gate; 09:00","confirm","local")
    assert result.problem=="washer leaking" and result.landmark=="blue gate"
    assert result.preferred_slot=="09:00"
    assert result.intent=="unclear"  # model disagreed, never auto-cancel

@pytest.mark.parametrize("key,reply", [
    ("1", "Please don't cancel my visit"),
    ("1", "Can I cancel?"),
    ("2", "Please keep my appointment"),
    ("2", "Do not cancel"),
    ("1", "रद्द मत करो"),
])
def test_uncertain_cancellation_keeps_booking(key, reply):
    from repair_agent.storage import MemoryStore
    db = MemoryStore()
    before = db.snapshot()
    result = db.execute(visit_id="V03", keypad=key, reply=reply)
    assert result["human"]
    assert db.snapshot() == before


def test_final_message_matches_cancellation():
    from repair_agent.storage import MemoryStore
    result = MemoryStore().execute(visit_id="V03", keypad="1", reply="Actually, I will not be home")
    assert result["outcome"] == "cancelled_waitlist_filled"
    assert "cancelled" in result["message"].lower()
