"""Grounded, conservative hybrid retrieval over the four approved FAQ answers."""
from pathlib import Path
from functools import lru_cache
import json
import os
import re
import unicodedata

from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda
from langsmith import traceable
from .embeddings import LocalE5, model_ready, model_directory

DATA = Path(__file__).resolve().parent.parent / "data" / "faq.json"
DOCS = [Document(page_content=r["answer"], metadata={"id": r["id"], "question": r["question"]})
        for r in json.loads(DATA.read_text(encoding="utf-8"))]
BY_ID = {doc.metadata["id"]: doc for doc in DOCS}
# Paraphrases describe existing FAQs, not new policies.
EXAMPLES = {
    "arrival": ["Which hours are available for a technician visit?", "When can a service person come?",
                "What are the appointment timings?", "तकनीशियन कब आएगा?", "visit ka time kya hai?"],
    "inspection": ["What is the initial assessment charge?", "How much does a diagnostic visit cost?",
                   "Is there a fee for checking the appliance?", "जांच का शुल्क कितना है?", "checking ki fees kitni hai?"],
    "reschedule": ["Can I move my existing booking to another time?", "How can I change my appointment?",
                   "Can we shift the visit to a different slot?", "क्या मैं समय बदल सकता हूं?", "appointment ka time badalna hai"],
    "warranty": ["How long is the workmanship guarantee?", "What is the repair warranty policy?",
                 "What warranty applies to parts?", "मरम्मत की वारंटी कितनी है?", "warranty kitne din ki hai?"],
}
MIN_SCORE = 0.84
MIN_MARGIN = 0.025
REFUSAL = "I don't have that answer in the approved FAQ or price list. A human will follow up."
STOP = set("the is a an to i you what are do can my will or when how much of for does it this me could please if hai kya ka ki ke".split())


def normal(text):
    return unicodedata.normalize("NFKC", text).casefold().strip()


def matches(pattern, value):
    return bool(re.search(pattern, value, re.I))


def allowed_topics(question):
    """Recognize the supported intent before consulting a similarity score."""
    q = normal(question)
    if not q or len(q) > 500 or matches(
        r"\b(?:cancel\w*|refund\w*|payment|upi|invoice|track\w*|claim\w*|water damage|accidental damage|"
        r"extended warranty|install\w*|discount\w*|complaint\w*)\b|रद्द|रिफंड|कैंसिल|भुगतान", q
    ):
        return set()
    price = matches(r"\b(?:price\w*|cost\w*|charg\w*|fee\w*|pay\w*|pricing|expensive|rupees?|inr|rs|"
                    r"how much|amount|estimate\w*|quote\w*|rate\w*|kitn\w*|paisa|paise)\b|₹|कितना|कितने|कीमत|खर्च|शुल्क|पैसे|फीस", q)
    warranty = matches(r"\b(?:warrant\w*|guarantee\w*|workmanship)\b|वारंटी|गारंटी", q)
    diagnostic = matches(r"\b(?:inspection|diagnos\w*|assessment|checking|check|callout|call.out|visit fee|visit charge)\b|"
                         r"जांच|जाँच|निरीक्षण|चेक", q)
    if warranty:
        # Warranty policy is covered; purchased warranties and specific exclusions are not.
        if diagnostic or matches(r"\b(?:price|cost|fee|charge|pay|buy|refund|compressor|motor|coverage for|manufacturer\w*|"
                                 r"brand\w*|reschedul\w*|arrival)\b|कीमत|खर्च", q):
            return set()
        if matches(r"\b(?:washer|washing machine|fridge|refrigerator|microwave|new appliance)\b", q) and not matches(
                r"\b(?:repair\w*|workmanship|service|parts?)\b", q):
            return set()
        return {"warranty"}
    if price:
        # Never let a confident embedding confuse general repair/parts costs with the visit fee.
        if not diagnostic or matches(r"\b(?:repair\w*|fix\w*|parts?|spare\w*|replacement\w*|replace\w*|labou?r|total|full)\b|"
                                     r"मरम्मत|पार्ट्स|पुर्ज|ठीक करने", q):
            return set()
        return {"inspection"}
    if matches(r"\b(?:reschedul\w*|postpone\w*|rebook\w*|shift|move|change|different|another|badal\w*)\b|बदल", q):
        if matches(r"\b(?:appointment|booking|visit|time|slot|reschedul\w*)\b|समय|अपॉइंटमेंट|बुकिंग|स्लॉट", q):
            return {"reschedule"}
    if matches(r"\b(?:today|right now|exactly|current|delayed|late|where|how many)\b|अभी|आज|कहाँ", q):
        return set()
    timing = matches(r"\b(?:when|what time|hour\w*|timing\w*|time|schedule|slot\w*|available|kab)\b|कब|समय|स्लॉट", q)
    visit = matches(r"\b(?:technician\w*|engineer\w*|visit\w*|appointment\w*|come|coming|arriv\w*|"
                    r"service person|slot\w*|aayega|aayenge)\b|तकनीशियन|टेक्नीशियन|आएगा|आयेंगे|आएंगे|विजिट|स्लॉट", q)
    return {"arrival"} if timing and visit else set()


