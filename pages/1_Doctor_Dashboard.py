"""Doctor page: who is booked, when, with the patient's basic details and symptoms."""
from datetime import datetime

import pandas as pd
import streamlit as st

import data
import db
import scheduling as sch
import styles

st.set_page_config(page_title=f"{data.CLINIC} · Doctor dashboard", page_icon="📋", layout="wide")
styles.inject()
st.markdown("<style>.block-container {max-width: 1100px;}</style>", unsafe_allow_html=True)

st.title("📋 Doctor dashboard")
st.caption("Demo page: pick a doctor to see their bookings. A real system would require a doctor login.")

names = {d["id"]: f"{d['name']} ({d['specialisation']})" for d in data.DOCTORS}
doctor_id = st.selectbox("Doctor", list(names), format_func=names.get)
doc = data.doctor_by_id(doctor_id)
styles.doctor_card(doc)

rows = db.appointments_for(doctor_id)
now = sch.now_ist().replace(tzinfo=None)


def when(r):
    return datetime.fromisoformat(f"{r['slot_date']}T{r['slot_time']}")


upcoming = [r for r in rows if when(r) >= now]
past = [r for r in rows if when(r) < now]
today = [r for r in upcoming if r["slot_date"] == now.date().isoformat()]

c1, c2, c3 = st.columns(3)
c1.metric("Today", len(today))
c2.metric("Upcoming", len(upcoming))
c3.metric("Past", len(past))
st.write("")


def table(items):
    if not items:
        st.info("No appointments here yet.")
        return
    today_iso = now.date().isoformat()
    df = pd.DataFrame([{
        "When": ("🟢 Today" if r["slot_date"] == today_iso else
                 "🔵 Upcoming" if when(r) >= now else "⚪ Past"),
        "Date": datetime.fromisoformat(r["slot_date"]).strftime("%a %d %b %Y"),
        "Time": sch.fmt_time(r["slot_time"]),
        "Patient": r["patient_name"],
        "Age": r["patient_age"],
        "Symptoms": r["symptoms"],
        "Booking #": r["id"],
    } for r in items])
    st.dataframe(df, hide_index=True, width="stretch")


tab_up, tab_past = st.tabs(["Upcoming", "Past"])
with tab_up:
    table(upcoming)
with tab_past:
    table(list(reversed(past)))

st.button("🔄 Refresh")
