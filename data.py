"""Mock data: fictional doctors only. Nothing here is a real person."""

CLINIC = "CareSlot"


def _slots(start, end, step=30):
    """_slots('10:00','12:00') -> ['10:00','10:30','11:00','11:30']"""
    sh, sm = map(int, start.split(":"))
    eh, em = map(int, end.split(":"))
    cur, stop, out = sh * 60 + sm, eh * 60 + em, []
    while cur < stop:
        out.append(f"{cur // 60:02d}:{cur % 60:02d}")
        cur += step
    return out


DOCTORS = [
    # General Physician: one senior (mornings), one junior (evenings + Saturday)
    {"id": "gp-iyer", "name": "Dr. Meera Iyer", "specialisation": "General Physician",
     "experience": 14, "fee": 600,
     "weekly": {"Mon": _slots("10:00", "13:00"), "Tue": _slots("10:00", "13:00"),
                "Wed": _slots("10:00", "13:00"), "Fri": _slots("10:00", "12:00")}},
    {"id": "gp-malhotra", "name": "Dr. Rohan Malhotra", "specialisation": "General Physician",
     "experience": 5, "fee": 400,
     "weekly": {"Mon": _slots("16:00", "20:00"), "Thu": _slots("16:00", "20:00"),
                "Sat": _slots("10:00", "14:00")}},
    # Cardiologist
    {"id": "cardio-kulkarni", "name": "Dr. Arvind Kulkarni", "specialisation": "Cardiologist",
     "experience": 22, "fee": 1500,
     "weekly": {"Tue": _slots("11:00", "14:00"), "Thu": _slots("11:00", "14:00")}},
    {"id": "cardio-qureshi", "name": "Dr. Sana Qureshi", "specialisation": "Cardiologist",
     "experience": 8, "fee": 900,
     "weekly": {"Mon": _slots("15:00", "18:00"), "Wed": _slots("15:00", "18:00"),
                "Fri": _slots("15:00", "18:00")}},
    # Dermatologist
    {"id": "derm-bhatia", "name": "Dr. Neha Bhatia", "specialisation": "Dermatologist",
     "experience": 11, "fee": 800,
     "weekly": {"Mon": _slots("17:00", "19:30"), "Tue": _slots("17:00", "19:30"),
                "Wed": _slots("17:00", "19:30"), "Thu": _slots("17:00", "19:30")}},
    {"id": "derm-sethi", "name": "Dr. Karan Sethi", "specialisation": "Dermatologist",
     "experience": 4, "fee": 500,
     "weekly": {"Wed": _slots("09:00", "12:00"), "Sat": _slots("09:00", "12:00")}},
    # Pediatrician
    {"id": "peds-nambiar", "name": "Dr. Priya Nambiar", "specialisation": "Pediatrician",
     "experience": 16, "fee": 700,
     "weekly": {d: _slots("09:00", "11:00") for d in ["Mon", "Tue", "Wed", "Thu", "Fri"]}},
    {"id": "peds-sheikh", "name": "Dr. Imran Sheikh", "specialisation": "Pediatrician",
     "experience": 6, "fee": 500,
     "weekly": {"Tue": _slots("17:00", "20:00"), "Thu": _slots("17:00", "20:00"),
                "Sat": _slots("17:00", "20:00")}},
    # Orthopedist (one doctor)
    {"id": "ortho-deshmukh", "name": "Dr. Vikram Deshmukh", "specialisation": "Orthopedist",
     "experience": 19, "fee": 1200,
     "weekly": {"Mon": _slots("12:00", "15:00"), "Thu": _slots("12:00", "15:00"),
                "Sat": _slots("10:00", "12:00")}},
    # ENT (one doctor)
    {"id": "ent-menon", "name": "Dr. Tara Menon", "specialisation": "ENT Specialist",
     "experience": 9, "fee": 800,
     "weekly": {"Tue": _slots("14:00", "17:00"), "Fri": _slots("14:00", "17:00")}},
]

SPECIALISATIONS = []
for _d in DOCTORS:
    if _d["specialisation"] not in SPECIALISATIONS:
        SPECIALISATIONS.append(_d["specialisation"])

# Used in the agent prompts, and as a keyword fallback if the AI model returns nothing useful.
SPEC_KEYWORDS = {
    "General Physician": ["fever", "cold", "cough", "flu", "headache", "stomach", "vomit", "nausea",
                          "tired", "fatigue", "weakness", "body ache", "infection", "diarrhea", "checkup",
                          "bukhar", "khansi", "zukam", "sardard", "sar dard", "pet dard", "ulti", "kamzori", "thakan",
                          "बुखार", "खांसी", "खाँसी", "जुकाम", "सिरदर्द", "सर दर्द", "पेट दर्द", "उल्टी", "कमज़ोरी", "कमजोरी", "थकान"],
    "Cardiologist": ["heart", "chest", "palpitation", "blood pressure", "bp", "cholesterol", "cardio",
                     "dil", "seene", "dhadkan", "दिल", "सीने", "धड़कन", "छाती"],
    "Dermatologist": ["skin", "rash", "acne", "pimple", "itch", "hair", "eczema", "allergy", "dandruff",
                      "tvacha", "khujli", "daane", "chehre", "त्वचा", "खुजली", "दाने", "चेहरे", "एलर्जी", "बाल झड़"],
    "Pediatrician": ["child", "kid", "baby", "infant", "toddler", "son", "daughter", "newborn",
                     "bachcha", "bachche", "bacha", "bacche", "beta", "beti", "बच्चा", "बच्चे", "बेटा", "बेटी", "शिशु"],
    "Orthopedist": ["bone", "knee", "back pain", "joint", "fracture", "shoulder", "sprain", "spine", "neck pain",
                    "ghutna", "ghutne", "kamar", "haddi", "jodon", "कमर", "हड्डी", "घुटने", "घुटना", "जोड़", "कंधे", "गर्दन"],
    "ENT Specialist": ["ear", "nose", "throat", "sinus", "tonsil", "hearing", "sore throat", "snoring",
                       "kaan", "naak", "gala", "कान", "नाक", "गला", "गले"],
}


def doctor_by_id(doctor_id):
    return next((d for d in DOCTORS if d["id"] == doctor_id), None)


def doctors_for(specialisation):
    return [d for d in DOCTORS if d["specialisation"] == specialisation]
