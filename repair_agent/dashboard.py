import os
from pathlib import Path
import streamlit as st
from .domain import TECHS, SLOTS
from .voice import speak, transcribe


@st.cache_resource
def load_model(path):
    from faster_whisper import WhisperModel
    return WhisperModel(path, device="cpu", compute_type="int8", local_files_only=True)


def microphone():
    with st.expander("Record a customer reply"):
        st.caption("Use fictional details. Review the transcript before running the agent.")
        language = st.radio("Language", ["English", "Hindi"], horizontal=True)
        audio = st.audio_input("Microphone")
        if st.button("Transcribe locally", disabled=audio is None):
            st.session_state.draft = ""
            path = os.getenv("REPAIRFLOW_WHISPER_DIR", "models/whisper-base")
            try:
                if not Path(path).is_dir():
                    raise FileNotFoundError
                st.session_state.draft = transcribe(load_model(path), audio.getvalue(), "hi" if language == "Hindi" else "en")
                if not st.session_state.draft:
                    st.warning("No speech detected. Record again or type your reply.")
            except Exception:
                st.warning("Local transcription unavailable. See Voice setup in README or type your reply.")


def playback(last):
    if st.button("Read decision aloud"):
        try:
            st.session_state.spoken = (last["event_id"], speak(last["reason"]))
        except Exception:
            st.warning("Playback requires Windows with a speech voice installed.")
    spoken = st.session_state.get("spoken")
    if spoken and spoken[0] == last["event_id"]:
        st.audio(spoken[1], format="audio/wav", autoplay=True)


def dashboard(db, storage, metrics, calendar, review):
    try:
        if storage == "mock":
            data = db.snapshot()
            rows, waiting = data["schedule"], data["waiting"]
            status = {v["visit_id"]:v["status"] for v in data["visits"]}
        else:
            rows = db.schedule()
            status = {r["visit_id"]:r["status"] for r in rows}
            from psycopg.rows import dict_row
            with db.conn.transaction(), db.conn.cursor(row_factory=dict_row) as cursor:
                cursor.execute("SELECT * FROM waiting_list ORDER BY position")
                waiting = cursor.fetchall()
    except Exception:
        calendar.warning("Schedule unavailable. Check database setup.")
    else:
        count = len(rows)
        confirmed = sum(status[r["visit_id"]] == "confirmed" for r in rows)
        with metrics.container():
            for col, name, value in zip(st.columns(4), ["Scheduled", "Confirmed", "Open slots", "Waiting"],
                    [count, confirmed, len(TECHS)*len(SLOTS)-count, len(waiting)]):
                col.metric(name, value, border=True)
        with calendar:
            st.subheader("Technician availability")
            choice = st.segmented_control("Technician", ["All", *TECHS], default="All")
            grid = {(r["technician_id"],r["slot"]):r["visit_id"] for r in rows}
            for tech in TECHS:
                if choice and choice not in ("All", tech):
                    continue
                cols = st.columns([1,2,2,2,2])
                cols[0].subheader(tech)
                for col, slot in zip(cols[1:], SLOTS):
                    vid = grid.get((tech,slot))
                    col.caption(slot)
                    if vid:
                        col.info(f"{vid} / {status[vid]}")
                    else:
                        col.success("Open")
            st.subheader("Waiting list")
            if waiting:
                st.dataframe(waiting, hide_index=True, width="stretch")
            else:
                st.caption("No customers waiting.")
    try:
        items = list(db.documents.find({"sent_to_human":True},{"_id":0})) if storage=="mock" else db.human_cases()
    except Exception:
        review.warning("Handoff history unavailable. Check MongoDB.")
        return
    review.subheader(f"Recorded handoffs ({len(items)})")
    for item in items:
        with review.expander(item["visit_id"] + " / " + item["outcome"].replace("_"," ")):
            st.write(item["reason"])
            st.json(item)
