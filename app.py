"""ASHA Voice Register: reviewable voice-note prototype."""

import json
from html import escape
import re
import uuid
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from rules import assess_risk
from sarvam_client import SarvamError, extract, is_configured, stt, tts

ROOT = Path(__file__).parent
DATA_PATH = ROOT / "synthetic_asha_worker_notes.json"
load_dotenv(ROOT / ".env")

st.set_page_config(page_title="ASHA Voice Register", page_icon="🩺", layout="wide", initial_sidebar_state="collapsed")
st.markdown("""<style>
  :root{--ink:#15363a;--muted:#536b6c;--teal:#08776b;--deep:#07554e;--line:#d8e8df;--soft:#eaf4ee}
  .stApp{background:#f6f9f6;color:var(--ink)}
  .block-container{max-width:1220px;padding:2.4rem 2.3rem 5rem}
  [data-testid="stHeader"]{background:transparent}
  [data-testid="stVerticalBlockBorderWrapper"]{border-color:var(--line)!important;border-radius:20px!important;background:#fff;box-shadow:0 12px 32px rgba(13,66,59,.055)}
  [data-testid="stAlert"]{border-radius:14px}
  [data-testid="stButton"] button,[data-testid="stDownloadButton"] button{border-radius:11px;min-height:2.8rem;font-weight:650;border-color:#bdd9cb}
  [data-testid="stButton"] button[kind="primary"],[data-testid="stDownloadButton"] button[kind="primary"]{background:var(--deep);border-color:var(--deep)}
  [data-testid="stButton"] button[kind="primary"]:disabled{background:#e9f0ec;border-color:#d4e1d9;color:#647a75;box-shadow:none;opacity:1}
  [data-testid="stButton"] button:focus-visible,[data-testid="stDownloadButton"] button:focus-visible{outline:3px solid #c77e25;outline-offset:2px}
  [data-testid="stAudioInput"]{border-radius:13px}
  .app-hero{padding:1.4rem 1.6rem 1.5rem;border:1px solid #cee4d7;border-radius:22px;background:linear-gradient(116deg,#e2f3e9,#f4fbf6 65%,#e8f4f0);margin-bottom:.7rem}
  .app-kicker{font-size:.75rem;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:#08776b;margin:0 0 .7rem}
  .app-hero h1{font-size:clamp(2.2rem,4vw,3.55rem);letter-spacing:-.055em;line-height:1.08;color:#123b3c;margin:0 0 .7rem}
  .app-hero h1 span{color:#08776b}
  .app-hero p{max-width:61ch;margin:0;color:#476163;font-size:1.03rem;line-height:1.65}
  .app-status{display:inline-flex;align-items:center;gap:.45rem;background:#e6f4eb;color:#13563e;border:1px solid #c3e4cc;border-radius:100px;font-size:.8rem;font-weight:750;padding:.45rem .8rem;margin:.65rem 0 .35rem}
  .app-status:before{content:"";width:.55rem;height:.55rem;border-radius:50%;background:#21895a}
  .app-status.unavailable{background:#fff2df;color:#805316;border-color:#efd5a9}.app-status.unavailable:before{background:#bc781e}
  .workflow{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.7rem;margin:1.25rem 0 1.65rem}
  .workflow-step{display:flex;align-items:center;gap:.7rem;min-height:3.6rem;padding:.7rem .85rem;border:1px solid #d5e2dc;border-radius:13px;background:#fff;color:#5d7474;font-size:.89rem;font-weight:700}
  .workflow-step .number{display:grid;place-items:center;flex:none;width:1.9rem;height:1.9rem;border-radius:50%;background:#e8f0eb;color:#426365;font-size:.78rem}
  .workflow-step.done{border-color:#acd5bf;background:#eff8f2;color:#20674d}
  .workflow-step.active{color:#fff;border-color:#08776b;background:#08776b;box-shadow:0 9px 22px rgba(8,119,107,.16)}
  .workflow-step.active .number{background:#ffffff30;color:#fff}
  .section-label{font-size:.73rem;font-weight:850;letter-spacing:.12em;color:#08776b;text-transform:uppercase;margin:1.1rem 0 .3rem}
  .section-title{font-size:1.55rem;line-height:1.2;letter-spacing:-.035em;color:#17383a;margin:.05rem 0 .9rem}
  .section-title small{font-size:.85rem;font-weight:500;letter-spacing:0;color:#617677}
  .card-note{color:#526c6e;font-size:.9rem;line-height:1.6;margin:.1rem 0 1rem}
  .quote{color:#536f70;font-size:.82rem;line-height:1.45;margin:.1rem 0 .75rem;overflow-wrap:anywhere}
  .record-label{color:#526e6f;font-size:.83rem;font-weight:650;margin-bottom:.1rem}
  .record-value{font-size:1rem;font-weight:700;color:#173a3d;overflow-wrap:anywhere}
  .transcript{padding:1rem 1.15rem;border-left:4px solid #08776b;background:#f2f8f4;border-radius:0 11px 11px 0;line-height:1.7;white-space:pre-wrap;overflow-wrap:anywhere}
  .empty-state{padding:1.1rem 1.3rem;border:1px dashed #c4dbd0;border-radius:14px;background:#f9fcfa;color:#5a7373;font-size:.92rem}
  .risk-banner{padding:.75rem 1rem;border-radius:11px;font-size:.9rem;font-weight:800;margin:.45rem 0 .7rem}
  .risk-banner.urgent{background:#fff0ed;color:#a2302a}.risk-banner.refer_soon{background:#fff4df;color:#875a10}.risk-banner.none{background:#e8f5eb;color:#246544}
  @media(max-width:760px){.block-container{padding:1.15rem 1rem 4rem}.app-hero{padding:1.2rem}.app-hero h1{font-size:2.25rem}.workflow{grid-template-columns:repeat(2,minmax(0,1fr));gap:.5rem}.workflow-step{font-size:.8rem;padding:.55rem;min-height:3.25rem}.section-title{font-size:1.35rem}}
  @media(max-width:390px){.workflow-step{gap:.4rem;font-size:.73rem}.workflow-step .number{width:1.55rem;height:1.55rem}}
</style>""", unsafe_allow_html=True)

