"""The agents. Each one has ONE job, its own instructions, and returns a small, checked result.

    Doctor Finder  - who/what does the patient want?        (first message)
    Triage         - which specialisation fits the concern? (when we don't have the doctor)
    Consent        - did they say yes or no?                 (after we suggest doctors)
    Scheduler      - which date and time do they mean?       (falls back on this after plain code)
    Intake         - name, age and symptoms                  (before booking)
    Confirmation   - writes the confirmation message         (after booking)

The AI reads messy human language. Plain code (scheduling.py, db.py) does the exact parts:
free slots, double-booking checks, dates. Every agent's output is validated before it is used.
"""
import difflib
import re
from datetime import date

import data
import llm

TRACE = []  # (agent, input, output) for the optional ?dev=1 view


def _log(agent, inp, out):
    TRACE.append({"agent": agent, "input": inp, "output": out})


SPEC_LIST = ", ".join(data.SPECIALISATIONS)


# ---------------------------------------------------------------- helpers (no AI)

def _has_word(text, word):
    if word.isascii():
        return re.search(rf"\b{re.escape(word)}", text) is not None
    return word in text          # Devanagari: \b doesn't work next to combining marks


def keyword_specialisation(text):
    t = text.lower()
    best, best_hits = None, 0
    for spec, words in data.SPEC_KEYWORDS.items():
        hits = sum(1 for w in words if _has_word(t, w))
        if spec == "General Physician":
            hits *= 0.5  # general symptoms lose to a more specific match
        if hits > best_hits:
            best, best_hits = spec, hits
    return best


def match_doctor(name, candidates=None):
    """Fuzzy-match a typed doctor name against our roster. Returns a doctor dict or None."""
    if not name:
        return None
    pool = candidates if candidates is not None else data.DOCTORS
    q = re.sub(r"\b(dr|doctor)\.?\b", "", name.lower()).strip()
    if len(q) < 3:
        return None
    best, best_score = None, 0.0
    for d in pool:
        full = re.sub(r"\b(dr|doctor)\.?\b", "", d["name"].lower()).strip()
        parts = [full] + full.split()
        score = max(difflib.SequenceMatcher(None, q, p).ratio() for p in parts)
        if score > best_score:
            best, best_score = d, score
    return best if best_score >= 0.78 else None


def _clean_spec(value):
    if not isinstance(value, str):
        return None
    for s in data.SPECIALISATIONS:
        if value.strip().lower() == s.lower():
            return s
    return None


def _clean_str(value):
    return value.strip() if isinstance(value, str) and value.strip().lower() not in ("", "null", "none", "n/a") else None


_NOT_NAME_WORDS = {"mujhe", "mera", "meri", "mere", "hai", "hain", "hoon", "hu", "mein", "se", "ko", "ka", "ki", "ke", "aur",
                   "मुझे", "मेरा", "मेरी", "है", "हैं", "हूँ", "हूं", "में", "से", "को", "का", "की", "के", "और",
                   "i", "im", "i'm", "am", "have", "has", "had", "feel", "feeling", "since", "and", "the", "my", "with",
                   "for", "is", "are", "was", "very", "so", "all", "time", "from", "sick", "pain", "ache", "tired",
                   "dizzy", "cough", "coughing", "fever", "cold", "itching", "itchy", "rash", "headache", "vomiting",
                   "problem", "symptoms", "days", "day", "week", "weeks"}
for _words in data.SPEC_KEYWORDS.values():
    for _w in _words:
        _NOT_NAME_WORDS.update(_w.lower().split())


def valid_name(value):
    """A name is 1-4 plain words and nothing that sounds like a symptom or a sentence."""
    if not value:
        return None
    value = value.strip()
    words = value.split()
    if not (1 <= len(words) <= 4) or not re.fullmatch(r"[A-Za-z\u0900-\u097F][A-Za-z\u0900-\u097F .'-]*", value):
        return None
    if any(w.lower().strip(".,'") in _NOT_NAME_WORDS for w in words):
        return None
    return value

# ---------------------------------------------------------------- agents

def doctor_finder(text):
    """-> {"doctor_name": str|None, "specialisation": str|None, "concern": str|None}"""
    system = (
        "You are the Doctor Finder agent of a clinic booking assistant. "
        "The patient may write in English, Hindi (Devanagari) or Hinglish (Hindi in English letters); "
        "always answer with English specialisation names and an English concern. "
        "Read the patient's message and extract:\n"
        '- "doctor_name": the name of a specific doctor they want to see, or null\n'
        f'- "specialisation": one of [{SPEC_LIST}] if they ask for that kind of doctor or describe a '
        "problem that clearly needs one, otherwise null\n"
        '- "concern": their health problem in a few words, or null\n'
        'Reply with JSON only: {"doctor_name": ..., "specialisation": ..., "concern": ...}'
    )
    out = llm.chat_json(system, text)
    res = {
        "doctor_name": _clean_str(out.get("doctor_name")),
        "specialisation": _clean_spec(out.get("specialisation")),
        "concern": _clean_str(out.get("concern")),
    }
    if not res["specialisation"] and not res["doctor_name"]:
        res["specialisation"] = keyword_specialisation(text)
    if not res["doctor_name"]:
        m = re.search(r"\b(?:dr\.?|doctor)\s+([a-z]+(?:\s+[a-z]+)?)", text, re.I)
        if m:
            res["doctor_name"] = m.group(1)
    _log("Doctor Finder", text, res)
    return res


