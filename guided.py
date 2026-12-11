"""Hindi mode: no typing. Every step is a button or a dropdown.
Each choice is turned into a short Hindi sentence, which goes through the same bot as typed text."""
import streamlit as st

import data
import i18n
import scheduling as sch

# (what the patient sees, the keyword-rich sentence sent to the bot)
CONCERNS = [
    "बुखार, खांसी, जुकाम या सामान्य जाँच",
    "सीने में दर्द या दिल की समस्या",
    "त्वचा, दाने या खुजली",
    "बच्चे की तबीयत",
    "कमर, घुटने या हड्डी में दर्द",
    "कान, नाक या गले की समस्या",
]
SYMPTOMS = [
    "बुखार", "खांसी", "जुकाम", "सिरदर्द", "पेट दर्द", "उल्टी", "कमज़ोरी", "थकान",
    "सीने में दर्द", "खुजली", "दाने", "कमर दर्द", "घुटने में दर्द", "गले में दर्द", "कान दर्द",
]


def _doc_label(d):
    return f"{d['name']} · {i18n.spec_label('hi', d['specialisation'])} · {d['experience']} साल अनुभव · Rs {d['fee']}"


def _concern_picker(key):
    c = st.selectbox("आपको क्या परेशानी है?", CONCERNS, index=None, placeholder="चुनें…", key=f"concern_{key}")
    if c and st.button("आगे बढ़ें", type="primary", key=f"concern_go_{key}"):
        return f"मुझे {c} के लिए डॉक्टर चाहिए"
    return None


def _doctor_buttons(state, with_no=True):
    prompt = None
    cands = [data.doctor_by_id(i) for i in state["ctx"]["candidates"]]
    for d in cands:
        if st.button(f"{_doc_label(d)} — बुक करें", key=f"pick_{d['id']}", width="stretch"):
            prompt = f"{d['name']} से बुक करें"
    if with_no and st.button("नहीं, धन्यवाद", key="decline", width="stretch"):
        prompt = "नहीं, धन्यवाद"
    return prompt


def _slot_picker(state):
    doc = data.doctor_by_id(state["ctx"]["doctor"])
    avail = sch.upcoming_availability(doc)
    if not avail:
        return None
    days = {d: times for d, times in avail}
    day = st.selectbox("तारीख", list(days), format_func=lambda d: i18n.date_label(d, "hi"), key=f"day_{doc['id']}")
    time = st.selectbox("समय", days[day], format_func=sch.fmt_time, key=f"time_{doc['id']}_{day}")
    prompt = None
    c1, c2 = st.columns(2)
    if c1.button("यह समय बुक करें", type="primary", width="stretch", key="slot_go"):
        prompt = f"{day.strftime('%d/%m/%Y')} को {sch.fmt_time(time)}"
    if c2.button("इनमें से कोई समय नहीं चलेगा", width="stretch", key="slot_none"):
        prompt = "कोई समय नहीं चलेगा"
    return prompt


def _intake_form(state):
    ctx = state["ctx"]
    missing = [f for f in ("name", "age", "symptoms") if not ctx.get(f)]
    with st.form("intake_form"):
        name = age = symptoms = None
        if "name" in missing:
            name = st.text_input("मरीज़ का नाम", max_chars=40)
        if "age" in missing:
            age = st.number_input("उम्र (साल)", min_value=1, max_value=110, value=None, step=1, placeholder="उम्र")
        if "symptoms" in missing:
            symptoms = st.multiselect("लक्षण (एक या ज़्यादा चुनें)", SYMPTOMS)
        sent = st.form_submit_button("बुकिंग पक्की करें", type="primary")
    if not sent:
        return None
    parts = []
    if "name" in missing:
        if not (name or "").strip():
            st.warning("कृपया नाम लिखें।")
            return None
        parts.append(f"मेरा नाम {name.strip()} है")
    if "age" in missing:
        if not age:
            st.warning("कृपया उम्र चुनें।")
            return None
        parts.append(f"मेरी उम्र {int(age)} साल है")
    if "symptoms" in missing:
        if not symptoms:
            st.warning("कृपया कम से कम एक लक्षण चुनें।")
            return None
        parts.append("लक्षण: " + ", ".join(symptoms))
    return "। ".join(parts)


def hindi_input(state):
    """Draw the controls for the current step. Returns the sentence to send, or None."""
    stage = state["stage"]
    if stage == "start":
        prompt = _concern_picker("start")
        docs = st.selectbox("या सीधे डॉक्टर चुनें", [d["name"] for d in data.DOCTORS], index=None,
                            placeholder="डॉक्टर चुनें…", key="doc_start",
                            format_func=lambda n: _doc_label(next(d for d in data.DOCTORS if d["name"] == n)))
        if docs and st.button("इन डॉक्टर से बुक करें", key="doc_start_go"):
            prompt = f"{docs} से बुक करें"
        return prompt
    if stage == "need_concern":
        return _concern_picker("need")
    if stage in ("ask_continue", "pick_doctor"):
        return _doctor_buttons(state)
    if stage == "pick_slot":
        return _slot_picker(state)
    if stage == "intake":
        return _intake_form(state)
    return None
