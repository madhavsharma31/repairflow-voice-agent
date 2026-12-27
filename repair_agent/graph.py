from __future__ import annotations
from copy import deepcopy
from uuid import uuid4
from langgraph.graph import StateGraph, START, END
from langsmith import traceable
from .domain import State,SLOTS,TECHS
from .extraction import extract,OPTOUT,URGENT
from .rag import answer_with_evidence

def event(s:State,node:str,**info):
    return list(s.get("audit",[]))+[{"node":node,**info}]

@traceable(name="calling-agent")
def calling(s:State):
    key=str(s.get("keypad","")).strip()
    response={"1":("confirm","Thanks for confirming tomorrow’s visit."),"2":("cancel","Your cancellation request is recorded."),"3":("reschedule","Let's find another slot.")}.get(key,("no_answer","No answer; appointment held for follow-up.") if key in ("","no_answer") else ("wrong_key","Invalid key. Please choose 1, 2 or 3."))
    status,msg=response
    context = {"follow_up_to": s["follow_up_to"], "reviewed_slot": s.get("reviewed_slot")} if s.get("follow_up_to") else {}
    return {"call_status":status,"message":msg,"audit":event(s,"calling",keypad=key,status=status,prompt="Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.",**context)}

def after_call(s:State):
    # Free-text escalation must work even when the original key is invalid or cancel.
    if s.get("reply") and (OPTOUT.search(s["reply"]) or URGENT.search(s["reply"])):return "details"
    return "details" if s["call_status"] in ("confirm","reschedule") or s.get("question") or (s["call_status"] == "cancel" and s.get("reply","").strip()) else "decision"

@traceable(name="detail-agent")
def details(s:State):
    try:
        d=extract(s.get("reply",""),s["call_status"],s.get("model_mode","offline"))
        fa,source,retrieval=answer_with_evidence(s["question"]) if s.get("question") else (None,None,{})
        return {"details":d.model_dump(),"faq_answer":fa,"faq_source":source,"faq_retrieval":retrieval,"audit":event(s,"details",extracted=d.model_dump(),faq_source=source,faq_retrieval=retrieval)}
    except Exception as exc:
        return {"details":{"intent":"unclear","urgent":False},"reason":"Structured extraction failed; human review required.","human":True,"audit":event(s,"details",error=type(exc).__name__)}

@traceable(name="decision-agent")
def decision(s:State):
    schedule=deepcopy(s["schedule"]); waiting=deepcopy(s["waiting"])
    visit=s["visit_id"]; date=s["visit_date"]; d=s.get("details",{})
    intent=d.get("intent",s["call_status"]); target=next((x for x in schedule if x["visit_id"]==visit),None)
    def output(outcome,reason,human=False):
        return {"outcome":outcome,"reason":reason,"message":reason,"human":human,"schedule":schedule,"waiting":waiting,
                "audit":event(s,"decision",outcome=outcome,reason=reason)}
    if intent == "cancel" and s["call_status"] == "cancel" and s.get("reply", "").strip():
        # A typed response accompanying key 2 may contradict the keypad.
        from .extraction import CANCEL
        if not CANCEL.search(s["reply"]):
            intent = "unclear"
    if d.get("urgent"):
        return output("urgent_handoff","Potential electrical/fire hazard: stop using appliance if safe and contact human support; do not auto-schedule.",True)
    if intent=="opt_out":
        return output("opt_out","Customer requested no further calls; persist do-not-contact and send booking to human.",True)
    if s.get("human"):
        return output("extraction_failed",s.get("reason","Extraction failed"),True)
    if s.get("question") and not s.get("faq_source"):
        return output("unknown_faq","Repair quote or other information is not in approved knowledge; human follow-up.",True)
    if s["call_status"] in ("wrong_key","no_answer"):
        return output(s["call_status"],"No valid confirmation; keep original slot and queue a follow-up.",True)
    if target is None:return output("unknown_visit","No booked slot exists for this visit.",True)
    if s.get("follow_up_to") and intent == "cancel":
        return output("ambiguous_handoff","Cancellation in a clarification requires a separate, explicit review.",True)
    if intent=="cancel":
        schedule.remove(target)
        if waiting:
            wait=waiting.pop(0)
            schedule.append({**target,"visit_id":"W"+wait["customer_id"],"waiting_customer_id":wait["customer_id"],"appliance":wait["appliance"]})
            return output("cancelled_waitlist_filled","Visit cancelled; earliest waiting-list customer allocated freed slot.")
        return output("cancelled","Visit cancelled; no waiting customers.")
    if intent=="unclear":
        return output("ambiguous_handoff","Customer's time or intention is unclear; keep slot until clarified.",True)
    if not d.get("problem") or not d.get("landmark") or not d.get("preferred_slot"):
        return output("missing_details","Problem, landmark or exact preferred time is missing; human clarification required.",True)
    desired=d["preferred_slot"]
    if desired not in SLOTS: return output("ambiguous_handoff","Preferred time is not a valid slot.",True)
    if s.get("follow_up_to") and desired != s.get("reviewed_slot"):
        return output("ambiguous_handoff","Extracted time conflicts with the reviewed slot; keep the original booking.",True)
    if desired==target["slot"]:return output("confirmed","Customer confirmed original booked slot and provided complete details.")
    occupied={(x["technician_id"],x["slot"]) for x in schedule if x["visit_date"]==date and x["visit_id"]!=visit}
    available=next((t for t in TECHS if (t,desired) not in occupied),None)
    if not available:return output("slot_full","Requested slot is booked for every technician; keep original booking for human alternatives.",True)
    schedule.remove(target); schedule.append({**target,"technician_id":available,"slot":desired})
    if waiting:
        wait=waiting.pop(0);schedule.append({**target,"visit_id":"W"+wait["customer_id"],"waiting_customer_id":wait["customer_id"],"appliance":wait["appliance"]})
    return output("rescheduled","Moved visit to available technician; allocated freed slot to waiting list if available.")

@traceable(name="human-handoff")
def handoff(s:State):
    return {"audit":event(s,"human_handoff",reason=s["reason"],outcome=s["outcome"])}

builder=StateGraph(State)
builder.add_node("calling",calling);builder.add_node("details",details);builder.add_node("decision",decision);builder.add_node("human_handoff",handoff)
builder.add_edge(START,"calling");builder.add_conditional_edges("calling",after_call,{"details":"details","decision":"decision"})
builder.add_edge("details","decision")
builder.add_conditional_edges("decision",lambda s:"human" if s["human"] else "done",{"human":"human_handoff","done":END})
builder.add_edge("human_handoff",END)
graph=builder.compile()

@traceable(name="repair-visit-agent",run_type="chain")
def run_visit(*,visit_id,keypad,reply="",question="",schedule,waiting,visit_date,model_mode="offline",follow_up_to=None,reviewed_slot=None):
    return graph.invoke({"visit_id":visit_id,"keypad":keypad,"reply":reply,"question":question,"schedule":deepcopy(schedule),"waiting":deepcopy(waiting),"visit_date":visit_date,"audit":[],"event_id":str(uuid4()),"model_mode":model_mode,"follow_up_to":follow_up_to,"reviewed_slot":reviewed_slot})
