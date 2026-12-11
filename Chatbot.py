"""Patient chat page. Run with:  streamlit run Chatbot.py   (add ?dev=1 to the URL to see the agents working)"""
import streamlit as st

import bot
import guided
import data
import db
import i18n
import llm
import styles

st.set_page_config(page_title=f"{data.CLINIC} · Book a doctor", page_icon="🩺", layout="wide")
DEV = st.query_params.get("dev") == "1" and not llm.USING_GROQ  # developer view only on your own laptop
MAX_USER_MESSAGES = 40  # hosted demo only: protects the free API quota
styles.inject()
# keep the booking panel in view while the chat scrolls (sticky right-hand column)
st.markdown(
    """
    <style>
      [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child,
      [data-testid="stHorizontalBlock"] > [data-testid="column"]:last-child {
        position: sticky; top: 3.6rem; align-self: flex-start;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

if "bot" not in st.session_state:
    st.session_state.bot = bot.new_state()
state = st.session_state.bot

lang = state.get("lang") or "en"
T = lambda key, **kw: i18n.tr(lang, key, **kw)


def reset_chat():
    st.session_state.bot = bot.new_state()

with st.sidebar:
    st.button(T("new_chat"), width="stretch", on_click=reset_chat, key="new_chat_sidebar")

left, right = st.columns([3, 2], gap="large")

with left:
    st.title(f"🩺 {data.CLINIC}")
    st.caption(T("page_caption"))
    for i, m in enumerate(state["messages"]):
        with st.chat_message(m["role"], avatar="🩺" if m["role"] == "assistant" else None):
            st.markdown(m["content"])
            for doc_id in m.get("cards", []):
                styles.doctor_card(data.doctor_by_id(doc_id), lang)

with right:
    booking = styles.booking_panel(state)
    if booking:
        st.link_button(T("btn_calendar"), booking["calendar_url"], width="stretch", type="primary")
        st.download_button(T("btn_ics"), booking["ics"], file_name=f"appointment-{booking['id']}.ics",
                           mime="text/calendar", width="stretch")

prompt = None
hindi_guided = lang == "hi" and state["stage"] not in ("language", "ended")
if state["stage"] == "ended":
    st.info(T("ended_info"))
    st.button(T("start_new"), type="primary", on_click=reset_chat, key="new_chat_main")
elif llm.USING_GROQ and sum(m["role"] == "user" for m in state["messages"]) >= MAX_USER_MESSAGES:
    st.info(T("limit_msg"))
    st.button(T("start_new"), type="primary", on_click=reset_chat, key="new_chat_main")
else:
    if state["stage"] == "language":   # the very first question: which language?
        for col, label in zip(st.columns(len(i18n.LANG_BUTTONS)), i18n.LANG_BUTTONS):
            if col.button(label, width="stretch"):
                prompt = label
    if hindi_guided:   # Hindi: nothing to type, only buttons and dropdowns
        with left:
            with st.container(border=True):
                prompt = guided.hindi_input(state)
    else:
        placeholder = i18n.tr(None, "placeholder_lang") if state["stage"] == "language" else T("placeholder")
        prompt = prompt or st.chat_input(placeholder, max_chars=300)

if prompt:
    try:
        with st.spinner("Thinking..."):
            bot.handle(state, prompt)
    except llm.LLMUnavailable as e:
        print("LLM error:", e, flush=True)  # shows up in Streamlit Cloud's app logs
        st.session_state["last_llm_error"] = str(e)[:300]
        st.error(T("err_hosted" if llm.USING_GROQ else "err_local"))
    else:
        st.rerun()

if st.session_state.get("last_llm_error"):
    st.caption(f"Technical detail: {st.session_state['last_llm_error']}")

if DEV:
    with st.sidebar:
        st.divider()
        st.subheader("Developer view")
        st.caption(f"Stage: `{state['stage']}`")
        st.json(state["ctx"], expanded=False)
        for turn in reversed(state["trace"][-5:]):
            with st.expander(f"You: {turn['user'][:40]}"):
                for a in turn["agents"]:
                    st.markdown(f"**{a['agent']}**")
                    st.json(a["output"], expanded=False)
        if st.button("Delete all demo bookings"):
            db.clear_all()
            st.rerun()
