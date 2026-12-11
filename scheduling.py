"""Dates, times and free slots. Plain Python, no AI: this part must be exact."""
import re
from datetime import datetime, timedelta, timezone, date

import data
import db

IST = timezone(timedelta(hours=5, minutes=30))
BOOKING_DAYS = 7          # how far ahead patients can book
MIN_LEAD_MINUTES = 30     # can't book a slot starting in less than this
SLOT_MINUTES = 30

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
_WD_NAMES = {
    "monday": 0, "mon": 0, "tuesday": 1, "tues": 1, "tue": 1, "wednesday": 2, "wed": 2,
    "thursday": 3, "thurs": 3, "thur": 3, "thu": 3, "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5, "sunday": 6, "sun": 6,
}
_MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_MON_RE = "(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"


def now_ist():
    return datetime.now(IST)


def fmt_date(d):
    return d.strftime("%a %d %b")


def fmt_time(hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime(2000, 1, 1, h, m).strftime("%I:%M %p").lstrip("0")


# ---------- reading dates and times out of free text ----------

_HI_TOKENS = {"कल": 1, "आज": 0, "परसों": 2, "परसो": 2}
_HI_WEEKDAYS = {"सोमवार": 0, "मंगलवार": 1, "बुधवार": 2, "गुरुवार": 3, "बृहस्पतिवार": 3, "शुक्रवार": 4, "शनिवार": 5, "रविवार": 6}
_HINGLISH_WD = {"somvar": 0, "mangalvar": 1, "budhvar": 2, "guruvar": 3, "brihaspativar": 3, "shukravar": 4,
                "shanivar": 5, "ravivar": 6}


def parse_date(text, today):
    t = text.lower()
    # Hindi (Devanagari) and Hinglish words: kal / aaj / parso, and Hindi weekday names
    deva = re.findall(r"[\u0900-\u097F]+", t)
    for tok in deva:
        if tok in _HI_TOKENS:
            return today + timedelta(days=_HI_TOKENS[tok])
    for tok in deva:
        if tok in _HI_WEEKDAYS:
            return today + timedelta(days=(_HI_WEEKDAYS[tok] - today.weekday()) % 7)
    if re.search(r"\bparso\b", t):
        return today + timedelta(days=2)
    if re.search(r"\bkal\b", t):          # "kal" means tomorrow when booking
        return today + timedelta(days=1)
    if re.search(r"\baaj\b", t):
        return today
    m = re.search(r"\b(" + "|".join(_HINGLISH_WD) + r")\b", t)
    if m:
        return today + timedelta(days=(_HINGLISH_WD[m.group(1)] - today.weekday()) % 7)
    if "day after" in t:
        return today + timedelta(days=2)
    if re.search(r"\b(tomorrow|tmrw|tmr)\b", t):
        return today + timedelta(days=1)
    if re.search(r"\b(today|tonight)\b", t):
        return today
    m = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:of\s+)?{_MON_RE}\b(?:\s*,?\s*(\d{{4}}))?", t)
    if m:
        return _safe_date(int(m.group(3) or today.year), _MONTHS[m.group(2)], int(m.group(1)))
    m = re.search(rf"\b{_MON_RE}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:\s*,?\s*(\d{{4}}))?", t)
    if m:
        return _safe_date(int(m.group(3) or today.year), _MONTHS[m.group(1)], int(m.group(2)))
    m = re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b", t)
    if m:
        year = int(m.group(3)) if m.group(3) else today.year
        if year < 100:
            year += 2000
        return _safe_date(year, int(m.group(2)), int(m.group(1)))
    m = re.search(r"\b(next\s+)?(" + "|".join(sorted(_WD_NAMES, key=len, reverse=True)) + r")\b", t)
    if m:
        target = _WD_NAMES[m.group(2)]
        ahead = (target - today.weekday()) % 7
        if ahead == 0 and m.group(1):
            ahead = 7
        return today + timedelta(days=ahead)
    return None