st.markdown('''<div class="app-hero"><div class="app-kicker">Voice-first field documentation · Prototype</div><h1>Speak the visit.<br><span>Review the record.</span></h1><p>Record a home visit in Hindi, Marathi, English, or mixed speech. Check each patient detail against the transcript, then confirm what enters the register.</p></div>''', unsafe_allow_html=True)
if is_configured():
    st.markdown('<span class="app-status">Voice and extraction services available</span>', unsafe_allow_html=True)
else:
    st.markdown('<span class="app-status unavailable">API key needed for processing</span>', unsafe_allow_html=True)
st.caption("Prototype decision support. Rule thresholds need clinical review; do not use this as a diagnosis or substitute for clinical judgment.")

if "register" not in st.session_state:
    st.session_state.register = []
if "current" not in st.session_state:
    st.session_state.current = None
if "confirmed_ids" not in st.session_state:
    st.session_state.confirmed_ids = set()
if "audio_cache" not in st.session_state:
    st.session_state.audio_cache = {}

def _audio_once(cache_key: str, text: str, lang: str) -> None:
    if cache_key not in st.session_state.audio_cache:
        st.session_state.audio_cache[cache_key] = tts(text, lang)
    st.audio(st.session_state.audio_cache[cache_key], format="audio/wav")

current_state = st.session_state.current
if current_state is None:
    active_step = 1
elif current_state.get("extraction_failed"):
    active_step = 3
elif all(f"{current_state['id']}:{idx}" in st.session_state.confirmed_ids
         for idx in range(len(current_state.get("patients", [])))):
    active_step = 4
else:
    active_step = 3
workflow = [("Capture note", 1), ("Transcript", 2), ("Review patients", 3), ("Register", 4)]
step_markup = '<div class="workflow">' + "".join(
    f'<div class="workflow-step {"done" if n < active_step or (current_state is not None and n == 2) else "active" if n == active_step else ""}">'
    f'<span class="number">{n:02}</span><span>{label}</span></div>'
    for label, n in workflow
) + '</div>'
st.markdown(step_markup, unsafe_allow_html=True)

try:
    notes = json.loads(DATA_PATH.read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError):
    notes = []

def _quote(patient: dict, field: str) -> str:
    quote = (patient.get("quotes") or {}).get(field)
    return f'↳ “{quote}”' if quote else "↳ No supporting quote"

