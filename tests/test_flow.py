"""Offline tests: the AI model is replaced by a fake that returns nothing, so the plain-code fallbacks
(keywords, date parser, slot logic, database) are what get tested. Run:  python -m pytest -q  (or python tests/test_flow.py)"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db
db.DB_PATH = __import__("pathlib").Path(tempfile.mkdtemp()) / "t.db"

import llm
llm.chat_json = lambda system, user: {}
llm.chat_text = lambda system, user: ""

import bot, data
import scheduling as sch
from datetime import timedelta


def say(state, text):
    bot.handle(state, text)
    return [m for m in state["messages"] if m["role"] == "assistant"][-1]["content"], state["stage"]


def last_replies(state, n=2):
    return [m["content"] for m in state["messages"] if m["role"] == "assistant"][-n:]


def test_date_time_parsing():
    today = sch.now_ist().date()
    assert sch.parse_date("tomorrow at 5pm", today) == today + timedelta(days=1)
    assert sch.parse_date("on 15 dec", today).month == 12
    assert sch.parse_date("dec 15th", today).day == 15
    assert sch.parse_date("next friday", today).weekday() == 4
    assert sch.parse_time_candidates("5 pm") == [(17, 0)]
    assert sch.parse_time_candidates("at 11") == [(11, 0), (23, 0)]
    assert sch.parse_time_candidates("17:30") == [(17, 30)]
    assert sch.parse_time_candidates("10:30 am") == [(10, 30)]


def test_unknown_doctor_then_concern_then_decline():
    s = bot.new_state()
    msg, stage = say(s, "I want to see Dr. Zhao")
    assert "don't have" in msg and stage == "need_concern"
    msg, stage = say(s, "I have a skin rash and itching")
    assert stage == "ask_continue"
    assert any("Dermatologist" in m["content"] for m in s["messages"] if m["role"] == "assistant")
    cards = [m for m in s["messages"] if m.get("cards")][-1]["cards"]
    assert set(cards) == {"derm-bhatia", "derm-sethi"}
    msg, stage = say(s, "no")
    assert "Thank you" in msg and stage == "ended"
    assert bot.handle(s, "hello again") is None and s["messages"][-1]["content"] == msg


def test_full_booking_and_double_booking_blocked():
    s = bot.new_state()
    say(s, "I need Dr. Iyer")
    assert s["stage"] == "pick_slot"
    doc = data.doctor_by_id("gp-iyer")
    avail = sch.upcoming_availability(doc)
    day, times = avail[0]
    t = times[0]
    hh, mm = map(int, t.split(":"))
    msg, stage = say(s, f"{day.isoformat()[8:]}/{day.isoformat()[5:7]} at {hh:02d}:{mm:02d}")
    assert stage == "intake", msg
    msg, stage = say(s, "my name is Asha Rao")
    assert stage == "intake" and "age" in msg.lower()
    msg, stage = say(s, "22")
    assert "symptoms" in msg.lower()
    msg, stage = say(s, "fever and sore throat since two days")
    assert stage == "ended"
    booking = [m for m in s["messages"] if m.get("booking")][-1]["booking"]
    assert booking["calendar_url"].startswith("https://calendar.google.com/")
    assert booking["ics"].startswith(b"BEGIN:VCALENDAR")
    rows = db.appointments_for("gp-iyer")
    assert len(rows) == 1 and rows[0]["patient_name"] == "Asha Rao" and rows[0]["patient_age"] == 22

    # same slot again must be refused
    s2 = bot.new_state()
    say(s2, "book Dr. Iyer")
    msg, stage = say(s2, f"{day.isoformat()[8:]}/{day.isoformat()[5:7]} at {hh:02d}:{mm:02d}")
    assert stage == "pick_slot" and "isn't free" in msg


def test_concern_first_and_pick_by_experience():
    s = bot.new_state()
    say(s, "my child has a fever")
    assert s["stage"] == "ask_continue"
    msg, stage = say(s, "yes")
    assert stage == "pick_doctor"
    msg, stage = say(s, "the more experienced one")
    assert stage == "pick_slot" and "Nambiar" in msg


def test_name_and_age_in_one_message():
    import agents
    r = agents.intake("my name is Asha Rao and I am 22", ["name", "age", "symptoms"])
    assert r["name"] == "Asha Rao" and r["age"] == 22


def test_symptoms_are_not_taken_as_a_name():
    import agents
    text = "im tired and dizzy and coughing all the time and i have a fever"
    real = llm.chat_json
    llm.chat_json = lambda system, user: {"name": text, "age": None, "symptoms": None}  # a confused model
    try:
        r = agents.intake(text, ["name", "age", "symptoms"])
    finally:
        llm.chat_json = real
    assert r["name"] is None and r["symptoms"] == text
    assert agents.valid_name("Asha Rao") and not agents.valid_name("fever and cough")


def test_no_suitable_time_redirects_to_other_doctor_then_ends():
    s = bot.new_state()
    say(s, "I want to see Dr. Zhao")
    say(s, "skin rash")                      # two dermatologists
    say(s, "yes")
    say(s, "the more experienced one")       # Dr. Bhatia
    assert s["stage"] == "pick_slot"
    msg, stage = say(s, "I'm not available on any of these times")
    assert stage == "ask_continue"
    cards = [m for m in s["messages"] if m.get("cards")][-1]["cards"]
    assert cards == ["derm-sethi"]
    msg, stage = say(s, "yes")
    assert stage == "pick_slot" and "Sethi" in msg
    msg, stage = say(s, "none")
    assert stage == "ended" and "don't have any other" in "".join(
        m["content"] for m in s["messages"] if m["role"] == "assistant")


def test_single_doctor_specialisation_ends_politely():
    s = bot.new_state()
    say(s, "book Dr. Deshmukh")
    assert s["stage"] == "pick_slot"
    msg, stage = say(s, "none of these times work")
    assert stage == "ended"


def test_time_with_a_negative_is_still_read_as_a_time():
    s = bot.new_state()
    say(s, "book Dr. Iyer")
    doc = data.doctor_by_id("gp-iyer")
    day, times = sch.upcoming_availability(doc)[0]
    msg, stage = say(s, f"not available on mon but {day.day}/{day.month} at {times[0]} works")
    assert stage == "intake", msg


def all_bot_text(state):
    return "\n".join(m["content"] for m in state["messages"] if m["role"] == "assistant")


def test_language_question_comes_first_and_is_remembered():
    s = bot.new_state()
    assert s["stage"] == "language"
    first = s["messages"][0]["content"]
    assert "English" in first and "हिन्दी" in first and "Hinglish" not in first.replace("Namaste", "") or "bhasha" in first
    msg, stage = say(s, "Hinglish")
    assert s["lang"] == "hinglish" and stage == "start" and "Hinglish" in msg
    msg, stage = say(s, "mujhe bukhar hai aur khansi")
    assert stage == "ask_continue" and "sahi rahenge" in all_bot_text(s)


def test_full_booking_in_hindi():
    s = bot.new_state()
    say(s, "हिन्दी")
    assert s["lang"] == "hi"
    say(s, "मुझे त्वचा में खुजली और दाने हैं")           # skin itch + rash
    assert s["stage"] == "ask_continue"
    cards = [m for m in s["messages"] if m.get("cards")][-1]["cards"]
    assert set(cards) == {"derm-bhatia", "derm-sethi"}
    say(s, "हाँ")
    assert s["stage"] == "pick_doctor"
    say(s, "पहला")
    assert s["stage"] == "pick_slot"
    doc = data.doctor_by_id("derm-bhatia")
    day, times = sch.upcoming_availability(doc)[0]
    say(s, f"{day.day}/{day.month} {int(times[0][:2])} बजे")
    assert s["stage"] == "intake", all_bot_text(s)[-300:]
    say(s, "मेरा नाम आर्या शर्मा है और मेरी उम्र 24 साल है")
    assert s["ctx"].get("name") == "आर्या शर्मा" and s["ctx"].get("age") == 24
    say(s, "चेहरे पर दाने और खुजली")
    assert s["stage"] == "ended"
    row = db.appointments_for("derm-bhatia")[-1]
    assert row["patient_name"] == "आर्या शर्मा" and row["patient_age"] == 24
    assert "धन्यवाद" in all_bot_text(s)


def test_hinglish_no_and_time_rejection():
    s = bot.new_state()
    say(s, "Hinglish")
    say(s, "mujhe doctor sharma se milna hai")
    assert s["stage"] == "need_concern" and "Maaf kijiye" in all_bot_text(s)
    say(s, "mere bachche ko bukhar hai")
    assert s["stage"] == "ask_continue"
    say(s, "nahi")
    assert s["stage"] == "ended" and "shukriya" in all_bot_text(s)


def test_hindi_words_for_dates_and_yes_no():
    today = sch.now_ist().date()
    assert sch.parse_date("कल", today) == today + timedelta(days=1)
    assert sch.parse_date("kal subah", today) == today + timedelta(days=1)
    assert sch.parse_date("guruvar", today).weekday() == 3
    assert sch.parse_time_candidates("5 baje") == [(5, 0), (17, 0)]
    import agents
    assert agents.is_yes("haan ji") and agents.is_yes("हाँ") and agents.is_no("nahi chahiye") and agents.is_no("नहीं")
    assert not agents.is_no("haan")


def test_skipping_the_language_question_guesses_it():
    s = bot.new_state()
    say(s, "mujhe bukhar hai aur sar dard")
    assert s["lang"] == "hinglish" and s["stage"] == "ask_continue"
    s2 = bot.new_state()
    say(s2, "I have a skin rash")
    assert s2["lang"] == "en" and s2["stage"] == "ask_continue"


def test_hindi_emergency_note():
    s = bot.new_state()
    say(s, "हिन्दी")
    bot.handle(s, "मरीज़ बेहोश हो गया है")
    assert "112" in all_bot_text(s)


def test_emergency_note():
    s = bot.new_state()
    bot.handle(s, "I have severe chest pain")
    assert any("112" in m["content"] for m in s["messages"] if m["role"] == "assistant")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok", name)
