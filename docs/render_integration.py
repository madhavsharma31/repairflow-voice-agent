"""One-page integration proposal generated using ReportLab; diagram only, not deployed."""
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor,white
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from pathlib import Path
from math import atan2,cos,sin,pi

filename=Path(__file__).with_name("integration.pdf")
c=canvas.Canvas(str(filename),pagesize=A4)
W,H=A4
navy=HexColor("#10283F");teal=HexColor("#0A716C");ink=HexColor("#21354A");mist=HexColor("#ECF5F4");light=HexColor("#F3F6FA");orange=HexColor("#A65A1D")
c.setFillColor(navy);c.rect(0,H-104,W,104,fill=1,stroke=0)
c.setFillColor(white);c.setFont("Helvetica-Bold",24);c.drawString(32,H-45,"RepairFlow | Integration design")
c.setFont("Helvetica",10);c.drawString(32,H-66,"SHRAMII AI/ML ASSIGNMENT  /  MOCK BOOKING WORKFLOW")
c.setFont("Helvetica",9);c.drawString(32,H-84,"One-page proposal • Proposed APIs and real-data safeguards, not a deployed telephony system")
def box(x,y,w,h,title,desc,color=teal):
 c.setFillColor(light);c.setStrokeColor(color);c.roundRect(x,y,w,h,8,fill=1,stroke=1)
 c.setFillColor(color);c.setFont("Helvetica-Bold",11);c.drawString(x+10,y+h-18,title)
 c.setFont("Helvetica",8.5);c.setFillColor(ink)
 for j,line in enumerate(simpleSplit(desc,"Helvetica",8.5,w-20)):c.drawString(x+10,y+h-31-j*10,line)
def arrow(x1,y1,x2,y2,color=teal):
 c.setStrokeColor(color);c.setLineWidth(1.35);c.line(x1,y1,x2,y2)
 a=atan2(y2-y1,x2-x1);c.line(x2,y2,x2-7*cos(a-pi/6),y2-7*sin(a-pi/6));c.line(x2,y2,x2-7*cos(a+pi/6),y2-7*sin(a+pi/6))
box(37,663,244,56,"Booking platform","Tomorrow's 10 visits • 3 technicians • 4 waitlisted")
box(311,663,247,56,"Call job / webhook","Consent check, provider event ID, text or DTMF")
arrow(281,691,311,691)
box(37,573,151,61,"1  Calling agent","Confirm / cancel / reschedule; invalid and no-answer")
box(222,573,151,61,"2  Detail agent","Hindi / English extraction → validated JSON")
box(407,573,151,61,"3  Decision agent","Slot recheck, FIFO waitlist, reason and route")
arrow(435,663,435,646);c.setStrokeColor(teal);c.line(435,646,112,646);arrow(112,646,112,634)
arrow(188,603,222,603);arrow(373,603,407,603)
box(37,486,151,57,"FAQ / price list","Retrieve approved source; unknown → human")
box(222,486,151,57,"Human queue","Urgent, unclear, full slot, error, opt-out",orange)
box(407,486,151,57,"PostgreSQL","Transactions, unique slot, durable audit outbox")
arrow(297,573,112,543);arrow(482,573,297,543,orange);arrow(482,573,482,543)
box(222,412,151,53,"LangSmith","Trace graph/model flow and failures (mock only)")
box(407,412,151,53,"MongoDB","Transcript, extracted JSON, decision log")
arrow(482,486,482,465)
c.setFillColor(ink);c.setFont("Helvetica",8);c.drawString(35,423,"Graph routes by typed state.")
c.drawString(35,412,"No real phone calls in demo.")
c.setStrokeColor(HexColor("#B7CCD0"));c.line(32,396,W-32,396)
def block(y,title,body):
 c.setFont("Helvetica-Bold",11);c.setFillColor(teal);c.drawString(32,y,title)
 c.setFont("Helvetica",9.4);c.setFillColor(ink)
 for i,line in enumerate(simpleSplit(body,"Helvetica",9.4,W-64)): c.drawString(32,y-15-i*12,line)
block(377,"Proposed APIs / signed webhooks","GET /visits?date=tomorrow; POST /confirmation-runs (idempotency key); POST /webhooks/call-response (signature, unique event ID, DTMF/transcript); GET /schedule?date=tomorrow; POST /human-cases/{id}/resolution (staff authorization).")
block(312,"Storage / consistency","Postgres: customer, technician, visit, waiting_list, call_response, schedule, audit_outbox. Schedule enforces unique technician + date + slot. In the same transaction, persist decisions/outbox; retry Mongo upsert by event_id. Mongo holds transcripts and flexible JSON.")
block(247,"Failure handling / privacy","Invalid or unanswered calls retain booking. Ambiguous or full slots route to human. Urgency and opt-out escalate; no more calls after opt-out. Unknown FAQ refuses; a model timeout keeps booking. Mongo outage retains outbox. Authenticate APIs/webhooks, redact PII, rate limit, retry with backoff, alert.")
block(169,"Deployment scope","Text simulation and mock records only. External APIs above are design, not implemented endpoints. Local PostgreSQL and MongoDB containers, optional free model and LangSmith Developer traces. Production inference runs outside the slot-locking transaction and revalidates before commit.")
c.setFillColor(mist);c.roundRect(32,52,W-64,50,8,fill=1,stroke=0)
c.setFillColor(teal);c.setFont("Helvetica-Bold",11);c.drawString(44,84,"Core invariant")
c.setFillColor(ink);c.setFont("Helvetica",10);c.drawString(44,66,"Never assign two visits to the same technician, date and slot.")
c.save()
