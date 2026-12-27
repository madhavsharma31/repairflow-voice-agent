from types import SimpleNamespace

import numpy as np
import pytest
from repair_agent import rag
from repair_agent.embeddings import LocalE5, model_available


@pytest.fixture
def keyword_only(monkeypatch):
    monkeypatch.setattr(rag, "semantic_enabled", lambda: False)


@pytest.mark.parametrize("question,source", [
    ("What is the inspection visit fee?", "inspection"),
    ("What is the initial assessment charge?", "inspection"),
    ("Which hours are available for a technician visit?", "arrival"),
    ("Can I move my existing booking to another time?", "reschedule"),
    ("How long is the workmanship guarantee?", "warranty"),
    ("जांच का शुल्क कितना है?", "inspection"),
    ("क्या मैं समय बदल सकता हूं?", "reschedule"),
    ("तकनीशियन कब आएगा?", "arrival"),
    ("warranty kitne din ki hai?", "warranty"),
    ("checking ki fees kitni hai?", "inspection"),
    ("Can I reschedule?", "reschedule"),
    ("Warranty?", "warranty"),
])
def test_keywords_and_multilingual_paraphrases(keyword_only, question, source):
    text, topic, evidence = rag.answer_with_evidence(question)
    assert topic == source
    assert text == rag.BY_ID[source].page_content
    assert evidence == {"method": "keyword", "similarity": None, "margin": None}


@pytest.mark.parametrize("question", [
    "How much will the repair cost?",
    "What is the total cost of repair after the diagnostic visit?",
    "What is the charge for replacement parts?",
    "How much do you charge to fix my refrigerator?",
    "Do you accept UPI payments?",
    "When exactly will the technician arrive?",
    "Can you refund my inspection fee?",
    "What is the warranty on my compressor?",
    "How long is my refrigerator manufacturer warranty?",
    "How many technicians are available?",
    "मरम्मत का खर्च कितना है?",
    "What is the weather tomorrow?",
])
def test_unsupported_questions_refuse_even_with_semantic_lookup(monkeypatch, question):
    monkeypatch.setattr(rag, "semantic_enabled", lambda: True)
    def forbidden(_):
        pytest.fail("Unsupported query must not reach semantic matching")
    monkeypatch.setattr(rag, "semantic_rank", forbidden)
    text, topic, evidence = rag.answer_with_evidence(question)
    assert text == rag.REFUSAL and topic is None and evidence["method"] == "refused"


def test_semantic_ranking_groups_passages():
    q = np.array([1.0, 0.0])
    index = np.array([[0.8, 0.6], [0.96, 0.28], [0.6, 0.8]])
    ranked = rag.rank_vectors(q, index, ["arrival", "arrival", "inspection"])
    assert [item[0] for item in ranked] == ["arrival", "inspection"]
    assert ranked[0][1] == pytest.approx(0.96)


def test_semantic_paraphrase_without_keyword_overlap(monkeypatch):
    question = "What timing suits an engineer?"
    assert rag.keyword_match(question, rag.allowed_topics(question)) is None
    monkeypatch.setattr(rag, "semantic_enabled", lambda: True)
    monkeypatch.setattr(rag, "semantic_rank", lambda _: [("arrival", .92), ("inspection", .80)])
    text, topic, evidence = rag.answer_with_evidence(question)
    assert topic == "arrival" and text == rag.BY_ID["arrival"].page_content
    assert evidence["method"] == "semantic" and evidence["similarity"] == .92


@pytest.mark.parametrize("ranking", [
    [("arrival", .87), ("inspection", .86)],
    [("arrival", .65), ("inspection", .52)],
    [("inspection", .97), ("arrival", .71)],
])
def test_ambiguous_low_or_out_of_scope_score_refuses(monkeypatch, ranking):
    monkeypatch.setattr(rag, "semantic_enabled", lambda: True)
    monkeypatch.setattr(rag, "semantic_rank", lambda _: ranking)
    assert rag.answer("What timing suits an engineer?")[1] is None


def test_failed_embedding_falls_back_to_grounded_keyword(monkeypatch):
    monkeypatch.setattr(rag, "semantic_enabled", lambda: True)
    def fail(_):
        raise RuntimeError("simulated model error")
    monkeypatch.setattr(rag, "semantic_rank", fail)
    _, topic, evidence = rag.answer_with_evidence("What is the inspection visit fee?")
    assert topic == "inspection" and evidence["method"] == "keyword"


def test_onnx_pooling_uses_mask_and_normalizes():
    model = LocalE5.__new__(LocalE5)
    class Tokenizer:
        def encode_batch(self, texts):
            assert texts == ["query: hello"]
            return [SimpleNamespace(ids=[1,2,3], attention_mask=[1,1,0], type_ids=[0,0,0])]
    class Session:
        def get_inputs(self):
            return [SimpleNamespace(name=n, type="tensor(int64)") for n in ("input_ids","attention_mask")]
        def run(self, outputs, inputs):
            assert inputs["attention_mask"].tolist() == [[1,1,0]]
            return [np.array([[[2.,0.],[0.,2.],[1000.,1000.]]])]
    model.tokenizer, model.session = Tokenizer(), Session()
    result = model.encode(["hello"], prefix="query")
    assert result.shape == (1,2)
    assert result.tolist()[0] == pytest.approx([2**-0.5, 2**-0.5])


def test_model_ready_requires_verified_unchanged_assets(tmp_path, monkeypatch):
    import json
    from repair_agent.embeddings import MODEL_FILE, TOKENIZER_FILE, READY_FILE, file_state, model_ready
    monkeypatch.setenv("REPAIRFLOW_EMBEDDINGS_DIR", str(tmp_path))
    for filename in (MODEL_FILE, TOKENIZER_FILE):
        path = tmp_path / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"test fixture")
    assert not model_ready()
    (tmp_path / READY_FILE).write_text(json.dumps({"files": file_state(tmp_path)}), encoding="utf8")
    assert model_ready()
    (tmp_path / TOKENIZER_FILE).write_bytes(b"changed")
    assert not model_ready()


def test_retrieval_method_persists_in_audit(keyword_only):
    from repair_agent.storage import MemoryStore
    import mongomock
    db = MemoryStore(mongomock.MongoClient().repair.calls)
    result = db.execute(visit_id="V03",keypad="1",
                        reply="problem: washer leaking; landmark: blue gate; 14:00",
                        question="What is the inspection visit fee?")
    assert result["outcome"] == "confirmed"
    record = db.documents.find_one({"event_id":result["event_id"]})
    assert record["faq_source"] == "inspection"
    assert record["faq_retrieval"]["method"] == "keyword"


@pytest.mark.skipif(not model_available(), reason="Optional real ONNX model not installed")
def test_real_local_semantic_rank():
    for query, topic in [("What is the initial assessment charge?", "inspection"),
                         ("तकनीशियन कब आएगा?", "arrival")]:
        ranking = rag.semantic_rank(query)
        assert ranking[0][0] == topic
