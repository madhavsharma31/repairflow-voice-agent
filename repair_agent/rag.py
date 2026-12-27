from pathlib import Path
import json,re
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda
from langsmith import traceable

DATA=Path(__file__).resolve().parent.parent/"data"/"faq.json"
DOCS=[Document(page_content=r["answer"],metadata={"id":r["id"],"question":r["question"]}) for r in json.loads(DATA.read_text(encoding="utf-8"))]

@traceable(name="retrieve-faq",run_type="retriever")
def retrieve(question:str):
    q=question.lower()
    # No total repair quote exists: don't confuse diagnostic fee with repair cost.
    if re.search(r"(repair.*cost|repair.*price|repair.*charge|repair.*fee|repair.*much|मरम्मत.*(खर्च|कीमत|पैसे)|कितना.*(मरम्मत|खर्च))",q) and not re.search(r"inspection|diagnostic|जांच",q):
        return []
    terms=set(re.findall(r"[\w\u0900-\u097f]+",q))
    stop={"the","is","a","an","to","i","you","what","are","do","can","my","will","or","when","how","much"}
    terms-=stop
    def score(doc):
        return len(terms & set(re.findall(r"[\w\u0900-\u097f]+",doc.metadata["question"].lower())))
    ranked=sorted(DOCS,key=score,reverse=True)
    return ranked[:1] if ranked and score(ranked[0])>=2 else []

def answer(question:str):
    docs=RunnableLambda(retrieve).invoke(question)
    if not docs: return ("I don't have that answer in the approved FAQ or price list. A human will follow up.",None)
    return (docs[0].page_content,docs[0].metadata["id"])
