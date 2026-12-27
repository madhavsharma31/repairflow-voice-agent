from __future__ import annotations
from datetime import date, timedelta
from typing import Literal, TypedDict, Any
from pydantic import BaseModel, Field

SLOTS = ("09:00", "11:00", "14:00", "16:00")
TECHS = ("T1", "T2", "T3")

class Details(BaseModel):
    problem: str | None = None
    landmark: str | None = None
    preferred_slot: str | None = Field(default=None, description="Exact 24h slot HH:MM, or null. Never invent.")
    intent: Literal["confirm","cancel","reschedule","unclear","opt_out"] = "unclear"
    urgent: bool = False

class State(TypedDict, total=False):
    visit_id: str
    keypad: str
    reply: str
    question: str
    call_status: str
    message: str
    details: dict[str, Any]
    faq_answer: str | None
    faq_source: str | None
    faq_retrieval: dict[str, Any]
    reason: str
    outcome: str
    schedule: list[dict]
    waiting: list[dict]
    audit: list[dict]
    human: bool
    event_id: str
    follow_up_to: str | None
    reviewed_slot: str | None
    visit_date: str
    model_mode: str

def seed(today: date | None = None):
    tomorrow = (today or date.today()) + timedelta(days=1)
    customers = [{"customer_id":f"C{i:02}", "name":f"Mock customer {i}", "contact_allowed":True} for i in range(1,15)]
    visits=[]; schedule=[]
    for i in range(10):
        visit_id=f"V{i+1:02}"; tech=TECHS[i//4]; slot=SLOTS[i%4]
        visits.append({"visit_id":visit_id,"customer_id":customers[i]["customer_id"],"visit_date":str(tomorrow),"status":"booked","appliance":("washer","refrigerator","microwave")[i%3]})
        schedule.append({"visit_id":visit_id,"technician_id":tech,"visit_date":str(tomorrow),"slot":slot})
    waiting=[{"customer_id":customers[i]["customer_id"],"position":i-9,"appliance":"washer"} for i in range(10,14)]
    return {"customers":customers,"visits":visits,"schedule":schedule,"waiting":waiting,"technicians":[{"technician_id":t,"name":f"Technician {j+1}"} for j,t in enumerate(TECHS)]}
