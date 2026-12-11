"""The conversation: a small state machine that decides WHICH agent runs at each step.

stages:  start -> (need_concern) -> ask_continue -> (pick_doctor) -> pick_slot -> intake -> ended
Every call to handle() takes the patient's message and appends the bot's replies to state["messages"].
"""
import copy
import re
from datetime import date, timedelta

import agents
import data
import db
import scheduling as sch
from data import CLINIC

GREETING = (
    f"Hi, I'm the {CLINIC} booking assistant. Tell me which doctor you'd like to see, "
    "or what's troubling you, and I'll help you book an appointment."
)
EMERGENCY = (
    "**If this is an emergency, please call 112 or go to the nearest hospital right away.** "
    "I can only book routine appointments."
)
_EMERGENCY_RE = re.compile(
    r"(can'?t breathe|cannot breathe|difficulty breathing|trouble breathing|severe chest pain|unconscious|"
    r"heavy bleeding|suicid|overdose|seizure|stroke)", re.I)
THANKS = f"Thank you for visiting {CLINIC}. Take care and stay healthy!"


def new_state():
    return {"stage": "start", "ctx": {}, "messages": [_say(GREETING)], "trace": []}


def _say(content, **extra):
    return {"role": "assistant", "content": content, **extra}


def _pretty_name(name):
    name = re.sub(r"^(dr|doctor)\.?\s*", "", name.strip(), flags=re.I)
    return "Dr. " + name.title()


def _doc(ctx):
    return data.doctor_by_id(ctx["doctor"])


_REJECT_RE = re.compile(
    r"(\bnone\b|not available|unavailable|can'?t make|cannot make|doesn'?t work|don'?t work|do not work|"
    r"no (suitable |free )?(time|slot)s?\b|another (doctor|one)|different doctor|other doctor|someone else)", re.I)


def _is_cancel(t):
    t = t.strip().lower()
    return bool(re.fullmatch(r"(no|nope|nah)[.! ]*", t) or
                re.match(r"^(cancel|stop|never ?mind|not now|no thanks?|no thank you|forget it|i don'?t want)", t))


# ------------------------------------------------------------------ public entry point

def handle(state, text):
    """Run one turn. If the AI model is down this raises llm.LLMUnavailable and leaves `state` untouched."""
    if state["stage"] == "ended":
        return
    work = copy.deepcopy(state)
    agents.TRACE.clear()
    replies = []
    if _EMERGENCY_RE.search(text):
        replies.append(_say(EMERGENCY))
    replies += _step(work, text.strip())
    work["messages"].append({"role": "user", "content": text.strip()})
    work["messages"].extend(replies)
    work["trace"] = work.get("trace", [])[-30:] + [{"user": text.strip(), "agents": list(agents.TRACE)}]
    state.clear()
    state.update(work)


def _step(s, t):
    stage = s["stage"]
    if stage == "ended":  # the chat is over; the page locks the input box
        return []
    if stage == "start":
        return _on_request(s, t)
    if _is_cancel(t) and stage != "ask_continue":
        return _thanks(s)
    return {
        "need_concern": _on_concern,
        "ask_continue": _on_consent,
        "pick_doctor": _on_pick_doctor,
        "pick_slot": _on_slot,
        "intake": _on_intake,
    }[stage](s, t)


def _thanks(s):
    s["stage"] = "ended"
    return [_say(THANKS)]


# ------------------------------------------------------------------ stage: start

def _on_request(s, t):
    ctx = s["ctx"]
    r = agents.doctor_finder(t)
    if r["concern"]:
        ctx["symptoms"] = r["concern"]
    if r["doctor_name"]:
        doc = agents.match_doctor(r["doctor_name"])
        if doc:
            return _choose(s, doc)
        sorry = f"Sorry, we don't have **{_pretty_name(r['doctor_name'])}** at {CLINIC}."
        if r["specialisation"] or r["concern"]:
            spec = r["specialisation"] or agents.triage(r["concern"])["specialisation"]
            return _suggest(s, spec, sorry)
        s["stage"] = "need_concern"
        return [_say(sorry + " To suggest the right doctor from our team, could you tell me what's troubling you?")]
    if r["specialisation"]:
        return _suggest(s, r["specialisation"])
    return [_say("I can book you with one of our doctors. Which doctor would you like to see, "
                 "or what's the health concern?")]


# ------------------------------------------------------------------ stage: need_concern

def _on_concern(s, t):
    tri = agents.triage(t)
    s["ctx"]["symptoms"] = tri["symptoms"]
    return _suggest(s, tri["specialisation"], "Thanks for sharing that.")


