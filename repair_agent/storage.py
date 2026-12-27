from __future__ import annotations
import os
from pathlib import Path
from datetime import date
from .domain import seed
from .graph import run_visit
from .clarification import validate_parent

SCHEMA=Path(__file__).resolve().parent.parent/"data"/"schema.sql"

class MemoryStore:
    """Explicit test-only relational surrogate; never represented as PostgreSQL."""
    def __init__(self,mock_mongo=None):
        self.data=seed();self.documents=mock_mongo;self.responses=[]
    def snapshot(self):
        from copy import deepcopy
        return deepcopy(self.data)
    def execute(self,**args):
        from copy import deepcopy
        s=self.data
        visit=next((v for v in s["visits"] if v["visit_id"]==args["visit_id"]),None)
        if not visit:raise ValueError("Unknown visit")
        customer=next(c for c in s["customers"] if c["customer_id"]==visit["customer_id"])
        if not customer["contact_allowed"]:raise ValueError("Customer opted out; do not contact.")
        if args.get("follow_up_to"):
            latest = next((r for r in reversed(self.responses) if r["visit_id"] == args["visit_id"]), None)
            validate_parent(latest, args)
        out=run_visit(**args,schedule=s["schedule"],waiting=s["waiting"],visit_date=s["visits"][0]["visit_date"])
        s["schedule"]=deepcopy(out["schedule"]);s["waiting"]=deepcopy(out["waiting"])
        self.responses.append({"event_id":out["event_id"],"visit_id":out["visit_id"],"keypad":out["keypad"],"outcome":out["outcome"]})
        if out["outcome"]=="opt_out":customer["contact_allowed"]=False
        if out["outcome"].startswith("cancelled"):visit["status"]="cancelled"
        elif out["outcome"] in ("confirmed","rescheduled"):visit["status"]="confirmed"
        for row in out["schedule"]:
            if row.get("waiting_customer_id") and not any(v["visit_id"]==row["visit_id"] for v in s["visits"]):
                s["visits"].append({"visit_id":row["visit_id"],"customer_id":row["waiting_customer_id"],"visit_date":row["visit_date"],"status":"booked","appliance":row["appliance"]})
        if self.documents is not None:self.documents.insert_one(log_document(out))
        return out

def log_document(out):
    doc = {"event_id":out["event_id"],"visit_id":out["visit_id"],"keypad":out["keypad"],"transcript":out.get("reply",""),"question":out.get("question",""),
            "extracted_json":out.get("details",{}),"outcome":out["outcome"],"reason":out["reason"],"sent_to_human":out["human"],"trace":out["audit"]}
    if out.get("follow_up_to"):
        doc["follow_up_to"] = out["follow_up_to"]
        doc["reviewed_slot"] = out["reviewed_slot"]
    if out.get("question"):
        doc["faq_source"] = out.get("faq_source")
        doc["faq_retrieval"] = out.get("faq_retrieval", {})
    return doc