def terms(text):
    return set(re.findall(r"[\w\u0900-\u097f]+", normal(text))) - STOP


def keyword_match(question, allowed):
    query = terms(question)
    short = {"arrival": [{"slots"}, {"visit","slots"}], "inspection": [{"inspection","fee"}],
             "reschedule": [{"reschedule"}], "warranty": [{"warranty"}, {"guarantee"}]}
    for topic in allowed:
        if query in short[topic]:
            return topic
        doc = BY_ID[topic]
        word_lists = [terms(text) for text in [doc.metadata["question"], *EXAMPLES[topic]]]
        if any(len(query & words) >= 2 or (query and query == words) for words in word_lists):
            return topic
    return None


def rank_vectors(query, passage_vectors, source_ids):
    """Cosine ranking over normalized vectors, grouped by approved source."""
    import numpy as np
    if (query.ndim != 1 or passage_vectors.ndim != 2 or
            passage_vectors.shape != (len(source_ids), len(query))):
        raise ValueError("Invalid embedding index shape")
    scores = passage_vectors @ query
    if not np.isfinite(scores).all():
        raise ValueError("Invalid similarity")
    grouped = {}
    for topic, score in zip(source_ids, scores):
        grouped[topic] = max(grouped.get(topic, -1.0), float(score))
    return sorted(grouped.items(), key=lambda item: item[1], reverse=True)


@lru_cache(maxsize=2)
def local_index(path):
    model = LocalE5(path)
    passages, topics = [], []
    for doc in DOCS:
        topic = doc.metadata["id"]
        for example in [doc.metadata["question"], *EXAMPLES[topic]]:
            passages.append(f"{example} {doc.page_content}")
            topics.append(topic)
    return model, model.encode(passages, prefix="passage"), topics


def semantic_rank(question):
    model, index, topics = local_index(str(model_directory()))
    return rank_vectors(model.encode([question], prefix="query")[0], index, topics)


def evidence_doc(topic, method, score=None, margin=None):
    source = BY_ID[topic]
    return Document(page_content=source.page_content,
                    metadata={**source.metadata, "method": method, "similarity": score, "margin": margin})


def semantic_enabled():
    return os.getenv("REPAIRFLOW_RAG_MODE", "auto").lower() != "keyword" and model_ready()


def semantic_candidate(question, allowed):
    ranked = semantic_rank(question)
    if len(ranked) >= 2:
        topic, score = ranked[0]
        margin = score - ranked[1][1]
        if topic in allowed and score >= MIN_SCORE and margin >= MIN_MARGIN:
            return evidence_doc(topic, "semantic", round(score, 4), round(margin, 4))
    return None


@traceable(name="retrieve-faq", run_type="retriever")
def retrieve(question: str):
    allowed = allowed_topics(question)
    if len(allowed) != 1:
        return []
    if semantic_enabled():
        try:
            candidate = semantic_candidate(question, allowed)
            if candidate is not None:
                return [candidate]
        except Exception:
            # Missing/incompatible local model must not block booking operations.
            pass
    topic = keyword_match(question, allowed)
    return [evidence_doc(topic, "keyword")] if topic else []


def answer_with_evidence(question: str):
    docs = RunnableLambda(retrieve).invoke(question)
    if not docs:
        return REFUSAL, None, {"method": "refused", "similarity": None, "margin": None}
    doc = docs[0]
    return (doc.page_content, doc.metadata["id"],
            {key: doc.metadata[key] for key in ("method", "similarity", "margin")})


def answer(question: str):
    text, topic, _ = answer_with_evidence(question)
    return text, topic