def _suggest(s, spec, prefix=""):
    docs = data.doctors_for(spec)
    s["ctx"]["candidates"] = [d["id"] for d in docs]
    s["stage"] = "ask_continue"
    intro = (prefix + " " if prefix else "") + f"For this, a **{spec}** would be the right fit. "
    intro += "Here are the doctors we have:" if len(docs) > 1 else "Here is the doctor we have:"
    q = ("Would you like to continue with one of them?" if len(docs) > 1
         else f"Would you like to continue with {docs[0]['name']}?")
    return [_say(intro, cards=[d["id"] for d in docs]), _say(q)]


# ------------------------------------------------------------------ stage: ask_continue / pick_doctor

def _find_named(t, candidates):
    low = t.lower()
    for d in candidates:
        for part in re.sub(r"^dr\.?\s*", "", d["name"].lower()).split():
            if len(part) >= 3 and re.search(rf"\b{re.escape(part)}\b", low):
                return d
    return None


def _on_consent(s, t):
    cands = [data.doctor_by_id(i) for i in s["ctx"]["candidates"]]
    c = agents.consent(t, [d["name"] for d in cands])
    if c["answer"] == "no":
        return _thanks(s)
    named = _find_named(t, cands) or agents.match_doctor(c["doctor_name"], cands)
    if named:
        return _choose(s, named)
    if c["answer"] == "yes":
        if len(cands) == 1:
            return _choose(s, cands[0])
        s["stage"] = "pick_doctor"
        return [_say("Great! Which doctor would you like: " + " or ".join(f"**{d['name']}**" for d in cands) + "?")]
    return [_say("Sorry, I didn't catch that. Would you like to book with one of these doctors? (yes / no)")]


def _on_pick_doctor(s, t):
    cands = [data.doctor_by_id(i) for i in s["ctx"]["candidates"]]
    low = t.lower()
    pick = _find_named(t, cands)
    if not pick:
        if re.search(r"\b(first|1st)\b", low):
            pick = cands[0]
        elif re.search(r"\b(second|2nd)\b", low) and len(cands) > 1:
            pick = cands[1]
        elif re.search(r"experienc|senior|older|best", low):
            pick = max(cands, key=lambda d: d["experience"])
        elif re.search(r"cheap|lower|less|afford|budget|junior|younger", low):
            pick = min(cands, key=lambda d: d["fee"])
    if pick:
        return _choose(s, pick)
    if agents.is_no(t):
        return _thanks(s)
    return [_say("Which one would you like? You can say a name, or something like \"the more experienced one\".")]


# ------------------------------------------------------------------ doctor chosen -> pick slot

def _availability_lines(doc):
    avail = sch.upcoming_availability(doc)
    return "\n".join(f"- **{sch.fmt_date(d)}**: {sch.times_text(times)}" for d, times in avail), bool(avail)


def _choose(s, doc):
    ctx = s["ctx"]
    ctx["doctor"] = doc["id"]
    ctx.pop("date", None)
    ctx.pop("time", None)
    ctx.pop("pending_cands", None)
    lines, any_free = _availability_lines(doc)
    head = f"**{doc['name']}**, {doc['specialisation']}, {doc['experience']} years of experience, fee Rs {doc['fee']}."
    if not any_free:
        s["stage"] = "start"
        return [_say(head + f" Unfortunately there are no free slots in the next {sch.BOOKING_DAYS} days. "
                     "Would you like to try another doctor? Tell me who or what the concern is.")]
    s["stage"] = "pick_slot"
    return [_say(head + "\n\nThey are available at these times:\n" + lines +
                 "\n\nWhich date and time would you like?")]


# ------------------------------------------------------------------ stage: pick_slot

def _on_slot(s, t):
    ctx, doc = s["ctx"], _doc(s["ctx"])
    now = sch.now_ist()
    today = now.date()

    new_day = sch.parse_date(t, today)
    cands = sch.parse_time_candidates(t)
    if not new_day and not cands and _REJECT_RE.search(t):
        return _offer_other_doctor(s)
    if not new_day and not cands:
        ai = agents.scheduler(t, doc["name"], today)
        new_day = date.fromisoformat(ai["date"]) if ai["date"] else None
        if ai["time"]:
            cands = [(int(ai["time"][:2]), int(ai["time"][3:]))]
    period = sch.parse_period(t)

    if new_day:
        ctx["date"] = new_day.isoformat()
    if cands:
        ctx["pending_cands"] = cands
    if not ctx.get("date"):
        if cands:
            return [_say("Got the time. Which date would you like?")]
        lines, _ = _availability_lines(doc)
        return [_say("I didn't catch a date or time. Here is when " + doc["name"] + " is free:\n" + lines +
                     "\n\nFor example: \"tomorrow at 11 am\" or \"Thursday 5 pm\".")]

    day = date.fromisoformat(ctx["date"])
    if day < today:
        ctx.pop("date")
        return [_say("That date has already passed. Which upcoming date would you like?")]
    if day > today + timedelta(days=sch.BOOKING_DAYS):
        ctx.pop("date")
        return [_say(f"I can only book up to {sch.BOOKING_DAYS} days ahead. Please pick a date before "
                     f"{sch.fmt_date(today + timedelta(days=sch.BOOKING_DAYS + 1))}.")]

    slots = sch.free_slots(doc, day, now)
    if not slots:
        ctx.pop("date")
        lines, _ = _availability_lines(doc)
        return [_say(f"{doc['name']} has no free slots on {sch.fmt_date(day)}. Free days:\n" + lines)]

    wanted = ctx.get("pending_cands", [])
    hits = [f"{h:02d}:{m:02d}" for h, m in wanted if f"{h:02d}:{m:02d}" in slots]
    if hits:
        ctx["time"] = hits[0]
        ctx.pop("pending_cands", None)
        return _start_intake(s)
    if wanted:
        ctx.pop("pending_cands", None)
        return [_say(f"That time isn't free on {sch.fmt_date(day)}. Free times that day: {sch.times_text(slots, 12)}. "
                     "Which one works?")]
    shown = [x for x in slots if sch.in_period(x, period)] or slots
    return [_say(f"On {sch.fmt_date(day)}, {doc['name']} is free at: {sch.times_text(shown, 12)}. "
                 "What time would you like?")]


