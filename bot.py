"""The conversation: a small state machine that decides WHICH agent runs at each step.

stages:  language -> start -> (need_concern) -> ask_continue -> (pick_doctor) -> pick_slot -> intake -> ended
Every call to handle() takes the patient's message and appends the bot's replies to state["messages"].
All the bot's own sentences live in i18n.py (English, Hinglish, Hindi).
"""
import copy
import re
from datetime import date, timedelta

import agents
import data
import db
import i18n
import scheduling as sch
from data import CLINIC

_EMERGENCY_RE = re.compile(
    r"(can'?t breathe|cannot breathe|difficulty breathing|trouble breathing|severe chest pain|unconscious|"
    r"heavy bleeding|suicid|overdose|seizure|stroke|saans nahi|saans lene mein|behosh|बेहोश|सांस नहीं|सांस लेने में)", re.I)
_REJECT_RE = re.compile(
    r"(\bnone\b|not available|unavailable|can'?t make|cannot make|doesn'?t work|don'?t work|do not work|"
    r"no (suitable |free )?(time|slot)s?\b|another (doctor|one)|different doctor|other doctor|someone else|"
    r"koi (bhi )?(time|samay|slot)? ?nahi|time nahi|dusra doctor|doosra doctor|dusre doctor|doosre doctor|"
    r"कोई (भी )?(समय |टाइम )?नहीं|समय नहीं|दूसरा डॉक्टर|दूसरे डॉक्टर)", re.I)


def new_state():
    return {"stage": "language", "lang": None, "ctx": {}, "trace": [],
            "messages": [_say(i18n.tr("en", "greet_lang"))]}


def _say(content, **extra):
    return {"role": "assistant", "content": content, **extra}


def _t(s, key, **kw):
    return i18n.tr(s["lang"] or "en", key, **kw)


def _spec(s, spec):
    return i18n.spec_label(s["lang"] or "en", spec)


def _date(s, d):
    return i18n.date_label(d, s["lang"] or "en")


def _pretty_name(name):
    name = re.sub(r"^(dr|doctor)\.?\s*", "", name.strip(), flags=re.I)
    return "Dr. " + name.title()


def _doc(ctx):
    return data.doctor_by_id(ctx["doctor"])


def _is_cancel(t):
    t = t.strip().lower()
    return bool(re.fullmatch(r"(no|nope|nah|nahi|nahin|नहीं|नही)[.!। ]*", t) or
                re.match(r"^(cancel|stop|never ?mind|not now|no thanks?|no thank you|forget it|i don'?t want|"
                         r"rehne do|rahne do|nahi chahiye|रहने दो|नहीं चाहिए)", t))


# ------------------------------------------------------------------ public entry point

def handle(state, text):
    """Run one turn. If the AI model is down this raises llm.LLMUnavailable and leaves `state` untouched."""
    if state["stage"] == "ended":
        return
    work = copy.deepcopy(state)
    agents.TRACE.clear()
    replies = []
    if _EMERGENCY_RE.search(text):
        replies.append(_say(_t(work, "emergency")))
    replies += _step(work, text.strip())
    work["messages"].append({"role": "user", "content": text.strip()})
    work["messages"].extend(replies)
    work["trace"] = work.get("trace", [])[-30:] + [{"user": text.strip(), "agents": list(agents.TRACE)}]
    state.clear()
    state.update(work)


def _step(s, t):
    stage = s["stage"]
    if stage == "ended":
        return []
    if stage == "language":
        chosen = i18n.parse_language(t)
        if chosen:
            s["lang"], s["stage"] = chosen, "start"
            return [_say(_t(s, "greet"))]
        # they skipped the question and just asked for something: guess the language and carry on
        s["lang"], s["stage"] = i18n.infer_language(t), "start"
        return _on_request(s, t)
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
    return [_say(_t(s, "thanks"))]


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
        sorry = _t(s, "sorry_doctor", name=_pretty_name(r["doctor_name"]))
        if r["specialisation"] or r["concern"]:
            spec = r["specialisation"] or agents.triage(r["concern"])["specialisation"]
            return _suggest(s, spec, sorry)
        s["stage"] = "need_concern"
        return [_say(sorry + _t(s, "ask_concern"))]
    if r["specialisation"]:
        return _suggest(s, r["specialisation"])
    return [_say(_t(s, "ask_request"))]


