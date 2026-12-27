"""Run a complete day of 10 mock calls with a single evolving schedule."""
import argparse,json
from pathlib import Path
from dotenv import load_dotenv
from .storage import MemoryStore,DatabaseStore
from .domain import seed

def run_day(db):
    data=seed(); calls=[]
    for i,r in enumerate(data["schedule"],1):
        key="2" if i==1 else "no_answer" if i==2 else "1"
        reply="" if key!="1" else f"problem: appliance not working; landmark: mock gate {i}; {r['slot']}"
        out=db.execute(visit_id=r["visit_id"],keypad=key,reply=reply)
        calls.append({"visit_id":r["visit_id"],"outcome":out["outcome"],"reason":out["reason"]})
    return {"calls":calls,"schedule":out["schedule"],"waiting_list":out["waiting"]}

if __name__=="__main__":
    load_dotenv();ap=argparse.ArgumentParser();ap.add_argument("--db",choices=["mock","live"],default="mock");args=ap.parse_args()
    if args.db=="live":db=DatabaseStore();db.reset()
    else:db=MemoryStore()
    result=run_day(db)
    print(json.dumps(result,indent=2))
    Path(f"evidence/day-{args.db}.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    if args.db=="live":
        print("SQL schedule",json.dumps(db.schedule(),indent=2,default=str))
        print("Mongo human cases",json.dumps(db.human_cases(),indent=2,default=str))
        db.close()
