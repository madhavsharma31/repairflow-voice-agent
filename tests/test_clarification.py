import mongomock
import pytest
from repair_agent.clarification import can_clarify, clarification_prompt, continue_visit, resolved_handoff_ids
from repair_agent.storage import MemoryStore


def missing(db):
    return db.execute(visit_id="V03", keypad="1",
                      reply="My washing machine is not working at 2 p.m.")


def followup(db, previous, **changes):
    fields = {"problem": "washing machine not working", "landmark": "blue gate",
              "preferred_slot": "14:00", "reviewed": True}
    fields.update(changes)
    return continue_visit(db, previous, **fields)


def test_operator_clarifies_and_links_history():
    db = MemoryStore(mongomock.MongoClient().repair.calls)
    initial = missing(db)
    assert can_clarify(initial)
    assert clarification_prompt(initial) == "What is the nearest landmark to your address?"
    before = db.documents.find_one({"event_id": initial["event_id"]})
    assert initial["outcome"] == "missing_details"
    result = followup(db, initial)
    assert result["outcome"] == "confirmed"
    assert initial["schedule"] == result["schedule"]
    assert result["details"]["landmark"] == "blue gate"
    assert db.documents.find_one({"event_id": initial["event_id"]}) == before
    retry_log = db.documents.find_one({"event_id": result["event_id"]})
    assert retry_log["follow_up_to"] == initial["event_id"]
    assert retry_log["reviewed_slot"] == "14:00"
    assert resolved_handoff_ids([before], [retry_log]) == {initial["event_id"]}
    with pytest.raises(ValueError, match="stale"):
        followup(db, initial)


@pytest.mark.parametrize("changes", [
    {"reviewed": False},
    {"problem": ""},
    {"landmark": "   "},
    {"preferred_slot": None},
    {"preferred_slot": "18:00"},
])
def test_unverified_or_incomplete_retry_changes_nothing(changes):
    db = MemoryStore()
    initial = missing(db)
    before = db.snapshot()
    with pytest.raises(ValueError):
        followup(db, initial, **changes)
    assert db.snapshot() == before
    assert len(db.responses) == 1


@pytest.mark.parametrize("reply", ["Do not call me again", "There is a burning smell",
                                   "Should I cancel?", "Come sometime after lunch"])
def test_do_not_bypass_other_handoffs(reply):
    db = MemoryStore()
    result = db.execute(visit_id="V03", keypad="1", reply=reply)
    before = db.snapshot()
    assert result["human"] and not can_clarify(result)
    with pytest.raises(ValueError):
        followup(db, result)
    assert db.snapshot() == before


def test_retry_keeps_booking_on_conflicting_time():
    db = MemoryStore()
    initial = missing(db)
    before = db.snapshot()
    result = followup(db, initial, problem="Washer leaking since 16:00")
    assert result["outcome"] == "ambiguous_handoff"
    assert db.snapshot() == before


def test_retry_cannot_automatically_cancel():
    db = MemoryStore()
    initial = missing(db)
    before = db.snapshot()
    result = followup(db, initial, problem="cancel my visit")
    assert result["outcome"] == "ambiguous_handoff"
    assert db.snapshot() == before


def test_clarification_applies_only_to_the_latest_visit():
    db = MemoryStore()
    initial = missing(db)
    newer = db.execute(visit_id="V03", keypad="no_answer")
    assert newer["human"]
    with pytest.raises(ValueError, match="stale"):
        followup(db, initial)


def test_linked_success_resolves_earlier_clarification_chain():
    history = [{"event_id": "first"}, {"event_id": "second", "follow_up_to": "first"},
               {"event_id": "unrelated"}]
    assert resolved_handoff_ids(history, [{"follow_up_to": "second"}]) == {"first","second"}