# ------------------------------------------------------------------ stage: need_concern

def _on_concern(s, t):
    tri = agents.triage(t)
    s["ctx"]["symptoms"] = tri["symptoms"]
    return _suggest(s, tri["specialisation"], _t(s, "thanks_sharing"))


def _suggest(s, spec, prefix=""):
    docs = data.doctors_for(spec)
    s["ctx"]["candidates"] = [d["id"] for d in docs]
    s["stage"] = "ask_continue"
    intro = (prefix + " " if prefix else "") + _t(s, "suggest_many" if len(docs) > 1 else "suggest_one", spec=_spec(s, spec))
    q = _t(s, "continue_many") if len(docs) > 1 else _t(s, "continue_one", name=docs[0]["name"])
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
        return [_say(_t(s, "which_doctor", names=" / ".join(f"**{d['name']}**" for d in cands)))]
    return [_say(_t(s, "consent_unclear"))]


def _on_pick_doctor(s, t):
    cands = [data.doctor_by_id(i) for i in s["ctx"]["candidates"]]
    low = t.lower()
    pick = _find_named(t, cands)
    if not pick:
        if re.search(r"\b(first|1st|pehla|pehle)\b|पहला|पहले", low):
            pick = cands[0]
        elif re.search(r"\b(second|2nd|doosra|dusra|doosre|dusre)\b|दूसरा|दूसरे", low) and len(cands) > 1:
            pick = cands[1]
        elif re.search(r"experienc|senior|older|best|anubhav|zyada experience|अनुभव|ज़्यादा|ज्यादा|सीनियर", low):
            pick = max(cands, key=lambda d: d["experience"])
        elif re.search(r"cheap|lower|less|afford|budget|junior|younger|sasta|kam fee|सस्ता|कम", low):
            pick = min(cands, key=lambda d: d["fee"])
    if pick:
        return _choose(s, pick)
    if agents.is_no(t):
        return _thanks(s)
    return [_say(_t(s, "pick_hint"))]


# ------------------------------------------------------------------ doctor chosen -> pick slot

def _availability_lines(s, doc):
    lang = s["lang"] or "en"
    avail = sch.upcoming_availability(doc)
    lines = "\n".join(f"- **{_date(s, d)}**: {sch.times_text(times, lang=lang)}" for d, times in avail)
    return lines, bool(avail)


def _choose(s, doc):
    ctx = s["ctx"]
    ctx["doctor"] = doc["id"]
    for k in ("date", "time", "pending_cands"):
        ctx.pop(k, None)
    lines, any_free = _availability_lines(s, doc)
    head = _t(s, "doc_head", name=doc["name"], spec=_spec(s, doc["specialisation"]), exp=doc["experience"], fee=doc["fee"])
    if not any_free:
        s["stage"] = "start"
        return [_say(head + _t(s, "no_free_week", days=sch.BOOKING_DAYS))]
    s["stage"] = "pick_slot"
    return [_say(head + _t(s, "avail", lines=lines))]


# ------------------------------------------------------------------ stage: pick_slot

def _on_slot(s, t):
    ctx, doc = s["ctx"], _doc(s["ctx"])
    now = sch.now_ist()
    today = now.date()
    lang = s["lang"] or "en"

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
            return [_say(_t(s, "time_got_need_date"))]
        lines, _ = _availability_lines(s, doc)
        return [_say(_t(s, "slot_unclear", name=doc["name"], lines=lines))]

    day = date.fromisoformat(ctx["date"])
    if day < today:
        ctx.pop("date")
        return [_say(_t(s, "date_passed"))]
    if day > today + timedelta(days=sch.BOOKING_DAYS):
        ctx.pop("date")
        return [_say(_t(s, "too_far", days=sch.BOOKING_DAYS, date=_date(s, today + timedelta(days=sch.BOOKING_DAYS + 1))))]

    slots = sch.free_slots(doc, day, now)
    if not slots:
        ctx.pop("date")
        lines, _ = _availability_lines(s, doc)
        return [_say(_t(s, "no_free_day", name=doc["name"], date=_date(s, day), lines=lines))]

    wanted = ctx.get("pending_cands", [])
    hits = [f"{h:02d}:{m:02d}" for h, m in wanted if f"{h:02d}:{m:02d}" in slots]
    if hits:
        ctx["time"] = hits[0]
        ctx.pop("pending_cands", None)
        return _start_intake(s)
    if wanted:
        ctx.pop("pending_cands", None)
        return [_say(_t(s, "time_not_free", date=_date(s, day), times=sch.times_text(slots, 12, lang)))]
    shown = [x for x in slots if sch.in_period(x, period)] or slots
    return [_say(_t(s, "free_times", date=_date(s, day), name=doc["name"], times=sch.times_text(shown, 12, lang)))]


