"""Explicit operator-reviewed continuation of a missing-details interaction."""
from .domain import SLOTS


def can_clarify(result):
    return (result.get("outcome") == "missing_details"
            and result.get("keypad") in ("1", "3")
            and result.get("details", {}).get("intent") in ("confirm", "reschedule")
            and not result.get("details", {}).get("urgent"))


def clarification_prompt(result):
    """Ask only for missing information using simple, predictable wording."""
    if not can_clarify(result):
        return None
    details = result["details"]
    questions = []
    if not details.get("problem"):
        questions.append("What is wrong with your appliance?")
    if not details.get("landmark"):
        questions.append("What is the nearest landmark to your address?")
    if not details.get("preferred_slot"):
        questions.append("Which visit time works for you: 9 AM, 11 AM, 2 PM, or 4 PM?")
    return " ".join(questions) or None


def validate_parent(parent, args):
    """Require the most recent, eligible call for the same visit and keypad."""
    if not parent or (str(parent["event_id"]) != args["follow_up_to"]
                      or parent["outcome"] != "missing_details"
                      or parent["keypad"] != args["keypad"]
                      or args["keypad"] not in ("1", "3")
                      or args.get("reviewed_slot") not in SLOTS):
        raise ValueError("This clarification is stale or ineligible. Review the latest visit.")


def continue_visit(db, previous, *, problem, landmark, preferred_slot, reviewed):
    if not can_clarify(previous):
        raise ValueError("This interaction requires human review.")
    if not reviewed:
        raise ValueError("Verify the details with the customer first.")

    def clean(value):
        return " ".join(value.replace(";", " ").replace(",", " ").split())

    problem, landmark = clean(problem), clean(landmark)
    if not problem or not landmark or preferred_slot not in SLOTS:
        raise ValueError("Provide a repair problem, landmark and an exact visit slot.")
    reply = f"Problem: {problem}; Landmark: {landmark}; Time: {preferred_slot}"
    return db.execute(
        visit_id=previous["visit_id"], keypad=previous["keypad"], reply=reply,
        question=previous.get("question", ""), model_mode=previous["model_mode"],
        follow_up_to=previous["event_id"], reviewed_slot=preferred_slot,
    )


def resolved_handoff_ids(handoffs, successful_followups):
    """Derive clarification status without rewriting the original audit documents."""
    parents = {row["event_id"]: row.get("follow_up_to") for row in handoffs}
    resolved = set()
    for result in successful_followups:
        parent = result.get("follow_up_to")
        while parent in parents and parent not in resolved:
            resolved.add(parent)
            parent = parents[parent]
    return resolved
