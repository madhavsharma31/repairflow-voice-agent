"""Opt-in integration tests against dedicated demo containers. Never use a production DSN."""
import os
import pytest
from repair_agent.storage import DatabaseStore

pytestmark=pytest.mark.skipif(os.getenv("RUN_LIVE_DB_TESTS")!="1",reason="Dedicated local PostgreSQL/MongoDB containers required")
@pytest.fixture
def db():
    from dotenv import load_dotenv
    load_dotenv()
    store=DatabaseStore()
    store.reset()
    yield store
    store.close()

def test_postgres_unique_slot(db):
    import psycopg
    with pytest.raises(psycopg.errors.UniqueViolation):
        with db.conn.transaction():
            with db.conn.cursor() as c:
                c.execute("UPDATE schedule SET technician_id='T1',slot='09:00' WHERE visit_id='V02'")
    assert len(db.schedule())==10

def test_db_cancel_log_and_waitlist(db):
    o=db.execute(visit_id="V03",keypad="1",reply="Actually, I will not be home")
    assert o["outcome"]=="cancelled_waitlist_filled" and not o.get("audit_pending")
    assert len(db.schedule())==10
    assert any(r["visit_id"]=="WC11" for r in db.schedule())
    doc=db.logs.find_one({"event_id":o["event_id"]})
    assert doc["outcome"]=="cancelled_waitlist_filled"

def test_mongo_handoff_and_optout(db):
    o=db.execute(visit_id="V03",keypad="1",reply="Do not call me again")
    assert o["human"] and db.logs.count_documents({"sent_to_human":True})==1
    with pytest.raises(ValueError,match="opted out"):
        db.execute(visit_id="V03",keypad="1",reply="hello")


def test_linked_clarification_live(db):
    from repair_agent.clarification import continue_visit
    first = db.execute(visit_id="V03", keypad="1", reply="Washer not working at 2 pm")
    assert first["outcome"] == "missing_details"
    original = db.logs.find_one({"event_id": first["event_id"]})
    result = continue_visit(db, first, problem="Washer not working", landmark="blue gate",
                            preferred_slot="14:00", reviewed=True)
    assert result["outcome"] == "confirmed"
    assert db.logs.find_one({"event_id": first["event_id"]}) == original
    assert db.logs.find_one({"event_id": result["event_id"]})["follow_up_to"] == first["event_id"]
    with pytest.raises(ValueError, match="stale"):
        continue_visit(db, first, problem="Washer not working", landmark="blue gate",
                       preferred_slot="14:00", reviewed=True)


def test_faq_evidence_stored_live(db, monkeypatch):
    monkeypatch.setenv("REPAIRFLOW_RAG_MODE", "keyword")
    result = db.execute(visit_id="V03", keypad="1",
                        reply="problem: washer leaking; landmark: blue gate; 14:00",
                        question="What is the initial assessment charge?")
    assert result["outcome"] == "confirmed"
    record = db.logs.find_one({"event_id":result["event_id"]})
    assert record["faq_source"] == "inspection"
    assert record["faq_retrieval"]["method"] == "keyword"