def _offer_other_doctor(s):
    """The patient can't make any of this doctor's times: suggest another doctor of the same kind."""
    ctx, doc = s["ctx"], _doc(s["ctx"])
    tried = ctx.setdefault("tried", [])
    if doc["id"] not in tried:
        tried.append(doc["id"])
    others = [d for d in data.doctors_for(doc["specialisation"]) if d["id"] not in tried]
    if not others:
        s["stage"] = "ended"
        return [_say(f"I'm sorry, we don't have any other {doc['specialisation']} with times that could work "
                     "this week. Please check again later."), _say(THANKS)]
    ctx["candidates"] = [d["id"] for d in others]
    for k in ("doctor", "date", "time", "pending_cands"):
        ctx.pop(k, None)
    s["stage"] = "ask_continue"
    q = (f"Would you like to continue with {others[0]['name']}?" if len(others) == 1
         else "Would you like to continue with one of them?")
    return [_say(f"No problem. Here is another {doc['specialisation']} who may have times that suit you:",
                 cards=[d["id"] for d in others]), _say(q)]


# ------------------------------------------------------------------ stage: intake

def _missing(ctx):
    return [f for f in ("name", "age", "symptoms") if not ctx.get(f)]


def _start_intake(s):
    ctx, doc = s["ctx"], _doc(s["ctx"])
    s["stage"] = "intake"
    day = date.fromisoformat(ctx["date"])
    missing = _missing(ctx)
    ask = {"name": "your **name**", "age": "your **age**", "symptoms": "a short description of your **symptoms**"}
    parts = [ask[m] for m in missing]
    need = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    return [_say(f"{sch.fmt_date(day)} at {sch.fmt_time(ctx['time'])} with {doc['name']} works. "
                 f"To complete the booking, please tell me {need}.")]


def _on_intake(s, t):
    ctx = s["ctx"]
    missing = _missing(ctx)
    got = agents.intake(t, missing)
    for k in missing:
        if got.get(k):
            ctx[k] = got[k]
    missing = _missing(ctx)
    if missing:
        q = {"name": "What's your name?", "age": "What's your age?",
             "symptoms": "Could you briefly describe your symptoms?"}[missing[0]]
        return [_say("Thanks. " + q)]
    return _finalise(s)


def _finalise(s):
    ctx, doc = s["ctx"], _doc(s["ctx"])
    try:
        appt_id = db.add_appointment(doc["id"], ctx["name"], ctx["age"], ctx["symptoms"], ctx["date"], ctx["time"])
    except db.SlotTaken:
        s["stage"] = "pick_slot"
        ctx.pop("time", None)
        return [_say("Sorry, that slot was just taken by someone else. Please pick another time.")]
    day = date.fromisoformat(ctx["date"])
    booking = {
        "id": appt_id, "doctor_name": doc["name"], "specialisation": doc["specialisation"],
        "date_text": day.strftime("%A, %d %B %Y"), "time_text": sch.fmt_time(ctx["time"]),
        "fee": doc["fee"], "patient_name": ctx["name"], "patient_age": ctx["age"], "symptoms": ctx["symptoms"],
    }
    title = f"Appointment with {doc['name']} ({doc['specialisation']})"
    details = f"{CLINIC} booking #{appt_id}. Fee: Rs {doc['fee']}. Patient: {ctx['name']}."
    booking["calendar_url"] = sch.calendar_link(title, ctx["date"], ctx["time"], details)
    booking["ics"] = sch.ics_file(title, ctx["date"], ctx["time"], details, uid=str(appt_id))
    text = agents.confirmation(booking)
    s["stage"] = "ended"
    return [_say(text, booking=booking), _say(f"Thank you for choosing {CLINIC}. Take care and stay healthy!")]
