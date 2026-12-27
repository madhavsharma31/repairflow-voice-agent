import os
from pathlib import Path
import streamlit as st
from .domain import TECHS, SLOTS
from .voice import speak, transcribe
from .clarification import can_clarify, clarification_prompt, continue_visit, resolved_handoff_ids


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
    prompt = clarification_prompt(last)
    if st.button("Ask for missing details aloud" if prompt else "Read decision aloud"):
        try:
            st.session_state.spoken = (last["event_id"], speak(prompt or last["reason"]))
        except Exception:
            st.warning("Playback requires Windows with a speech voice installed.")
    spoken = st.session_state.get("spoken")
    if spoken and spoken[0] == last["event_id"]:
        st.audio(spoken[1], format="audio/wav", autoplay=True)


def clarification_form(db, last):
    if not can_clarify(last):
        return
    details = last["details"]
    missing = [label for field, label in
               (("problem", "repair problem"), ("landmark", "landmark"), ("preferred_slot", "preferred time"))
               if not details.get(field)]
    with st.container(border=True):
        st.subheader(f"Clarify with customer · {last['visit_id']}")
        st.info(clarification_prompt(last) or ("Missing: " + ", ".join(missing)))
        st.caption("Please verify all details before retrying.")
        with st.form(f"clarify_{last['event_id']}"):
            problem = st.text_input("Repair problem", value=details.get("problem") or "")
            landmark = st.text_input("Address landmark", value=details.get("landmark") or "")
            slots = [None, *SLOTS]
            known_slot = details.get("preferred_slot")
            slot = st.selectbox("Exact preferred slot", slots,
                                index=slots.index(known_slot) if known_slot in SLOTS else 0,
                                format_func=lambda value: value or "Choose a time")
            reviewed = st.checkbox("Customer has verified these details")
            retry = st.form_submit_button("Retry booking with clarified details", type="primary")
        if retry:
            try:
                st.session_state.last = continue_visit(
                    db, last, problem=problem, landmark=landmark,
                    preferred_slot=slot, reviewed=reviewed,
                )
            except ValueError as exc:
                st.warning(str(exc))
            except Exception:
                st.error("Retry failed. Check service availability and review the booking.")
            else:
                st.rerun()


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
        logs = db.documents if storage == "mock" else db.logs
        items = list(logs.find({"sent_to_human":True},{"_id":0}))
        successful = logs.find({"follow_up_to": {"$exists": True},
                                "outcome": {"$in": ["confirmed", "rescheduled"]}},
                               {"_id":0, "follow_up_to":1})
        resolved = resolved_handoff_ids(items, successful)
    except Exception:
        review.warning("Handoff history unavailable. Check MongoDB.")
        return
    review.subheader(f"Awaiting review ({len(items) - len(resolved)})")
    review.caption(f"Clarified successfully: {len(resolved)}. Original records remain in the audit history.")
    for item in items:
        status = "Clarified" if item["event_id"] in resolved else "Pending"
        with review.expander(f"{status} · {item['visit_id']} / {item['outcome'].replace('_', ' ')}"):
            st.write(item["reason"])
            st.json(item)
