"""All patient-facing text in three languages: English (en), Hinglish (hinglish: Hindi in English letters),
and Hindi (hi: Devanagari). Doctor names and times stay as they are; everything else is translated."""
import re

LANGS = {"en": "English", "hinglish": "Hinglish", "hi": "हिन्दी"}
LANG_BUTTONS = ["English", "Hinglish", "हिन्दी"]

SPEC_LABELS = {
    "hi": {
        "General Physician": "जनरल फिजिशियन", "Cardiologist": "हृदय रोग विशेषज्ञ",
        "Dermatologist": "त्वचा रोग विशेषज्ञ", "Pediatrician": "बाल रोग विशेषज्ञ",
        "Orthopedist": "हड्डी रोग विशेषज्ञ", "ENT Specialist": "ENT विशेषज्ञ",
    },
    "hinglish": {
        "General Physician": "General Physician", "Cardiologist": "Heart specialist (Cardiologist)",
        "Dermatologist": "Skin specialist (Dermatologist)", "Pediatrician": "Bachon ke doctor (Pediatrician)",
        "Orthopedist": "Haddi ke doctor (Orthopedist)", "ENT Specialist": "ENT specialist",
    },
}

_HI_DAYS = ["सोम", "मंगल", "बुध", "गुरु", "शुक्र", "शनि", "रवि"]
_HI_MONTHS = ["जन", "फ़र", "मार्च", "अप्रैल", "मई", "जून", "जुल", "अग", "सित", "अक्टू", "नव", "दिस"]


def spec_label(lang, spec):
    return SPEC_LABELS.get(lang, {}).get(spec, spec)


def date_label(d, lang):
    """'Mon 14 Dec' (English and Hinglish) or 'सोम 14 दिस' (Hindi)."""
    if lang == "hi":
        return f"{_HI_DAYS[d.weekday()]} {d.day} {_HI_MONTHS[d.month - 1]}"
    return d.strftime("%a %d %b")


def date_long(d, lang):
    if lang == "hi":
        return date_label(d, lang) + f" {d.year}"
    return d.strftime("%A, %d %B %Y")


# ---------------------------------------------------------------- choosing / guessing the language

_LANG_WORDS = {
    "hinglish": {"hinglish", "roman", "romanhindi"},
    "hi": {"hindi", "हिंदी", "हिन्दी", "hin"},
    "en": {"english", "angrezi", "इंग्लिश", "अंग्रेज़ी", "अंग्रेजी", "eng"},
}
_HINGLISH_MARKERS = {"mujhe", "mera", "meri", "hai", "hain", "mein", "main", "nahi", "nahin", "haan", "kya", "kal", "aaj",
                     "bukhar", "dard", "chahiye", "karna", "karni", "doctor se", "se milna", "baje", "aur", "ko", "ka", "ki",
                     "ke", "hoon", "tha", "thi", "theek", "thik", "bhi", "kaise", "kab", "abhi", "bacha", "bachcha"}


def parse_language(text):
    """If the (short) message is just a choice of language, return en / hinglish / hi, else None."""
    tokens = re.findall(r"[A-Za-zऀ-ॿ]+|\d", text.lower())
    if not tokens or len(tokens) > 4:
        return None
    if tokens == ["1"]:
        return "en"
    if tokens == ["2"]:
        return "hinglish"
    if tokens == ["3"]:
        return "hi"
    for lang in ("hinglish", "hi", "en"):  # check hinglish before hindi
        if any(tok in _LANG_WORDS[lang] for tok in tokens):
            return lang
    return None


def infer_language(text):
    """Best guess from how someone writes (used when they skip the language question)."""
    if re.search(r"[ऀ-ॿ]", text):
        return "hi"
    words = set(re.findall(r"[a-z]+", text.lower()))
    return "hinglish" if len(words & _HINGLISH_MARKERS) >= 2 else "en"


# ---------------------------------------------------------------- the texts