def triage(text):
    """-> {"specialisation": str, "symptoms": str|None}. Always returns a specialisation."""
    system = (
        "You are the Triage agent of a clinic booking assistant. The patient describes a health concern, in English, "
        "Hindi (Devanagari) or Hinglish (Hindi in English letters). "
        f"Pick the single best specialisation from [{SPEC_LIST}]. Use General Physician if unsure. "
        "Also summarise their symptoms in English in under 12 words. You do not diagnose.\n"
        'Reply with JSON only: {"specialisation": ..., "symptoms": ...}'
    )
    out = llm.chat_json(system, text)
    spec = _clean_spec(out.get("specialisation")) or keyword_specialisation(text) or "General Physician"
    res = {"specialisation": spec, "symptoms": _clean_str(out.get("symptoms")) or text.strip()[:120]}
    _log("Triage", text, res)
    return res


_YES = r"^(y|yes|yeah|yep|yup|sure|ok|okay|please|sounds good|go ahead|definitely|of course|fine|alright)\b"
_NO = r"^(n|no|nope|nah|not now|no thanks|no thank you|never ?mind|cancel|stop|i('| a)m good|maybe later)\b"
_YES_HI = {"haan", "haa", "han", "ha", "ji", "jee", "theek", "thik", "bilkul", "zaroor", "zarur", "sahi", "karo",
           "हाँ", "हां", "हा", "जी", "ठीक", "बिल्कुल", "ज़रूर", "जरूर", "सही", "करो"}
_NO_HI = {"nahi", "nahin", "nai", "mat", "rehne", "rahne", "नहीं", "नही", "नहि", "मत", "रहने"}


def _first_token(text):
    m = re.findall(r"[A-Za-z\u0900-\u097F]+", text.lower())
    return m[0] if m else ""


def is_no(text):
    t = text.strip().lower()
    return bool(re.match(_NO, t)) or _first_token(t) in _NO_HI


def is_yes(text):
    t = text.strip().lower()
    return bool(re.match(_YES, t)) or _first_token(t) in _YES_HI


def consent(text, doctor_names):
    """-> {"answer": "yes"|"no"|"unclear", "doctor_name": str|None}"""
    t = text.strip().lower()
    res = None
    if is_no(t):
        res = {"answer": "no", "doctor_name": None}
    elif is_yes(t):
        res = {"answer": "yes", "doctor_name": None}
    if res is None:
        system = (
            "You are the Consent agent of a clinic booking assistant. The patient may reply in English, Hindi or Hinglish. "
            "We suggested these doctors: "
            f"{', '.join(doctor_names)}. Decide if the patient's reply means yes (they want to book), "
            "no (they don't), or unclear. If they name one of the doctors, include the name.\n"
            'Reply with JSON only: {"answer": "yes" | "no" | "unclear", "doctor_name": ... or null}'
        )
        out = llm.chat_json(system, text)
        ans = out.get("answer") if out.get("answer") in ("yes", "no", "unclear") else "unclear"
        res = {"answer": ans, "doctor_name": _clean_str(out.get("doctor_name"))}
    _log("Consent", text, res)
    return res


def scheduler(text, doctor_name, today: date):
    """AI fallback for dates/times that the plain parser couldn't read.
    -> {"date": "YYYY-MM-DD"|None, "time": "HH:MM"|None}"""
    system = (
        "You are the Scheduler agent of a clinic booking assistant. "
        f"Today is {today.isoformat()} ({today.strftime('%A')}). The patient is choosing a time with {doctor_name}. "
        "Extract the date and time they want. Use 24-hour HH:MM.\n"
        'Reply with JSON only: {"date": "YYYY-MM-DD" or null, "time": "HH:MM" or null}'
    )
    out = llm.chat_json(system, text)
    d, t = out.get("date"), out.get("time")
    res = {
        "date": d if isinstance(d, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) else None,
        "time": t if isinstance(t, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t) else None,
    }
    _log("Scheduler (AI fallback)", text, res)
    return res