def _load_transcript(transcript: str, source_note: dict | None = None) -> bool:
    if not is_configured():
        st.error("SARVAM_API_KEY is not configured. Add it to local .env or the hosting platform's Secrets settings.")
        return False
    try:
        with st.spinner("Reading the note and organizing each patient…"):
            patients = extract(transcript)
        st.session_state.current = {"id": str(uuid.uuid4()), "transcript": transcript,
                                    "patients": patients, "source": source_note, "preloaded": False}
        return True
    except SarvamError as exc:
        st.session_state.current = {"id": str(uuid.uuid4()), "transcript": transcript,
                                    "patients": [], "source": source_note,
                                    "preloaded": False, "extraction_failed": True}
        st.error("We couldn't structure this note safely. Please retry.")
        with st.expander("Technical details"):
            st.caption(str(exc))
    return False

st.markdown('<div class="section-label">01 / START HERE</div><h2 class="section-title">Capture a home-visit note</h2>', unsafe_allow_html=True)
record_col, demo_col = st.columns([1.15, 0.85], gap="large")
with record_col:
    with st.container(border=True):
        st.markdown("#### Record a voice note")
        st.markdown('<p class="card-note">Speak naturally in Hindi, Marathi, English, or a mix. Review the transcript before confirming any record.</p>', unsafe_allow_html=True)
        audio = st.audio_input("Record a home-visit note", key="visit_audio")
        if st.button("Process voice note", type="primary", disabled=audio is None, use_container_width=True):
            try:
                with st.spinner("Transcribing your note…"):
                    transcript = stt(audio.getvalue())
                if _load_transcript(transcript):
                    st.rerun()
            except SarvamError as exc:
                st.error("Couldn't transcribe the audio. Please try again or use a demo note.")
                with st.expander("Technical details"):
                    st.caption(str(exc))
with demo_col:
    with st.container(border=True):
        st.markdown("#### Explore with a sample")
        st.markdown('<p class="card-note">Synthetic notes use fictional patients. Loading one skips microphone transcription but still uses the extraction service.</p>', unsafe_allow_html=True)
        if notes:
            options = {f"{n['id']} — {n.get('language', 'Unknown')}": n for n in notes}
            selected_label = st.selectbox("Choose a synthetic note", list(options), index=None, placeholder="Select a language and note")
            if st.button("Load sample note", use_container_width=True, disabled=selected_label is None):
                note = options[selected_label]
                if _load_transcript(note["spoken_text"], note):
                    st.rerun()
        else:
            st.warning("Demo dataset is unavailable.")