def _safe_date(y, mo, d):
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def parse_time_candidates(text):
    """Return possible (hour, minute) readings, e.g. 'at 5' -> 5:00 or 17:00."""
    t = text.lower()
    if re.search(r"\bnoon\b", t):
        return [(12, 0)]
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)", t)
    if m:
        h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)[0]
        if not (1 <= h <= 12) or mi > 59:
            return []
        if ap == "p" and h != 12:
            h += 12
        if ap == "a" and h == 12:
            h = 0
        return [(h, mi)]
    m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", t)
    if m:
        return [(int(m.group(1)), int(m.group(2)))]
    m = (re.search(r"\bat\s+(\d{1,2})\b", t) or re.search(r"\b(\d{1,2})\s*baje\b", t)
         or re.search(r"(\d{1,2})\s*बजे", t) or re.fullmatch(r"\s*(\d{1,2})\s*", t))
    if m:
        h = int(m.group(1))
        if 1 <= h <= 11:
            return [(h, 0), (h + 12, 0)]
        if h == 12 or 13 <= h <= 23:
            return [(h, 0)]
    return []


def parse_period(text):
    t = text.lower()
    if "morning" in t or re.search(r"\bsubah\b", t) or "सुबह" in t:
        return "morning"
    if "afternoon" in t or re.search(r"\bdopahar\b", t) or "दोपहर" in t:
        return "afternoon"
    if ("evening" in t or "tonight" in t or re.search(r"\b(shaam|sham|raat)\b", t)
            or "शाम" in t or "रात" in t):
        return "evening"
    return None


def in_period(hhmm, period):
    h = int(hhmm.split(":")[0])
    return {"morning": h < 12, "afternoon": 12 <= h < 17, "evening": h >= 17}.get(period, True)


# ---------- free slots ----------

def free_slots(doctor, day, now=None):
    """Free HH:MM times for one doctor on one date."""
    now = now or now_ist()
    if day < now.date() or day > now.date() + timedelta(days=BOOKING_DAYS):
        return []
    taken = db.booked_slots(doctor["id"])
    out = []
    for hhmm in doctor["weekly"].get(WEEKDAYS[day.weekday()], []):
        h, m = map(int, hhmm.split(":"))
        start = datetime(day.year, day.month, day.day, h, m, tzinfo=IST)
        if start < now + timedelta(minutes=MIN_LEAD_MINUTES):
            continue
        if (day.isoformat(), hhmm) in taken:
            continue
        out.append(hhmm)
    return out


def upcoming_availability(doctor, now=None, max_days=4):
    """[(date, [times])] for the next days with at least one free slot."""
    now = now or now_ist()
    out = []
    for i in range(BOOKING_DAYS + 1):
        day = now.date() + timedelta(days=i)
        slots = free_slots(doctor, day, now)
        if slots:
            out.append((day, slots))
        if len(out) >= max_days:
            break
    return out


def times_text(times, limit=6, lang="en"):
    import i18n
    shown = ", ".join(fmt_time(t) for t in times[:limit])
    return shown + (" " + i18n.tr(lang, "more", n=len(times) - limit) if len(times) > limit else "")


# ---------- calendar ----------

def _utc(day_iso, hhmm):
    y, mo, d = map(int, day_iso.split("-"))
    h, m = map(int, hhmm.split(":"))
    return datetime(y, mo, d, h, m, tzinfo=IST).astimezone(timezone.utc)


def calendar_link(title, day_iso, hhmm, details=""):
    from urllib.parse import quote
    start = _utc(day_iso, hhmm)
    end = start + timedelta(minutes=SLOT_MINUTES)
    f = "%Y%m%dT%H%M%SZ"
    return ("https://calendar.google.com/calendar/render?action=TEMPLATE"
            f"&text={quote(title)}&dates={start.strftime(f)}/{end.strftime(f)}&details={quote(details)}")


def ics_file(title, day_iso, hhmm, details="", uid="appointment"):
    start = _utc(day_iso, hhmm)
    end = start + timedelta(minutes=SLOT_MINUTES)
    f = "%Y%m%dT%H%M%SZ"
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//CareSlot//Demo//EN", "BEGIN:VEVENT",
        f"UID:{uid}@careslot.demo", f"DTSTAMP:{datetime.now(timezone.utc).strftime(f)}",
        f"DTSTART:{start.strftime(f)}", f"DTEND:{end.strftime(f)}",
        f"SUMMARY:{title}", f"DESCRIPTION:{details}", "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(lines).encode("utf-8")