class DatabaseStore:
    """Postgres authoritative schedule, Mongo document audit; no real customer data."""
    def __init__(self,dsn=None,mongo_uri=None):
        import psycopg
        from pymongo import MongoClient
        self.conn=psycopg.connect(dsn or os.getenv("POSTGRES_DSN","postgresql://repair:repair_local@localhost:5433/repair"))
        self.mongo=MongoClient(mongo_uri or os.getenv("MONGO_URI","mongodb://localhost:27018"),serverSelectionTimeoutMS=3000)
        self.logs=self.mongo["repair_agent"]["calls"]
    def close(self):self.conn.close();self.mongo.close()
    def reset(self):
        data=seed()
        with self.conn.transaction():
            with self.conn.cursor() as c:
                c.execute(SCHEMA.read_text(encoding="utf-8"))
                c.execute("TRUNCATE audit_outbox,call_response,schedule,waiting_list,visit,technician,customer")
                c.executemany("INSERT INTO customer VALUES (%(customer_id)s,%(name)s,%(contact_allowed)s)",data["customers"])
                c.executemany("INSERT INTO technician VALUES (%(technician_id)s,%(name)s)",data["technicians"])
                c.executemany("INSERT INTO visit VALUES (%(visit_id)s,%(customer_id)s,%(visit_date)s,%(status)s,%(appliance)s)",data["visits"])
                c.executemany("INSERT INTO waiting_list VALUES (%(customer_id)s,%(position)s,%(appliance)s)",data["waiting"])
                c.executemany("INSERT INTO schedule VALUES (%(visit_id)s,%(technician_id)s,%(visit_date)s,%(slot)s)",data["schedule"])
        self.logs.delete_many({})
        self.logs.create_index("event_id",unique=True)
        self.logs.create_index("sent_to_human")
    def execute(self,**args):
        from psycopg.rows import dict_row
        # Serialize scheduling mutations and enforce unique constraint independently.
        # Use short transactions; a production version would separate model inference and recheck.
        with self.conn.transaction():
            with self.conn.cursor(row_factory=dict_row) as c:
                c.execute("SELECT pg_advisory_xact_lock(703112)")
                c.execute("SELECT v.visit_date, v.customer_id, c.contact_allowed FROM visit v JOIN customer c USING(customer_id) WHERE visit_id=%s",(args["visit_id"],))
                visit=c.fetchone()
                if not visit:raise ValueError("Unknown visit")
                if not visit["contact_allowed"]:raise ValueError("Customer opted out; do not contact.")
                if args.get("follow_up_to"):
                    c.execute("SELECT event_id, outcome, keypad FROM call_response WHERE visit_id=%s ORDER BY created_at DESC, event_id DESC LIMIT 1", (args["visit_id"],))
                    validate_parent(c.fetchone(), args)
                c.execute("SELECT * FROM schedule ORDER BY technician_id,slot")
                schedule=[{**r,"visit_date":str(r["visit_date"])} for r in c.fetchall()]
                c.execute("SELECT * FROM waiting_list ORDER BY position")
                waiting=c.fetchall()
                out=run_visit(**args,schedule=schedule,waiting=waiting,visit_date=str(visit["visit_date"]))
                c.execute("INSERT INTO call_response(event_id,visit_id,keypad,reply,outcome,created_at) VALUES(%s,%s,%s,%s,%s,clock_timestamp())",(out["event_id"],out["visit_id"],out["keypad"],out.get("reply"),out["outcome"]))
                if out["outcome"]=="opt_out":
                    c.execute("UPDATE customer SET contact_allowed=false WHERE customer_id=%s",(visit["customer_id"],))
                if out["outcome"] in ("cancelled","cancelled_waitlist_filled","rescheduled","confirmed"):
                    status="cancelled" if out["outcome"].startswith("cancelled") else "confirmed"
                    c.execute("UPDATE visit SET status=%s WHERE visit_id=%s",(status,out["visit_id"]))
                    c.execute("DELETE FROM schedule WHERE visit_id=%s",(out["visit_id"],))
                    for row in out["schedule"]:
                        if row.get("waiting_customer_id"):
                            c.execute("INSERT INTO visit VALUES(%s,%s,%s,'booked',%s) ON CONFLICT (visit_id) DO NOTHING",(row["visit_id"],row["waiting_customer_id"],row["visit_date"],row["appliance"]))
                            c.execute("DELETE FROM waiting_list WHERE customer_id=%s",(row["waiting_customer_id"],))
                        if row["visit_id"]==out["visit_id"] or row.get("waiting_customer_id"):
                            c.execute("INSERT INTO schedule VALUES (%s,%s,%s,%s)",(row["visit_id"],row["technician_id"],row["visit_date"],row["slot"]))
                from psycopg.types.json import Jsonb
                c.execute("INSERT INTO audit_outbox(event_id, document) VALUES (%s,%s)",(out["event_id"], Jsonb(log_document(out))))
        # Commit schedule and durable audit together. Retry-safe Mongo upserts.
        try:self.flush_outbox()
        except Exception as exc:
            out["audit_pending"]=True
            out["audit_error"]=type(exc).__name__
        return out

    def flush_outbox(self):
        from psycopg.rows import dict_row
        with self.conn.transaction():
            with self.conn.cursor(row_factory=dict_row) as c:
                c.execute("SELECT event_id,document FROM audit_outbox ORDER BY created_at FOR UPDATE SKIP LOCKED")
                for entry in c.fetchall():
                    self.logs.update_one({"event_id":str(entry["event_id"])},{"$set":entry["document"]},upsert=True)
                    c.execute("DELETE FROM audit_outbox WHERE event_id=%s",(entry["event_id"],))
    def schedule(self):
        from psycopg.rows import dict_row
        with self.conn.cursor(row_factory=dict_row) as c:
            c.execute("SELECT s.technician_id,s.slot,s.visit_id,v.customer_id,v.status FROM schedule s JOIN visit v USING(visit_id) WHERE s.visit_date=current_date+1 ORDER BY technician_id,slot")
            rows=c.fetchall()
        self.conn.rollback()
        return rows
    def human_cases(self):
        return list(self.logs.find({"sent_to_human":True},{"_id":0}))
