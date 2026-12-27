import os
from dotenv import load_dotenv
load_dotenv()
import streamlit as st
import mongomock
from repair_agent.storage import MemoryStore, DatabaseStore
from repair_agent.cases import CASES

from repair_agent.dashboard import dashboard, microphone, playback, clarification_form
from repair_agent.rag import semantic_enabled

st.set_page_config(page_title="RepairFlow | Dispatch",layout="wide")
st.title("RepairFlow")
st.caption("Tomorrow's repair visits / Fictional customers / No telephone calls")
metrics = st.empty()
call, calendar, review, trace = st.tabs(["Call simulator", "Schedule", "Human review", "Agent trace"])
mode=st.sidebar.radio("Model",["offline","local","gemini"],help="Offline uses deterministic extraction; local uses the free localhost-only Qwen model; Gemini requires an eligible free API key.")
storage=st.sidebar.radio("Storage",["mock","live"],help="Live uses PostgreSQL and MongoDB with Docker Compose.")
if storage not in st.session_state:
    try:
        if storage=="mock":st.session_state[storage]=MemoryStore(mongomock.MongoClient().repair_agent.calls)
        else:st.session_state[storage]=DatabaseStore()
    except Exception as e:st.error(f"Database connection failed: {type(e).__name__}");st.stop()
db=st.session_state[storage]
if st.sidebar.button("Reset mock scenario"):
    if storage=="mock":st.session_state[storage]=MemoryStore(mongomock.MongoClient().repair_agent.calls)
    else:db.reset()
    st.session_state.pop("last",None);st.session_state.pop("draft",None);st.rerun()
st.sidebar.warning("Mock customer data only. Live DB reset deletes only this dedicated demo's tables.")
st.sidebar.caption("FAQ retrieval: local embeddings + keyword fallback" if semantic_enabled() else "FAQ retrieval: keywords (optional local embeddings not enabled)")
with call:
    selected=st.selectbox("Scenario",["Custom"]+[f"Case {i[0]}: {i[4]}" for i in CASES])
    case=next((i for i in CASES if selected.startswith(f"Case {i[0]}:")),None)
    if not case:
        microphone()
    with st.form("call"):
        visit=st.selectbox("Booked visit", [f"V{i:02}" for i in range(1,11)],index=2)
        opts=["1","2","3","7","no_answer"]
        key=st.selectbox("Keypad — 1 confirm · 2 cancel · 3 reschedule",opts,index=opts.index(case[1]) if case else 0)
        reply=st.text_area("Customer response (Hindi or English)",**({"value":case[2]} if case else {"key":"draft"}),placeholder="What is the appliance problem? What landmark is nearby? Which exact time works: 09:00, 11:00, 14:00 or 16:00?")
        question=st.text_input("FAQ question (optional)",value=case[3] if case else "")
        run=st.form_submit_button("Run agent",type="primary")
    if st.session_state.get("last_context") != (storage, mode, selected):
        st.session_state.pop("last", None)
    if run:
        st.session_state.pop("last", None)
        st.session_state.last_context = (storage, mode, selected)
        try:st.session_state.last=db.execute(visit_id=visit,keypad=key,reply=reply,question=question,model_mode=mode)
        except Exception as e:st.error(f"Run failed ({type(e).__name__}). Check the visit and service availability.")
    if last:=st.session_state.get("last"):
        left,right=st.columns(2)
        with left:
            st.subheader("Agent decision");st.metric("Outcome",last["outcome"].replace("_"," ").title())
            st.write(last["reason"])
            if last["human"]:
                st.warning("Human follow-up required")
            if last.get("faq_source"):
                st.caption(f"Approved FAQ source: {last['faq_source']}")
                evidence = last.get("faq_retrieval", {})
                if evidence.get("method") == "semantic":
                    st.caption(f"Semantic match · cosine similarity {evidence['similarity']:.3f} · margin {evidence['margin']:.3f}")
                elif evidence.get("method") == "keyword":
                    st.caption("Keyword match")
            if last.get("audit_pending"):st.warning("MongoDB audit pending; committed safely in the PostgreSQL outbox.")
            if last.get("faq_answer"):st.info(last["faq_answer"])
            st.subheader("Structured details");st.json(last.get("details",{}))
        with right:
            st.subheader("Voice response"); playback(last)
            trace.json(last["audit"])
        clarification_form(db, last)
    else:
        trace.info("Run the agent to inspect its steps.")
dashboard(db, storage, metrics, calendar, review)
