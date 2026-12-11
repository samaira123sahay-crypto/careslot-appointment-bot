"""Shared look for both pages: CSS and small HTML snippets (cards, avatars, tags, booking panel)."""
from datetime import date
from html import escape

import streamlit as st

import data
import scheduling as sch

# specialisation -> (background, text) for the tag and the avatar
SPEC_COLORS = {
    "General Physician": ("#0f3a37", "#5eead4"),
    "Cardiologist": ("#3f1d24", "#fca5a5"),
    "Dermatologist": ("#3d2e10", "#fcd34d"),
    "Pediatrician": ("#142a4d", "#93c5fd"),
    "Orthopedist": ("#2c2150", "#c4b5fd"),
    "ENT Specialist": ("#16351f", "#86efac"),
}

CSS = """
<style>
  @import url('https://fonts.googleapis.com/css2?family=Oswald:wght@400;500;600;700&family=PT+Sans:ital,wght@0,400;0,700;1,400&display=swap');
  /* PT Sans for everything, Oswald for headings. Icons and code keep their own fonts. */
  html, body, .stApp, .stApp * {font-family: 'PT Sans', sans-serif;}
  .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h1 *, .stApp h2 *, .stApp h3 *, .stApp h4 *,
  .doc-name, .when, .fee, .pill, .panel-title {font-family: 'Oswald', sans-serif !important; letter-spacing: 0.3px;}
  .stApp code, .stApp pre, .stApp code * {font-family: 'Source Code Pro', monospace !important;}
  .stApp [data-testid="stIconMaterial"], .stApp [class*="material-symbols"] {font-family: 'Material Symbols Rounded' !important;}

  /* compact layout: less padding, tighter gaps */
  .block-container {max-width: 1250px; padding: 3.4rem 2rem 6rem 2rem;}
  [data-testid="stVerticalBlock"] {gap: 0.55rem;}
  .stApp h1 {font-size: 3rem; line-height: 1.15; padding: 0; margin: 0 0 0.6rem 0;}
  .stChatMessage {background: transparent; padding: 0.25rem 0;}
  [data-testid="stCaptionContainer"] {margin: 0.5rem 0 1.6rem 0;}

  .doc-card {display: flex; align-items: center; gap: 12px; background: #121b2e; border: 1px solid #223152;
             border-radius: 12px; padding: 9px 14px; margin: 5px 0;}
  .avatar {width: 40px; height: 40px; border-radius: 50%; display: flex; align-items: center;
           justify-content: center; font-weight: 700; font-size: 0.9rem; flex-shrink: 0;}
  .doc-main {flex: 1; min-width: 0;}
  .doc-name {font-weight: 500; font-size: 1.05rem; margin: 0 0 2px 0;}
  .tag {display: inline-block; font-size: 0.76rem; font-weight: 700; padding: 1px 9px; border-radius: 999px;}
  .doc-meta {color: #8da2c4; font-size: 0.84rem; margin-top: 2px;}
  .doc-fee {text-align: right; flex-shrink: 0;}
  .fee {font-weight: 600; font-size: 1.1rem; color: #60a5fa;}

  .panel {background: #121b2e; border: 1px solid #223152; border-radius: 14px; padding: 14px 18px;}
  .panel-head {display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;}
  .panel-title {font-size: 1.15rem; font-weight: 500;}
  .pill {font-size: 0.78rem; font-weight: 600; padding: 2px 10px; border-radius: 999px;}
  .pill.idle {background: #1b2740; color: #8da2c4;}
  .pill.live {background: #142a4d; color: #93c5fd;}
  .pill.done {background: #12351f; color: #86efac;}
  .when {font-size: 1.5rem; font-weight: 500; margin: 6px 0 2px 0; color: #e6edf7;}
  .when.empty {color: #53668a;}
  .rows {display: grid; grid-template-columns: 78px 1fr; row-gap: 6px; margin-top: 10px; font-size: 0.95rem;
         border-top: 1px solid #223152; padding-top: 10px;}
  .rows .k {color: #8da2c4;}
  .rows .empty {color: #53668a;}
  div[data-testid="stMetric"] {background: #121b2e; border: 1px solid #223152; border-radius: 12px; padding: 10px 14px;}
</style>
"""


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def initials(name):
    parts = [p for p in name.replace("Dr.", "").split() if p]
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()


def tag(spec):
    bg, fg = SPEC_COLORS.get(spec, ("#1f2937", "#d1d5db"))
    return f"<span class='tag' style='background:{bg};color:{fg}'>{escape(spec)}</span>"


def avatar(doc):
    bg, fg = SPEC_COLORS.get(doc["specialisation"], ("#1f2937", "#d1d5db"))
    return f"<div class='avatar' style='background:{bg};color:{fg}'>{initials(doc['name'])}</div>"


def doctor_card(doc):
    st.markdown(
        f"<div class='doc-card'>{avatar(doc)}"
        f"<div class='doc-main'><p class='doc-name'>{doc['name']}</p>{tag(doc['specialisation'])}"
        f"<div class='doc-meta'>{doc['experience']} years of experience</div></div>"
        f"<div class='doc-fee'><div class='fee'>₹{doc['fee']}</div><div class='doc-meta'>per visit</div></div></div>",
        unsafe_allow_html=True,
    )


def _row(label, value):
    cls = "" if value else "empty"
    return f"<span class='k'>{label}</span><span class='{cls}'>{escape(str(value)) if value else 'Not given yet'}</span>"


def booking_panel(state):
    """Right-hand panel: fills in as the chat goes. Returns the confirmed booking (or None)."""
    ctx = state["ctx"]
    booking = next((m["booking"] for m in reversed(state["messages"]) if m.get("booking")), None)
    doc = data.doctor_by_id(ctx["doctor"]) if ctx.get("doctor") else None

    if booking:
        pill = f"<span class='pill done'>✓ Confirmed · #{booking['id']}</span>"
    elif doc:
        pill = "<span class='pill live'>In progress</span>"
    else:
        pill = "<span class='pill idle'>Waiting</span>"

    when_html = "<div class='when empty'>Date and time not chosen</div>"
    if ctx.get("date"):
        day = sch.fmt_date(date.fromisoformat(ctx["date"]))
        t = sch.fmt_time(ctx["time"]) if ctx.get("time") else "time not chosen"
        when_html = f"<div class='when'>{escape(day)} · {escape(t)}</div>"

    doc_html = "<div class='doc-meta'>No doctor selected yet</div>"
    if doc:
        doc_html = (f"<div class='doc-card' style='margin:4px 0'>{avatar(doc)}<div class='doc-main'>"
                    f"<p class='doc-name'>{doc['name']}</p>{tag(doc['specialisation'])}"
                    f"<div class='doc-meta'>{doc['experience']} yrs experience</div></div>"
                    f"<div class='doc-fee'><div class='fee'>₹{doc['fee']}</div></div></div>")

    patient = None
    if ctx.get("name"):
        patient = ctx["name"] + (f", {ctx['age']}" if ctx.get("age") else "")

    fee_text = f"Rs {doc['fee']}, pay at the clinic" if doc else None
    st.markdown(
        f"<div class='panel'><div class='panel-head'><span class='panel-title'>Your booking</span>{pill}</div>"
        f"{doc_html}{when_html}"
        f"<div class='rows'>{_row('Patient', patient)}{_row('Symptoms', ctx.get('symptoms'))}"
        f"{_row('Fee', fee_text)}</div></div>",
        unsafe_allow_html=True,
    )
    return booking