def intake(text, asking):
    """Pull name / age / symptoms out of a reply. `asking` = fields we still need.
    -> {"name": str|None, "age": int|None, "symptoms": str|None}"""
    system = (
        "You are the Intake agent of a clinic booking assistant. The reply may be in English, Hindi (Devanagari) or "
        "Hinglish (Hindi in English letters). Extract from it: "
        '"name" (the patient\'s name), "age" (a number in years), "symptoms" (their symptoms as a short English phrase). '
        f"We are currently asking for: {', '.join(asking)}. Use null for anything not given.\n"
        'Reply with JSON only: {"name": ..., "age": ..., "symptoms": ...}'
    )
    out = llm.chat_json(system, text)
    age = out.get("age")
    try:
        age = int(age) if age is not None else None
    except (TypeError, ValueError):
        age = None
    res = {"name": valid_name(_clean_str(out.get("name"))), "age": age, "symptoms": _clean_str(out.get("symptoms"))}

    # Plain-code safety net for common phrasings, in case the model missed them.
    if not res["name"] and "name" in asking:
        m = re.search(r"(?:my name is|i am|i'm|this is|name:?|mera naam|meraa naam|naam|मेरा नाम|नाम)\s+"
                      r"([A-Za-z\u0900-\u097F][A-Za-z\u0900-\u097F .'-]{1,40}?)"
                      r"(?:\s+hai\b|\s+है|[,.।]|\s+and\b|\s+aur\b|\s+और|\s+\d|$)", text, re.I)
        if m:
            res["name"] = valid_name(m.group(1).strip().title())
    if not res["symptoms"] and "symptoms" in asking:
        m = re.search(r"(?:लक्षण|symptoms?|lakshan)\s*:\s*(.+)$", text, re.I | re.S)
        if m:
            res["symptoms"] = m.group(1).strip()[:200]
    if res["age"] is None and "age" in asking:
        m = re.search(r"\b(\d{1,3})\s*(?:years?|yrs?|yo|y/o|saal|sal)\b|(\d{1,3})\s*(?:साल|वर्ष)|"
                      r"(?:\bage\s*(?:is|:)?|\bumar|\bumr|उम्र|उमर)\s*(?:hai\s*|है\s*)?(\d{1,3})", text, re.I)
        if m:
            res["age"] = int(m.group(1) or m.group(2) or m.group(3))
        else:
            nums = re.findall(r"\b\d{1,3}\b", text)
            if len(nums) == 1:  # "I am 22", "22 yrs", just "22"
                res["age"] = int(nums[0])

    # Plain-code safety net for a single, simple reply.
    if len(asking) == 1:
        field = asking[0]
        if field == "age" and not (res["age"] and 0 < res["age"] < 120):
            m = re.search(r"\b(\d{1,3})\b", text)
            res["age"] = int(m.group(1)) if m else None
        elif field == "name" and not res["name"]:
            n = re.sub(r"^(my name is|i am|i'm|this is|it's|its|name is|mera naam|मेरा नाम)\s+", "", text.strip(), flags=re.I)
            n = re.sub(r"\s+(hai|है)$", "", n, flags=re.I)
            res["name"] = valid_name(n.title())
        elif field == "symptoms" and not res["symptoms"]:
            res["symptoms"] = text.strip()[:200] or None
    if res["age"] is not None and not (0 < res["age"] < 120):
        res["age"] = None
    if not res["name"] and "name" in asking and not res["symptoms"] and res["age"] is None:
        res["name"] = valid_name(text.strip().title())  # a short bare reply like "Asha Rao"
    if not res["symptoms"] and "symptoms" in asking and not res["name"] and len(text.split()) >= 3:
        res["symptoms"] = text.strip()[:200]
    _log("Intake", text, res)
    return res


def confirmation(booking, lang="en"):
    """Writes a short, warm confirmation in the patient's language. The facts come from `booking`;
    the AI only phrases them. If the AI misses a fact, a fixed translated template is used instead."""
    import i18n
    language = {"en": "English", "hinglish": "Hinglish (Hindi written in English letters)", "hi": "Hindi (Devanagari script)"}[lang]
    system = (
        "You are the Confirmation agent of a clinic booking assistant. Write a warm confirmation of 2 short "
        f"sentences for the patient, in {language}. Use EXACTLY the doctor name, date and time given. "
        "Do not add any other facts, addresses, phone numbers or medical advice. No emojis. "
        "No greeting line, no sign-off, no signature."
    )
    user = (f"Patient: {booking['patient_name']}. Doctor: {booking['doctor_name']} "
            f"({booking['specialisation']}). Date: {booking['date_text']}. Time: {booking['time_text']}.")
    try:
        text = llm.chat_text(system, user)
    except llm.LLMUnavailable:
        text = ""
    text = "\n".join(l for l in text.splitlines()
                     if not re.match(r"\s*(best regards|regards|sincerely|warm regards|thanks|thank you)\b", l, re.I)
                     and "confirmation agent" not in l.lower()).strip()
    if not text or booking["doctor_name"] not in text or booking["time_text"] not in text:
        text = i18n.tr(lang, "confirm_fallback", doctor=booking["doctor_name"], date=booking["date_text"],
                       time=booking["time_text"], patient=booking["patient_name"])
    _log("Confirmation", user, {"text": text})
    return text
