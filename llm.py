"""The only file that talks to the AI model.

Two ways to run, chosen automatically:
  - on your laptop: Llama 3.2 through Ollama (default)
  - hosted: Llama through Groq's free API, used when a GROQ_API_KEY environment variable / secret exists
"""
import json
import os
import re

MODEL = os.environ.get("CHAT_MODEL", "llama3.2")


def _find_groq_key():
    """Environment variable first, then Streamlit's secrets (Streamlit Cloud: App settings > Secrets)."""
    key = os.environ.get("GROQ_API_KEY")
    if key:
        return key.strip()
    try:
        import streamlit as st
        key = st.secrets.get("GROQ_API_KEY")
        return str(key).strip() if key else None
    except Exception:  # no secrets file, e.g. running on a laptop
        return None


GROQ_KEY = _find_groq_key()
GROQ_MODEL = os.environ.get("GROQ_MODEL")  # optional override; otherwise picked automatically (see _groq_model)
_PREFERRED = ["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "openai/gpt-oss-20b", "openai/gpt-oss-120b"]
_SKIP = ("whisper", "tts", "guard", "orpheus", "playai", "embed", "compound", "distil")
_picked = {}
USING_GROQ = bool(GROQ_KEY)


class LLMUnavailable(Exception):
    """The model can't be reached (Ollama not running, or the hosted API failed)."""


def _groq_model(client):
    """Pick a Groq model that actually exists for this account (models get retired over time)."""
    if GROQ_MODEL:
        return GROQ_MODEL
    if "id" not in _picked:
        available = [m.id for m in client.models.list().data]
        chosen = next((m for m in _PREFERRED if m in available), None)
        if not chosen:
            chosen = next((m for m in available if not any(w in m.lower() for w in _SKIP)), None)
        if not chosen:
            raise RuntimeError("No usable chat model found on this Groq account")
        _picked["id"] = chosen
        print("Groq model chosen:", chosen, flush=True)
    return _picked["id"]


def _call(system, user, as_json, temperature):
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    try:
        if USING_GROQ:
            from groq import Groq
            kwargs = {"response_format": {"type": "json_object"}} if as_json else {}
            client = Groq(api_key=GROQ_KEY)
            r = client.chat.completions.create(
                model=_groq_model(client), messages=messages, temperature=temperature, **kwargs)
            return r.choices[0].message.content or ""
        import ollama
        kwargs = {"format": "json"} if as_json else {}
        r = ollama.chat(model=MODEL, messages=messages, options={"temperature": temperature}, **kwargs)
        return r["message"]["content"]
    except Exception as e:  # connection refused, model missing, rate limit, ...
        raise LLMUnavailable(str(e))


def chat_json(system, user):
    """Ask for a JSON answer. Returns {} if the model's reply can't be read."""
    text = _call(system, user, as_json=True, temperature=0)
    try:
        out = json.loads(text)
    except ValueError:
        m = re.search(r"\{.*\}", text, re.S)
        try:
            out = json.loads(m.group(0)) if m else {}
        except ValueError:
            out = {}
    return out if isinstance(out, dict) else {}


def chat_text(system, user):
    return _call(system, user, as_json=False, temperature=0.4).strip()
