# CareSlot: doctor appointment chatbot

A chatbot that books doctor appointments, built as a personal learning project. All doctors and data are fictional.

![CareSlot: chat on the left, live booking summary on the right](docs/booking-demo.png)

## What it does
- Asks the patient's language first: **English, Hinglish or Hindi**, and answers in it throughout. Patients can also type in any of the three (Hindi words for dates, times, yes/no and symptoms are understood).
- Patient chats in plain English: names a doctor or describes a problem.
- If we don't have that doctor, the bot asks about the concern and suggests our doctors for it.
- If the patient agrees, it asks for a date and time, checks the doctor's free slots, collects name, age and symptoms, books it, and sends a confirmation with an "Add to Google Calendar" button and a downloadable `.ics` file.
- If none of a doctor's times suit the patient, it offers another doctor of the same kind. If there is no other, it apologises and ends the chat.
- If the patient says no, it says thank you and the chat ends.
- A separate **Doctor dashboard** page shows each doctor's upcoming and past bookings with patient details and symptoms.

## How it works (multi-agent)
Each agent has one job and its own instructions. The AI reads messy language; plain Python does the exact parts (slots, double-booking, dates).

| Agent | Job |
|---|---|
| Doctor Finder | Which doctor or kind of doctor does the patient want? |
| Triage | Which specialisation fits the concern? |
| Consent | Did the patient say yes or no? |
| Scheduler | Reads the date and time (plain parser first, AI as backup) |
| Intake | Name, age and symptoms |
| Confirmation | Writes the confirmation message |

`bot.py` is the conversation flow that decides which agent runs next.

## Run it
```
pip install -r requirements.txt
ollama pull llama3.2
streamlit run Chatbot.py
```
Add `?dev=1` to the URL to see each agent's output in the sidebar.

## Hosted demo (no Ollama needed)
The app switches to Groq's free API (Llama 3.1 8B) when a `GROQ_API_KEY` secret is set, for example on Streamlit Community Cloud:
- Main file path: `Chatbot.py`, Python 3.12
- Secret: `GROQ_API_KEY = "your-key"` (never commit it)
- Hosted bookings live in a temporary SQLite file, so they reset when the app restarts.
- Hosted mode limits each chat to 40 messages and hides the developer view.

## Files
`i18n.py` all patient-facing text in three languages · `data.py` mock doctors and slots · `db.py` bookings (SQLite) · `scheduling.py` dates, free slots, calendar links · `llm.py` talks to the model · `agents.py` the agents · `bot.py` conversation flow · `Chatbot.py` chat page · `pages/` doctor dashboard · `tests/` offline tests

## Limits
- Demo only: no real clinic, no real SMS or email, no medical advice. For emergencies the bot tells the user to call 112.
- Calendar: the patient adds the event with one click. Automatic sync would need Google sign-in (OAuth), which is not set up here.
- The doctor page has no login.
