"""Hindi mode is all buttons and dropdowns. Drives the real page with Streamlit's AppTest."""
import os, sys
import pathlib
import pytest
from streamlit.testing.v1 import AppTest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
APP = str(ROOT / "Chatbot.py")

import llm


@pytest.fixture(autouse=True)
def no_ai(monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "chat_json", lambda *a, **k: {})
    monkeypatch.setattr(llm, "chat_text", lambda *a, **k: "")
    import db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")


def btn(at, text):
    return next(b for b in at.button if text in b.label)


def test_hindi_booking_without_typing():
    at = AppTest.from_file(APP, default_timeout=30).run()
    btn(at, "हिन्दी").click().run()
    assert at.session_state.bot["lang"] == "hi"
    assert len(at.chat_input) == 0                      # nothing to type
    at.selectbox[0].select("बच्चे की तबीयत").run()
    btn(at, "आगे बढ़ें").click().run()
    assert at.session_state.bot["stage"] == "ask_continue"
    btn(at, "Dr. Priya Nambiar").click().run()
    assert at.session_state.bot["stage"] == "pick_slot", at.session_state.bot["messages"][-1]
    btn(at, "यह समय बुक करें").click().run()
    assert at.session_state.bot["stage"] == "intake"
    at.text_input[0].set_value("Asha Rao")
    at.number_input[0].set_value(7)
    at.multiselect[0].set_value(["बुखार", "खांसी"])
    btn(at, "बुकिंग पक्की करें").click().run()
    s = at.session_state.bot
    assert s["stage"] == "ended", s["messages"][-1]
    assert s["ctx"]["name"] == "Asha Rao" and s["ctx"]["age"] == 7 and "बुखार" in s["ctx"]["symptoms"]
    assert not at.exception


def test_hindi_decline_and_no_time_redirect():
    at = AppTest.from_file(APP, default_timeout=30).run()
    btn(at, "हिन्दी").click().run()
    at.selectbox[0].select("त्वचा, दाने या खुजली").run()
    btn(at, "आगे बढ़ें").click().run()
    btn(at, "Dr. Neha Bhatia").click().run()
    assert at.session_state.bot["stage"] == "pick_slot"
    btn(at, "कोई समय नहीं").click().run()
    s = at.session_state.bot
    assert s["stage"] == "ask_continue" and s["ctx"]["candidates"] == ["derm-sethi"]
    btn(at, "नहीं, धन्यवाद").click().run()
    assert at.session_state.bot["stage"] == "ended"


def test_every_concern_finds_the_right_specialisation():
    import guided, bot, data
    expect = ["General Physician", "Cardiologist", "Dermatologist", "Pediatrician", "Orthopedist", "ENT Specialist"]
    for label, spec in zip(guided.CONCERNS, expect):
        s = bot.new_state()
        bot.handle(s, "हिन्दी")
        bot.handle(s, f"मुझे {label} के लिए डॉक्टर चाहिए")
        assert s["stage"] == "ask_continue", label
        assert s["ctx"]["candidates"][0] in [d["id"] for d in data.doctors_for(spec)], label


def test_pick_doctor_by_name_from_start():
    at = AppTest.from_file(APP, default_timeout=30).run()
    btn(at, "हिन्दी").click().run()
    at.selectbox[1].select("Dr. Tara Menon").run()
    btn(at, "इन डॉक्टर से बुक करें").click().run()
    assert at.session_state.bot["stage"] == "pick_slot"
