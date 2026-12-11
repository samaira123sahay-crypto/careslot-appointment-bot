"""The only file that talks to the AI model (Llama 3.2 through Ollama)."""
import json
import os
import re

import ollama

MODEL = os.environ.get("CHAT_MODEL", "llama3.2")


class LLMUnavailable(Exception):
    """Ollama isn't running or the model isn't downloaded."""


def _call(system, user, as_json, temperature):
    kwargs = {"format": "json"} if as_json else {}
    try:
        r = ollama.chat(
            model=MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            options={"temperature": temperature},
            **kwargs,
        )
    except Exception as e:  # connection refused, model missing, ...
        raise LLMUnavailable(str(e))
    return r["message"]["content"]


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
