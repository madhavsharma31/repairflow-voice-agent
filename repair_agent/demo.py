import argparse,json,os
from pathlib import Path
from dotenv import load_dotenv
from langsmith import traceable, get_current_run_tree, Client, tracing_context
from .domain import seed
from .cases import CASES
from .storage import DatabaseStore, MemoryStore,log_document

@traceable(name="assignment-case",run_type="chain")
def demonstrate(case,mode,db):
    no,key,reply,question,expected=case
    result=db.execute(visit_id="V03",keypad=key,reply=reply,question=question,model_mode=mode)
    if result["outcome"]!=expected:raise AssertionError(f"case {no}: expected {expected}, got {result['outcome']}")
    run=get_current_run_tree()
    return {"case":no,"expected":expected,"actual":result["outcome"],"passed":True,
            "reason":result["reason"],"human":result["human"],"schedule":result["schedule"],
            "mongo_document":log_document(result),"langsmith_run_id":str(run.id) if run else None}

@traceable(name="failed-model-call-demo",run_type="chain")
def failed_trace():
    # Deliberately inject a model timeout and verify the production fallback.
    data=seed();db=MemoryStore()
    out=db.execute(visit_id="V03",keypad="1",reply="problem: washer; landmark: gate; 14:00",model_mode="fault")
    assert out["human"] and out["outcome"]=="extraction_failed"
    assert out["schedule"]==data["schedule"]
    raise RuntimeError("Controlled model-timeout test: graph retained original schedule and routed to human.")

def main():
    load_dotenv()
    ap=argparse.ArgumentParser();ap.add_argument("--model",choices=["offline","local","gemini"],default="offline")
    ap.add_argument("--db",choices=["mock","live"],default="mock");ap.add_argument("--out",default="evidence/results.json")
    ap.add_argument("--publish-traces",action="store_true");args=ap.parse_args()
    if args.publish_traces and (not os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGSMITH_TRACING","").lower()!="true"):
        raise SystemExit("Set LANGSMITH_API_KEY and LANGSMITH_TRACING=true locally first.")
    client=Client() if args.publish_traces else None
    results=[]
    for case in CASES:
        if args.db=="live":
            db=DatabaseStore();db.reset()
        else:
            import mongomock
            db=MemoryStore(mongomock.MongoClient().repair_agent.calls)
        try:
            if client:
                with tracing_context(enabled=True,client=client,project_name=os.getenv("LANGSMITH_PROJECT","shramii-repair-agent")):
                    results.append(demonstrate(case,args.model,db))
            else:results.append(demonstrate(case,args.model,db))
        finally:
            if args.db=="live":db.close()
    path=Path(args.out);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(results,indent=2,ensure_ascii=False,default=str),encoding="utf-8")
    for row in results:print(f"Case {row['case']}: PASS {row['actual']} — {row['reason']}")
    if args.publish_traces:
        from uuid import uuid4
        run_id=uuid4()
        with tracing_context(enabled=True,client=client,project_name=os.getenv("LANGSMITH_PROJECT","shramii-repair-agent")):
            try:failed_trace(langsmith_extra={"run_id":run_id})
            except RuntimeError:pass
        client.flush()
        success=results[2]["langsmith_run_id"]
        if success:
            print("Successful trace (private):",client.get_run_url(run=client.read_run(success),project_name=os.getenv("LANGSMITH_PROJECT","default")))
        print("Failed trace (private):",client.get_run_url(run=client.read_run(run_id),project_name=os.getenv("LANGSMITH_PROJECT","default")))
if __name__=="__main__":main()