T = {
    "greet_lang": {
        "*": ("Hi! Welcome to CareSlot. Which language are you comfortable in?\n\n"
              "नमस्ते! CareSlot में आपका स्वागत है। आप किस भाषा में बात करना चाहेंगे?\n\n"
              "Namaste! Aap kis bhasha mein baat karna chahenge?"),
    },
    "greet": {
        "en": "Great, we'll continue in English. Tell me which doctor you'd like to see, or what's troubling you, and I'll help you book an appointment.",
        "hinglish": "Theek hai, hum Hinglish mein baat karenge. Bataiye aap kis doctor se milna chahte hain, ya aapko kya takleef hai. Appointment hum book kar denge.",
        "hi": "ठीक है, हम हिन्दी में बात करेंगे। बताइए, आप किस डॉक्टर से मिलना चाहते हैं, या आपको क्या तकलीफ़ है? अपॉइंटमेंट हम बुक कर देंगे।",
    },
    "emergency": {
        "en": "**If this is an emergency, please call 112 or go to the nearest hospital right away.** I can only book routine appointments.",
        "hinglish": "**Agar yeh emergency hai, toh turant 112 par call karein ya sabse paas ke hospital jayein.** Main sirf routine appointments book kar sakta hoon.",
        "hi": "**अगर यह आपातकाल है, तो तुरंत 112 पर कॉल करें या नज़दीकी अस्पताल जाएँ।** मैं सिर्फ़ सामान्य अपॉइंटमेंट बुक कर सकता हूँ।",
    },
    "thanks": {
        "en": "Thank you for visiting CareSlot. Take care and stay healthy!",
        "hinglish": "CareSlot aane ke liye shukriya. Apna khayal rakhiye aur swasth rahiye!",
        "hi": "CareSlot आने के लिए धन्यवाद। अपना ध्यान रखिए और स्वस्थ रहिए!",
    },
    "thanks_booked": {
        "en": "Thank you for choosing CareSlot. Take care and stay healthy!",
        "hinglish": "CareSlot chunne ke liye shukriya. Apna khayal rakhiye aur swasth rahiye!",
        "hi": "CareSlot चुनने के लिए धन्यवाद। अपना ध्यान रखिए और स्वस्थ रहिए!",
    },
    "ask_request": {
        "en": "I can book you with one of our doctors. Which doctor would you like to see, or what's the health concern?",
        "hinglish": "Main aapko hamare doctors mein se kisi ke saath book kar sakta hoon. Aap kis doctor se milna chahte hain, ya health problem kya hai?",
        "hi": "मैं आपको हमारे किसी डॉक्टर के साथ बुक कर सकता हूँ। आप किस डॉक्टर से मिलना चाहते हैं, या स्वास्थ्य संबंधी समस्या क्या है?",
    },
    "sorry_doctor": {
        "en": "Sorry, we don't have **{name}** at CareSlot.",
        "hinglish": "Maaf kijiye, hamare paas **{name}** nahi hain.",
        "hi": "क्षमा करें, हमारे यहाँ **{name}** नहीं हैं।",
    },
    "ask_concern": {
        "en": " To suggest the right doctor from our team, could you tell me what's troubling you?",
        "hinglish": " Sahi doctor suggest karne ke liye, kya aap bata sakte hain ki aapko kya takleef hai?",
        "hi": " सही डॉक्टर सुझाने के लिए, क्या आप बता सकते हैं कि आपको क्या तकलीफ़ है?",
    },
    "thanks_sharing": {
        "en": "Thanks for sharing that.",
        "hinglish": "Yeh batane ke liye shukriya.",
        "hi": "यह बताने के लिए धन्यवाद।",
    },
    "suggest_many": {
        "en": "For this, a **{spec}** would be the right fit. Here are the doctors we have:",
        "hinglish": "Iske liye **{spec}** sahi rahenge. Yeh hamare doctors hain:",
        "hi": "इसके लिए **{spec}** सही रहेंगे। यह हमारे डॉक्टर हैं:",
    },
    "suggest_one": {
        "en": "For this, a **{spec}** would be the right fit. Here is the doctor we have:",
        "hinglish": "Iske liye **{spec}** sahi rahenge. Yeh hamare doctor hain:",
        "hi": "इसके लिए **{spec}** सही रहेंगे। यह हमारे डॉक्टर हैं:",
    },
    "continue_many": {
        "en": "Would you like to continue with one of them?",
        "hinglish": "Kya aap inmein se kisi ke saath aage badhna chahenge?",
        "hi": "क्या आप इनमें से किसी के साथ आगे बढ़ना चाहेंगे?",
    },
    "continue_one": {
        "en": "Would you like to continue with {name}?",
        "hinglish": "Kya aap {name} ke saath aage badhna chahenge?",
        "hi": "क्या आप {name} के साथ आगे बढ़ना चाहेंगे?",
    },
    "consent_unclear": {
        "en": "Sorry, I didn't catch that. Would you like to book with one of these doctors? (yes / no)",
        "hinglish": "Maaf kijiye, main samajh nahi paya. Kya aap in doctors mein se kisi ke saath book karna chahenge? (haan / nahi)",
        "hi": "क्षमा करें, मैं समझ नहीं पाया। क्या आप इन डॉक्टरों में से किसी के साथ बुक करना चाहेंगे? (हाँ / नहीं)",
    },
    "which_doctor": {
        "en": "Great! Which doctor would you like: {names}?",
        "hinglish": "Badhiya! Aap kaun se doctor ke saath book karna chahenge: {names}?",
        "hi": "बढ़िया! आप किस डॉक्टर के साथ बुक करना चाहेंगे: {names}?",
    },
    "pick_hint": {
        "en": "Which one would you like? You can say a name, or something like \"the more experienced one\".",
        "hinglish": "Kaun sa doctor chahiye? Aap naam bata sakte hain, ya jaise \"jinka experience zyada hai\".",
        "hi": "कौन सा डॉक्टर चाहिए? आप नाम बता सकते हैं, या जैसे \"जिनका अनुभव ज़्यादा है\"।",
    },
    "doc_head": {
        "en": "**{name}**, {spec}, {exp} years of experience, fee Rs {fee}.",
        "hinglish": "**{name}**, {spec}, {exp} saal ka experience, fees Rs {fee}.",
        "hi": "**{name}**, {spec}, {exp} साल का अनुभव, फ़ीस Rs {fee}।",
    },
    "no_free_week": {
        "en": " Unfortunately there are no free slots in the next {days} days. Would you like to try another doctor? Tell me who or what the concern is.",
        "hinglish": " Afsos, agle {days} dinon mein koi free slot nahi hai. Kya aap dusre doctor ko try karna chahenge? Bataiye kaun ya kya problem hai.",
        "hi": " खेद है, अगले {days} दिनों में कोई खाली समय नहीं है। क्या आप दूसरे डॉक्टर को आज़माना चाहेंगे? बताइए कौन या क्या समस्या है।",
    },
    "avail": {
        "en": "\n\nThey are available at these times:\n{lines}\n\nWhich date and time would you like?",
        "hinglish": "\n\nYeh unke available timings hain:\n{lines}\n\nAapko kaun si date aur time chahiye?",
        "hi": "\n\nयह उनका उपलब्ध समय है:\n{lines}\n\nआपको कौन सी तारीख़ और समय चाहिए?",
    },
    "time_got_need_date": {
        "en": "Got the time. Which date would you like?",
        "hinglish": "Time note kar liya. Aapko kaun si date chahiye?",
        "hi": "समय नोट कर लिया। आपको कौन सी तारीख़ चाहिए?",
    },
    "slot_unclear": {
        "en": "I didn't catch a date or time. Here is when {name} is free:\n{lines}\n\nFor example: \"tomorrow at 11 am\" or \"Thursday 5 pm\".",
        "hinglish": "Mujhe date ya time samajh nahi aaya. {name} in samay par free hain:\n{lines}\n\nJaise: \"kal subah 11 baje\" ya \"Thursday shaam 5 baje\".",
        "hi": "मुझे तारीख़ या समय समझ नहीं आया। {name} इन समयों पर खाली हैं:\n{lines}\n\nजैसे: \"कल सुबह 11 बजे\" या \"गुरुवार शाम 5 बजे\"।",
    },
    "date_passed": {
        "en": "That date has already passed. Which upcoming date would you like?",
        "hinglish": "Woh date nikal chuki hai. Aapko aane wali kaun si date chahiye?",
        "hi": "वह तारीख़ बीत चुकी है। आपको आने वाली कौन सी तारीख़ चाहिए?",
    },
    "too_far": {
        "en": "I can only book up to {days} days ahead. Please pick a date before {date}.",
        "hinglish": "Main sirf {days} din aage tak book kar sakta hoon. Kripya {date} se pehle ki date chuniye.",
        "hi": "मैं सिर्फ़ {days} दिन आगे तक बुक कर सकता हूँ। कृपया {date} से पहले की तारीख़ चुनिए।",
    },
    "no_free_day": {
        "en": "{name} has no free slots on {date}. Free days:\n{lines}",
        "hinglish": "{name} ke paas {date} ko koi free slot nahi hai. Free din:\n{lines}",
        "hi": "{name} के पास {date} को कोई खाली समय नहीं है। खाली दिन:\n{lines}",
    },
    "time_not_free": {
        "en": "That time isn't free on {date}. Free times that day: {times}. Which one works?",
        "hinglish": "Woh time {date} ko free nahi hai. Us din ke free time: {times}. Kaun sa theek rahega?",
        "hi": "वह समय {date} को खाली नहीं है। उस दिन के खाली समय: {times}। कौन सा ठीक रहेगा?",
    },
    "free_times": {
        "en": "On {date}, {name} is free at: {times}. What time would you like?",
        "hinglish": "{date} ko {name} in samay par free hain: {times}. Aapko kaun sa time chahiye?",
        "hi": "{date} को {name} इन समयों पर खाली हैं: {times}। आपको कौन सा समय चाहिए?",
    },
    "need_name": {"en": "your **name**", "hinglish": "aapka **naam**", "hi": "आपका **नाम**"},
    "need_age": {"en": "your **age**", "hinglish": "aapki **age**", "hi": "आपकी **उम्र**"},
    "need_symptoms": {"en": "a short description of your **symptoms**", "hinglish": "aapke **symptoms** ka chhota sa description",
                      "hi": "आपके **लक्षणों** का संक्षिप्त विवरण"},
    "and": {"en": " and ", "hinglish": " aur ", "hi": " और "},
    "slot_works": {
        "en": "{date} at {time} with {name} works. To complete the booking, please tell me {need}.",
        "hinglish": "{date} ko {time} par {name} ke saath ho jayega. Booking poori karne ke liye kripya bataiye: {need}.",
        "hi": "{date} को {time} बजे {name} के साथ हो जाएगा। बुकिंग पूरी करने के लिए कृपया बताइए: {need}।",
    },
    "q_name": {"en": "What's your name?", "hinglish": "Aapka naam kya hai?", "hi": "आपका नाम क्या है?"},
    "q_age": {"en": "What's your age?", "hinglish": "Aapki age kya hai?", "hi": "आपकी उम्र क्या है?"},
    "q_symptoms": {"en": "Could you briefly describe your symptoms?", "hinglish": "Kya aap apne symptoms thoda bata sakte hain?",
                   "hi": "क्या आप अपने लक्षण संक्षेप में बता सकते हैं?"},
    "thanks_short": {"en": "Thanks. ", "hinglish": "Shukriya. ", "hi": "धन्यवाद। "},
    "slot_taken": {
        "en": "Sorry, that slot was just taken by someone else. Please pick another time.",
        "hinglish": "Maaf kijiye, woh slot abhi kisi aur ne le liya. Kripya dusra time chuniye.",
        "hi": "क्षमा करें, वह समय अभी किसी और ने ले लिया। कृपया दूसरा समय चुनिए।",
    },
    "no_other": {
        "en": "I'm sorry, we don't have any other {spec} with times that could work this week. Please check again later.",
        "hinglish": "Maaf kijiye, is hafte hamare paas koi aur {spec} nahi hain jinke time aapke liye kaam karein. Kripya baad mein dobara dekhiye.",
        "hi": "क्षमा करें, इस हफ़्ते हमारे पास कोई और {spec} नहीं हैं जिनका समय आपके लिए ठीक हो। कृपया बाद में फिर देखिए।",
    },
    "other_intro": {
        "en": "No problem. Here is another {spec} who may have times that suit you:",
        "hinglish": "Koi baat nahi. Yeh ek aur {spec} hain jinke time aapke liye theek ho sakte hain:",
        "hi": "कोई बात नहीं। यह एक और {spec} हैं जिनका समय आपके लिए ठीक हो सकता है:",
    },
    "confirm_fallback": {
        "en": "Your appointment with {doctor} is confirmed for {date} at {time}. We look forward to seeing you, {patient}.",
        "hinglish": "{doctor} ke saath aapki appointment {date} ko {time} par confirm ho gayi hai. {patient}, hum aapka intezaar karenge.",
        "hi": "{doctor} के साथ आपकी अपॉइंटमेंट {date} को {time} बजे पक्की हो गई है। {patient}, हम आपका इंतज़ार करेंगे।",
    },
    # ---- page text
    "page_caption": {
        "en": "Demo with fictional doctors and mock data. Not for medical advice.",
        "hinglish": "Demo: kaalpanik doctors aur mock data. Medical salah ke liye nahi.",
        "hi": "डेमो: काल्पनिक डॉक्टर और नकली डेटा। चिकित्सा सलाह के लिए नहीं।",
    },
    "placeholder": {"en": "Type your message...", "hinglish": "Apna message likhiye...", "hi": "अपना संदेश लिखिए..."},
    "placeholder_lang": {"*": "Type a language / भाषा लिखें / Bhasha likhiye..."},
    "new_chat": {"en": "➕ New chat", "hinglish": "➕ Nayi chat", "hi": "➕ नई चैट"},
    "ended_info": {
        "en": "This chat has ended. Start a new chat to book another appointment.",
        "hinglish": "Yeh chat khatam ho gayi. Dusri appointment ke liye nayi chat shuru kijiye.",
        "hi": "यह चैट समाप्त हो गई। दूसरी अपॉइंटमेंट के लिए नई चैट शुरू कीजिए।",
    },
    "start_new": {"en": "Start a new chat", "hinglish": "Nayi chat shuru karein", "hi": "नई चैट शुरू करें"},
    "limit_msg": {
        "en": "This demo chat has reached its message limit. Start a new chat to continue.",
        "hinglish": "Is demo chat ki message limit poori ho gayi. Aage badhne ke liye nayi chat shuru kijiye.",
        "hi": "इस डेमो चैट की संदेश सीमा पूरी हो गई। आगे बढ़ने के लिए नई चैट शुरू कीजिए।",
    },
    "err_hosted": {"en": "The AI model isn't reachable right now. Please try again in a moment.",
                   "hinglish": "AI model abhi available nahi hai. Kripya thodi der baad try kijiye.",
                   "hi": "AI मॉडल अभी उपलब्ध नहीं है। कृपया थोड़ी देर बाद कोशिश कीजिए।"},
    "err_local": {"en": "The AI model isn't reachable right now. Open the Ollama app (or run `ollama serve`) and try again.",
                  "hinglish": "AI model abhi available nahi hai. Ollama app kholiye (ya `ollama serve` chalaiye) aur dobara try kijiye.",
                  "hi": "AI मॉडल अभी उपलब्ध नहीं है। Ollama ऐप खोलिए (या `ollama serve` चलाइए) और फिर कोशिश कीजिए।"},
    "exp_line": {"en": "{n} years of experience", "hinglish": "{n} saal ka experience", "hi": "{n} साल का अनुभव"},
    "exp_short": {"en": "{n} yrs experience", "hinglish": "{n} saal experience", "hi": "{n} साल अनुभव"},
    "per_visit": {"en": "per visit", "hinglish": "per visit", "hi": "प्रति विज़िट"},
    "panel_title": {"en": "Your booking", "hinglish": "Aapki booking", "hi": "आपकी बुकिंग"},
    "st_waiting": {"en": "Waiting", "hinglish": "Intezaar", "hi": "प्रतीक्षा"},
    "st_progress": {"en": "In progress", "hinglish": "Chal rahi hai", "hi": "जारी है"},
    "st_confirmed": {"en": "✓ Confirmed · #{id}", "hinglish": "✓ Confirm · #{id}", "hi": "✓ पक्की · #{id}"},
    "no_doctor": {"en": "No doctor selected yet", "hinglish": "Abhi koi doctor select nahi hua", "hi": "अभी कोई डॉक्टर नहीं चुना गया"},
    "no_when": {"en": "Date and time not chosen", "hinglish": "Date aur time abhi nahi chune", "hi": "तारीख़ और समय अभी नहीं चुना"},
    "time_not_chosen": {"en": "time not chosen", "hinglish": "time nahi chuna", "hi": "समय नहीं चुना"},
    "row_patient": {"en": "Patient", "hinglish": "Patient", "hi": "मरीज़"},
    "row_symptoms": {"en": "Symptoms", "hinglish": "Symptoms", "hi": "लक्षण"},
    "row_fee": {"en": "Fee", "hinglish": "Fees", "hi": "फ़ीस"},
    "not_given": {"en": "Not given yet", "hinglish": "Abhi nahi bataya", "hi": "अभी नहीं बताया"},
    "pay_clinic": {"en": "Rs {fee}, pay at the clinic", "hinglish": "Rs {fee}, clinic mein pay karein", "hi": "Rs {fee}, क्लिनिक में भुगतान करें"},
    "btn_calendar": {"en": "📅 Add to Google Calendar", "hinglish": "📅 Google Calendar mein add karein", "hi": "📅 Google Calendar में जोड़ें"},
    "btn_ics": {"en": "⬇ Download .ics", "hinglish": "⬇ .ics download karein", "hi": "⬇ .ics डाउनलोड करें"},
    "more": {"en": "(+{n} more)", "hinglish": "(+{n} aur)", "hi": "(+{n} और)"},
}


def tr(lang, key, **kw):
    entry = T[key]
    text = entry.get(lang) or entry.get("*") or entry["en"]
    return text.format(**kw) if kw else text