current = st.session_state.current
if current:
    st.markdown('<div class="section-label">02 / CHECK WHAT WAS HEARD</div><h2 class="section-title">Review transcript</h2>', unsafe_allow_html=True)
    st.markdown(f'<div class="transcript">{escape(current["transcript"])}</div>', unsafe_allow_html=True)
    if current.get("source"):
        source_lang = current["source"].get("language", "Hindi")
        tts_lang = "mr-IN" if source_lang.lower().startswith("marathi") else "hi-IN"
        if st.button("🔊 Hear the ASHA worker note (generated voice)", key=f"hear_note_{current['id']}"):
            try:
                _audio_once(f"{current['id']}:worker_note", current["transcript"], tts_lang)
            except SarvamError:
                st.caption("Audio playback could not be generated.")
        elif f"{current['id']}:worker_note" in st.session_state.audio_cache:
            st.audio(st.session_state.audio_cache[f"{current['id']}:worker_note"], format="audio/wav")
    if current.get("preloaded"):
        st.warning("⚠ Preloaded synthetic demo data — Sarvam AI extraction was unavailable.")
    st.markdown('<div class="section-label">03 / VERIFY EACH PERSON</div><h2 class="section-title">Review patient records</h2>', unsafe_allow_html=True)
    if current.get("extraction_failed"):
        st.warning("Your transcript is saved. Patient extraction did not finish, so no details were added.")
        retry, fallback_action = st.columns(2)
        if retry.button("↻ Retry extraction", key=f"retry_extract_{current['id']}", use_container_width=True):
            if _load_transcript(current["transcript"], current.get("source")):
                st.rerun()
        source_note = current.get("source")
        if source_note and fallback_action.button("Use synthetic sample details", key=f"fallback_{current['id']}", use_container_width=True):
            fallback = [{**p, "quotes": {}} for p in source_note.get("patients", [])]
            truth = source_note.get("ground_truth")
            if not fallback and isinstance(truth, dict):
                name_value = truth.get("name")
                if not isinstance(name_value, str) or ";" not in name_value:
                    fallback = [{**truth, "age_unit": truth.get("age_unit"), "quotes": {}}]
                else:
                    st.warning("Synthetic fallback is available only for single-patient notes.")
                    fallback = []
            if fallback:
                st.session_state.current = {"id": str(uuid.uuid4()), "transcript": current["transcript"],
                    "patients": fallback, "source": source_note, "preloaded": True}
                st.rerun()
    for idx, patient in enumerate(current["patients"]):
        patient.setdefault("quotes", {})
        assessment = assess_risk(patient)
        patient["risk"] = assessment["risk"]
        patient["reasons"] = assessment["reasons"]
        name = patient.get("name") or f"Patient {idx + 1}"
        with st.container(border=True):
            st.markdown(f"### Patient {idx + 1} of {len(current['patients'])} · {escape(str(name))}")
            cols = st.columns(3)
            values = [("Age", patient.get("age"), "age"), ("Age unit", patient.get("age_unit"), "age_unit"),
                      ("Visit type", patient.get("visit_type"), "visit_type"), ("Hb", patient.get("hb"), "hb"),
                      ("BP", patient.get("bp"), "bp"), ("Weight (kg)", patient.get("weight_kg"), "weight_kg")]
            for j, (label, value, field) in enumerate(values):
                with cols[j % 3]:
                    st.markdown(f'<div class="record-label">{escape(label)}</div><div class="record-value">{escape(str(value)) if value is not None else "Not mentioned"}</div>', unsafe_allow_html=True)
                    st.markdown(f'<div class="quote">{escape(_quote(patient, field))}</div>', unsafe_allow_html=True)
            symptoms = patient.get("symptoms") or []
            st.markdown("**Symptoms:** " + (", ".join(symptoms) if symptoms else "None mentioned"))
            st.markdown(f'<div class="quote">{escape(_quote(patient, "symptoms"))}</div>', unsafe_allow_html=True)
            risk_label, emoji = {"urgent": ("URGENT", "🔴"), "refer_soon": ("REFER SOON", "🟠"), "none": ("NO RULE-TRIGGERED CONCERN", "🟢")}[assessment["risk"]]
            st.markdown(f'<div class="risk-banner {assessment["risk"]}">{emoji} {risk_label}</div>', unsafe_allow_html=True)
            if assessment["reasons"]:
                st.markdown("**Why**\n" + "\n".join(f"- {reason}" for reason in assessment["reasons"]))

            missing = [field for field in ("age", "weight_kg") if patient.get(field) is None]
            if missing:
                st.markdown("**Follow-up needed**")
                language = (current.get("source") or {}).get("language", "Hindi")
                for field in missing:
                    q = "कृपया मरीज की उम्र बताइए।" if field == "age" else "कृपया मरीज का वजन किलो में बताइए।"
                    if language.lower().startswith("marathi"):
                        q = "कृपया रुग्णाचे वय सांगा." if field == "age" else "कृपया रुग्णाचे वजन किलोमध्ये सांगा."
                    st.write(q)
                    try:
                        _audio_once(f"{current['id']}:{idx}:follow:{field}:{q}", q, "mr-IN" if language.lower().startswith("marathi") else "hi-IN")
                    except SarvamError:
                        st.caption("Audio playback could not be generated; you can still enter the answer below.")
                    answer = st.text_input("Answer (e.g. 25 saal / 52 kilo)", key=f"ans_{current['id']}_{idx}_{field}")
                    answer_audio = st.audio_input("Or record the answer", key=f"follow_audio_{current['id']}_{idx}_{field}")
                    if st.button("Transcribe answer", key=f"follow_submit_{current['id']}_{idx}_{field}", disabled=answer_audio is None):
                        try:
                            answer = stt(answer_audio.getvalue())
                            patient.setdefault("follow_up_audio", {})[field] = answer_audio.getvalue()
                            patient.setdefault("follow_up_response", {})[field] = answer
                            match = re.search(r"\d+(?:\.\d+)?", answer)
                            if match:
                                patient[field] = float(match.group())
                                if field == "age":
                                    patient["age_unit"] = "months" if re.search(r"maheene|months?|महिने|महीने", answer, re.I) else "days" if re.search(r"days?|दिन", answer, re.I) else "years"
                                patient["quotes"][field] = answer
                                updated = assess_risk(patient)
                                patient["risk"], patient["reasons"] = updated["risk"], updated["reasons"]
                                st.rerun()
                            else:
                                st.warning("Please say the number clearly; no value was added.")
                        except SarvamError:
                            st.warning("Couldn't transcribe that answer. Please retry or type it above.")
                    response_audio = (patient.get("follow_up_audio") or {}).get(field)
                    response_text = (patient.get("follow_up_response") or {}).get(field)
                    if response_audio:
                        st.caption(f"ASHA worker response: {response_text or 'Recorded answer'}")
                        st.audio(response_audio, format="audio/wav")
                    answer = answer or response_text
                    if answer:
                        if st.button("🔊 Hear response", key=f"hear_response_{current['id']}_{idx}_{field}"):
                            try:
                                _audio_once(f"{current['id']}:{idx}:response:{field}:{answer}", answer,
                                            "mr-IN" if language.lower().startswith("marathi") else "hi-IN")
                            except SarvamError:
                                st.caption("Response audio could not be generated.")
                        match = re.search(r"\d+(?:\.\d+)?", answer)
                        if match:
                            patient[field] = float(match.group())
                            if field == "age":
                                patient["age_unit"] = "months" if re.search(r"maheene|months?|महिने|महीने", answer, re.I) else "days" if re.search(r"days?|दिन", answer, re.I) else "years"
                            patient["quotes"][field] = answer
                            assessment = assess_risk(patient)
                            patient["risk"], patient["reasons"] = assessment["risk"], assessment["reasons"]
                        else:
                            st.warning("Please enter a number clearly; no value was added.")

            row_id = f"{current['id']}:{idx}"
            updated_assessment = assess_risk(patient)
            patient["risk"], patient["reasons"] = updated_assessment["risk"], updated_assessment["reasons"]
            updated_label = {"urgent": "urgent", "refer_soon": "refer soon", "none": "no configured rule triggered"}[patient["risk"]]
            confirmation = f"{name}, {patient.get('age') if patient.get('age') is not None else 'age not mentioned'} {patient.get('age_unit') or ''}. Risk category: {updated_label}. Is this correct?"
            try:
                _audio_once(f"{row_id}:confirm", confirmation, "hi-IN")
            except SarvamError:
                st.caption("🔊 Audio playback could not be generated; review the record manually.")
            left, right = st.columns(2)
            if left.button("✅ Confirm", key=f"confirm_{row_id}", use_container_width=True):
                if row_id not in st.session_state.confirmed_ids:
                    st.session_state.register.append({"Timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
                        "Name": patient.get("name"), "Age": patient.get("age"), "Age Unit": patient.get("age_unit"),
                        "Visit Type": patient.get("visit_type"), "Hb": patient.get("hb"), "BP": patient.get("bp"),
                        "Weight (kg)": patient.get("weight_kg"), "Symptoms": ", ".join(patient.get("symptoms") or []),
                        "Risk": patient["risk"], "Reasons": "; ".join(patient["reasons"]) or "No configured rule triggered",
                        "_id": row_id})
                    st.session_state.confirmed_ids.add(row_id)
                st.success("Record added to the session register.")
            if right.button("🔄 Redo", key=f"redo_{row_id}", use_container_width=True):
                st.session_state.current = None
                st.rerun()

else:
    st.markdown('<div class="section-label">02 / CHECK WHAT WAS HEARD</div><h2 class="section-title">Review transcript</h2><div class="empty-state">Record a note or choose a synthetic sample to see its transcript here.</div>', unsafe_allow_html=True)
    st.markdown('<div class="section-label">03 / VERIFY EACH PERSON</div><h2 class="section-title">Review patient records</h2><div class="empty-state">Patient details, source quotes, and rule-based flags will appear here before you confirm them.</div>', unsafe_allow_html=True)

st.markdown('<div class="section-label">04 / SAVE AND EXPORT</div><h2 class="section-title">Confirmed session register</h2>', unsafe_allow_html=True)
if st.session_state.register:
    frame = pd.DataFrame(st.session_state.register).drop(columns=["_id"], errors="ignore")
    st.dataframe(frame, use_container_width=True, hide_index=True)
    st.download_button("⬇ Download Register CSV", frame.to_csv(index=False).encode("utf-8-sig"),
                       "asha_register.csv", "text/csv", use_container_width=True)
else:
    st.markdown('<div class="empty-state">No confirmed records yet. Review a patient and choose Confirm to add them to this session.</div>', unsafe_allow_html=True)

