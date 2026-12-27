"""Create exactly two hosted LangSmith traces with mock data, never customer data."""
import argparse
import json
import os
import time
from pathlib import Path
from uuid import uuid4
from dotenv import load_dotenv
from langsmith import Client, tracing_context
from .demo import demonstrate, failed_trace
from .storage import DatabaseStore

def main():
    load_dotenv()
    if not os.getenv("LANGSMITH_API_KEY"):
        raise SystemExit("Enter your free LangSmith key locally first.")
    p=argparse.ArgumentParser()
    p.add_argument("--model",choices=["local","offline","gemini"],default="local")
    p.add_argument("--share",action="store_true",help="Publish read-only links to mock traces only")
    args=p.parse_args()
    project=os.getenv("LANGSMITH_PROJECT","shramii-repair-agent")
    client=Client()
    successful_id=uuid4()
    failed_id=uuid4()
    db=DatabaseStore()
    db.reset()
    try:
        with tracing_context(enabled=True,client=client,project_name=project):
            # Actual LLM detail extraction when local mode is selected, and live storage.
            success=demonstrate(("success","1","problem: washer leaking; landmark: blue gate; 14:00","","confirmed"),args.model,db,langsmith_extra={"run_id":successful_id})
            try: failed_trace(langsmith_extra={"run_id":failed_id})
            except RuntimeError: pass
        client.flush()
    finally:
        db.close()
    def read_verified(rid,failed):
        for attempt in range(8):
            try:
                run=client.read_run(rid,load_child_runs=True)
                if run.end_time and bool(run.error)==failed:
                    return run
            except Exception:
                pass
            time.sleep(2)
        raise RuntimeError("Hosted trace did not become verifiable; check LangSmith project.")
    good=read_verified(successful_id,False)
    bad=read_verified(failed_id,True)
    report={"model_mode":args.model,"success":{"run_id":str(good.id),"status":"success","url":client.get_run_url(run=good,project_name=project)},"failure":{"run_id":str(bad.id),"status":"error","url":client.get_run_url(run=bad,project_name=project)}}
    if args.share:
        report["success"]["share_url"]=client.share_run(good.id)
        report["failure"]["share_url"]=client.share_run(bad.id)
    Path("evidence/hosted-traces.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    main()