def _offer_other_doctor(s):
    """The patient can't make any of this doctor's times: suggest another doctor of the same kind."""
    ctx, doc = s["ctx"], _doc(s["ctx"])
    tried = ctx.setdefault("tried", [])
    if doc["id"] not in tried:
        tried.append(doc["id"])
    others = [d for d in data.doctors_for(doc["specialisation"]) if d["id"] not in tried]
    spec = _spec(s, doc["specialisation"])
    if not others:
        s["stage"] = "ended"
        return [_say(_t(s, "no_other", spec=spec)), _say(_t(s, "thanks"))]
    ctx["candidates"] = [d["id"] for d in others]
    for k in ("doctor", "date", "time", "pending_cands"):
        ctx.pop(k, None)
    s["stage"] = "ask_continue"
    q = _t(s, "continue_one", name=others[0]["name"]) if len(others) == 1 else _t(s, "continue_many")
    return [_say(_t(s, "other_intro", spec=spec), cards=[d["id"] for d in others]), _say(q)]


# ------------------------------------------------------------------ stage: intake

def _missing(ctx):
    return [f for f in ("name", "age", "symptoms") if not ctx.get(f)]


def _start_intake(s):
    ctx, doc = s["ctx"], _doc(s["ctx"])
    s["stage"] = "intake"
    day = date.fromisoformat(ctx["date"])
    parts = [_t(s, "need_" + m) for m in _missing(ctx)]
    need = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + _t(s, "and") + parts[-1]
    return [_say(_t(s, "slot_works", date=_date(s, day), time=sch.fmt_time(ctx["time"]), name=doc["name"], need=need))]


def _on_intake(s, t):
    ctx = s["ctx"]
    missing = _missing(ctx)
    got = agents.intake(t, missing)
    for k in missing:
        if got.get(k):
            ctx[k] = got[k]
    missing = _missing(ctx)
    if missing:
        return [_say(_t(s, "thanks_short") + _t(s, "q_" + missing[0]))]
    return _finalise(s)


def _finalise(s):
    ctx, doc = s["ctx"], _doc(s["ctx"])
    lang = s["lang"] or "en"
    try:
        appt_id = db.add_appointment(doc["id"], ctx["name"], ctx["age"], ctx["symptoms"], ctx["date"], ctx["time"])
    except db.SlotTaken:
        s["stage"] = "pick_slot"
        ctx.pop("time", None)
        return [_say(_t(s, "slot_taken"))]
    day = date.fromisoformat(ctx["date"])
    booking = {
        "id": appt_id, "doctor_name": doc["name"], "specialisation": doc["specialisation"],
        "date_text": i18n.date_long(day, lang), "time_text": sch.fmt_time(ctx["time"]),
        "fee": doc["fee"], "patient_name": ctx["name"], "patient_age": ctx["age"], "symptoms": ctx["symptoms"],
    }
    title = f"Appointment with {doc['name']} ({doc['specialisation']})"
    details = f"{CLINIC} booking #{appt_id}. Fee: Rs {doc['fee']}. Patient: {ctx['name']}."
    booking["calendar_url"] = sch.calendar_link(title, ctx["date"], ctx["time"], details)
    booking["ics"] = sch.ics_file(title, ctx["date"], ctx["time"], details, uid=str(appt_id))
    text = agents.confirmation(booking, lang)
    s["stage"] = "ended"
    return [_say(text, booking=booking), _say(_t(s, "thanks_booked"))]
