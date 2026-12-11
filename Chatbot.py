"""Patient chat page. Run with:  streamlit run Chatbot.py   (add ?dev=1 to the URL to see the agents working)"""
import streamlit as st

import bot
import data
import db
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

with st.sidebar:
    if st.button("➕ New chat", width="stretch"):
        st.session_state.bot = bot.new_state()
        st.rerun()

left, right = st.columns([3, 2], gap="large")

with left:
    st.title(f"🩺 {data.CLINIC}")
    st.caption("Demo with fictional doctors and mock data. Not for medical advice.")
    for i, m in enumerate(state["messages"]):
        with st.chat_message(m["role"], avatar="🩺" if m["role"] == "assistant" else None):
            st.markdown(m["content"])
            for doc_id in m.get("cards", []):
                styles.doctor_card(data.doctor_by_id(doc_id))

with right:
    booking = styles.booking_panel(state)
    if booking:
        st.link_button("📅 Add to Google Calendar", booking["calendar_url"], width="stretch", type="primary")
        st.download_button("⬇ Download .ics", booking["ics"], file_name=f"appointment-{booking['id']}.ics",
                           mime="text/calendar", width="stretch")

prompt = None
if state["stage"] == "ended":
    st.info("This chat has ended. Start a new chat to book another appointment.")
    if st.button("Start a new chat", type="primary"):
        st.session_state.bot = bot.new_state()
        st.rerun()
elif llm.USING_GROQ and sum(m["role"] == "user" for m in state["messages"]) >= MAX_USER_MESSAGES:
    st.info("This demo chat has reached its message limit. Start a new chat to continue.")
    if st.button("Start a new chat", type="primary"):
        st.session_state.bot = bot.new_state()
        st.rerun()
else:
    prompt = st.chat_input("Type your message...", max_chars=300)

if prompt:
    try:
        with st.spinner("Thinking..."):
            bot.handle(state, prompt)
    except llm.LLMUnavailable as e:
        print("LLM error:", e, flush=True)  # shows up in Streamlit Cloud's app logs
        st.session_state["last_llm_error"] = str(e)[:300]
        st.error("The AI model isn't reachable right now. " + ("Please try again in a moment." if llm.USING_GROQ else "Open the Ollama app (or run `ollama serve`) and try again.") + "")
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
