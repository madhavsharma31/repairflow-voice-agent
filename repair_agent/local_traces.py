"""Generate authentic SDK-local trace files without any account or API traffic."""
import json
from pathlib import Path
from langsmith import tracing_context, Client
from .demo import demonstrate,failed_trace
from .storage import MemoryStore
from .cases import CASES

def collect(run):
    def serial(r):
        return {"id":str(r.id),"name":r.name,"run_type":r.run_type,
                "start_time":str(r.start_time),"end_time":str(r.end_time),
                "error":r.error,"inputs":r.inputs,"outputs":r.outputs,
                "children":[serial(c) for c in r.child_runs]}
    return serial(run)

class LocalClient(Client):
    """Do not transmit anything while exporting the SDK tree."""
    def create_run(self,*args,**kwargs):return None
    def update_run(self,*args,**kwargs):return None

def main():
    out=Path("evidence");out.mkdir(exist_ok=True)
    def save(name):
        return lambda r: (out/name).write_text(json.dumps(collect(r),indent=2,ensure_ascii=False,default=str),encoding="utf-8")
    with tracing_context(enabled="local",project_name="shramii-repair-agent",client=LocalClient(api_url="http://127.0.0.1:1",api_key="local-only",auto_batch_tracing=False)):
        demonstrate(CASES[2],"offline",MemoryStore(),langsmith_extra={"on_end":save("langsmith-local-success.json")})
        try: failed_trace(langsmith_extra={"on_end":save("langsmith-local-failure.json")})
        except RuntimeError:pass
    for p in out.glob("langsmith-local-*.json"):
        r=json.loads(p.read_text(encoding="utf-8"));print(p.name,r["name"],"error" if r["error"] else "success",len(r["children"]))
if __name__=="__main__":main()
