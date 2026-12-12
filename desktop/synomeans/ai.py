"""Optional AI: Groq (free tier), Claude (Anthropic) or Grok (xAI) reads the whole sentence to explain a word or phrase.

Off unless the user adds their own API key in the main window. Synomeans works fully without
it; with it, Alt + click and phrase look-ups are double-checked by the AI, which gets idioms,
slang and brand-new words right. Only the word and its sentence are sent.
"""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from collections import OrderedDict

PROVIDERS = {
    "groq": {
        "name": "Groq",
        "label": "Groq (free tier available)",
        "models": [("GPT-OSS 120B: best quality (recommended)", "openai/gpt-oss-120b"),
                   ("GPT-OSS 20B: fastest", "openai/gpt-oss-20b"),
                   ("Qwen 3.8 27B", "qwen/qwen3.8-27b")],
        "default": "openai/gpt-oss-120b",
        "placeholder": "Paste your Groq API key (gsk_…)",
        "steps": ("<b>How to get a free Groq key</b> (about 2 minutes):<br>"
                  "1. Go to <a href='https://console.groq.com/keys'>console.groq.com/keys</a> and sign in "
                  "or create an account.<br>"
                  "2. Click <b>Create API Key</b> and copy it (it starts with <i>gsk_</i>).<br>"
                  "3. Paste it below, pick a model, and click <b>Save</b>.<br>"
                  "Groq's free plan has daily limits; if you hit them, Synomeans just shows the dictionary meaning. "
                  "(Groq, with a Q, is a different company from xAI's Grok.)"),
    },
    "claude": {
        "name": "Claude",
        "label": "Claude (Anthropic)",
        "models": [("Claude Opus 5.5: best quality", "claude-opus-5-5"),
                   ("Claude Sonnet 5.5: faster", "claude-sonnet-5-5"),
                   ("Claude Haiku 5.5: fastest, cheapest", "claude-haiku-5-5")],
        "default": "claude-opus-5-5",
        "placeholder": "Paste your Claude API key (sk-ant-…)",
        "steps": ("<b>How to get a Claude key</b> (about 2 minutes):<br>"
                  "1. Go to <a href='https://console.anthropic.com/settings/keys'>console.anthropic.com</a> and sign in "
                  "or create an account.<br>"
                  "2. Add a little credit under Billing (it's paid; each look-up costs well under 1 cent).<br>"
                  "3. Under <b>API keys</b>, click <b>Create key</b> and copy it (it starts with <i>sk-ant-</i>).<br>"
                  "4. Paste it below, pick a model, and click <b>Save</b>."),
    },
    "grok": {
        "name": "Grok",
        "label": "Grok (xAI)",
        "models": [("Grok 4.20 (no reasoning): fastest", "grok-4.20-0309-non-reasoning"),
                   ("Grok 4.3: cheaper", "grok-4.3"),
                   ("Grok 4.7: best quality", "grok-4.7")],
        "default": "grok-4.20-0309-non-reasoning",
        "placeholder": "Paste your Grok API key (from console.x.ai)",
        "steps": ("<b>How to get a Grok key</b> (about 2 minutes):<br>"
                  "1. Go to <a href='https://console.x.ai'>console.x.ai</a> and sign in or create an account.<br>"
                  "2. Load a little credit. The Grok API isn't free: xAI asks you to add credits before it "
                  "works (each look-up costs a fraction of a cent).<br>"
                  "3. Open <a href='https://console.x.ai/team/default/api-keys'>API Keys</a>, create a key and copy it.<br>"
                  "4. Paste it below, pick a model, and click <b>Save</b>."),
    },
}
DEFAULT_PROVIDER = "claude"
DEFAULT_MODEL = PROVIDERS["claude"]["default"]
MODELS = PROVIDERS["claude"]["models"]
# Claude models with server-side refusal fallback (not Haiku)
CLAUDE_FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5"}
XAI_URL = "https://api.x.ai/v1/responses"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
KEY_PREFIX = {"gsk_": "groq", "xai-": "grok", "sk-ant-": "claude"}


def provider_for_key(key: str) -> str | None:
    """Which service a key belongs to, from how it starts (None if unknown)."""
    return next((p for pre, p in KEY_PREFIX.items() if (key or "").strip().startswith(pre)), None)

SCHEMA = {
    "type": "object",
    "properties": {
        "meaning": {"type": "string"},
        "part_of_speech": {"type": "string"},
        "base_form": {"type": "string"},
        "synonyms": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["meaning", "part_of_speech", "base_form", "synonyms"],
    "additionalProperties": False,
}
SYSTEM = ("You are a friendly dictionary for people reading and writing English. "
          "Explain words and phrases in plain, simple English.")

_cache: "OrderedDict[str, dict]" = OrderedDict()
_lock = threading.Lock()
_clients: dict = {}


def provider_name(provider: str) -> str:
    return PROVIDERS.get(provider, PROVIDERS[DEFAULT_PROVIDER])["name"]


def _prompt(text: str, sentence: str) -> str:
    where = f'Sentence: "{sentence}"\n' if sentence else ""
    kind = "phrase" if " " in text.strip() else "word"
    return (f'{where}{kind.capitalize()}: "{text}"\n\n'
            f"Give: (1) the meaning of this {kind} as it is used "
            f"{'in THIS sentence' if sentence else 'most often'}, in plain simple English, at most 20 words, "
            f"without repeating the {kind} itself; (2) its part of speech (noun, verb, adjective, adverb, "
            f"phrase, idiom...); (3) its dictionary base form; (4) up to 8 synonyms (single words or very short "
            f"phrases) that could directly replace it{' in this sentence' if sentence else ''}, in the same form "
            f"(tense, plural) as it appears, best fit first. Answer as JSON.")


def explain(text: str, sentence: str, api_key: str, model: str = "", provider: str = DEFAULT_PROVIDER) -> dict:
    """{meaning, part_of_speech, base_form, synonyms} for `text` (a word or phrase) as used in
    `sentence`, or {"error": "..."}. Never raises."""
    provider = provider if provider in PROVIDERS else DEFAULT_PROVIDER
    model = model or PROVIDERS[provider]["default"]
    key = f"{provider}|{model}|{text.lower()}|{sentence}"
    with _lock:
        if key in _cache:
            return _cache[key]
    out = {"grok": _grok, "groq": _groq}.get(provider, _claude)(text, sentence, api_key, model)
    if "error" not in out:
        with _lock:
            _cache[key] = out
            while len(_cache) > 300:
                _cache.popitem(last=False)
    return out


# ---------------------------------------------------------------- Claude (official Anthropic SDK)

def _claude_client(api_key: str):
    import anthropic
    c = _clients.get(("claude", api_key))
    if c is None:
        _clients.clear()
        c = _clients[("claude", api_key)] = anthropic.Anthropic(api_key=api_key, timeout=25.0, max_retries=1)
    return c


def _claude(text: str, sentence: str, api_key: str, model: str) -> dict:
    try:
        import anthropic
    except ImportError:
        return {"error": "Claude needs the 'anthropic' package: pip install anthropic"}
    args = dict(
        model=model,
        max_tokens=4000,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        system=SYSTEM,
        messages=[{"role": "user", "content": _prompt(text, sentence)}],
    )
    if model in CLAUDE_FALLBACK_MODELS:
        args.update(betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    try:
        client = _claude_client(api_key)
        msg = client.beta.messages.create(**args) if "betas" in args else client.messages.create(**args)
        if msg.stop_reason == "refusal":
            return {"error": "Claude declined this one, so this is the dictionary meaning."}
        return json.loads("".join(b.text for b in msg.content if b.type == "text"))
    except anthropic.AuthenticationError:
        return {"error": "Your Claude API key was rejected. Check it in the Synomeans window."}
    except anthropic.PermissionDeniedError:
        return {"error": "This API key can't use that model. Pick another model in the Synomeans window."}
    except anthropic.NotFoundError:
        return {"error": "That Claude model isn't available to your key. Pick another one in the Synomeans window."}
    except anthropic.RateLimitError:
        return {"error": "Claude is busy right now (rate limit), so this is the dictionary meaning."}
    except anthropic.APIStatusError as e:
        if e.status_code == 400 and "credit" in str(e.message).lower():
            return {"error": "Your Anthropic account is out of credit, so this is the dictionary meaning."}
        return {"error": f"Claude error ({e.status_code}), so this is the dictionary meaning."}
    except anthropic.APIConnectionError:
        return {"error": "Couldn't reach Claude (no internet?), so this is the dictionary meaning."}
    except Exception:
        return {"error": "Claude's answer couldn't be read, so this is the dictionary meaning."}


# ---------------------------------------------------------------- Grok (xAI Responses API, plain HTTPS)

def _grok(text: str, sentence: str, api_key: str, model: str) -> dict:
    body = {
        "model": model,
        "input": [{"role": "system", "content": SYSTEM},
                  {"role": "user", "content": _prompt(text, sentence)}],
        "text": {"format": {"type": "json_schema", "name": "word_meaning", "schema": SCHEMA}},
        "store": False,
    }
    req = urllib.request.Request(XAI_URL, data=json.dumps(body).encode("utf-8"), method="POST", headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {api_key}",
        "User-Agent": "Synomeans/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            err = json.loads(e.read().decode("utf-8", "replace"))
            detail = err.get("error") if isinstance(err.get("error"), str) else (err.get("error") or {}).get("message", "")
            detail = detail or err.get("message", "") or err.get("code", "")
        except Exception:
            pass
        low = str(detail).lower()
        if e.code in (401,) or "api key" in low or "incorrect" in low:
            return {"error": "Your Grok API key was rejected. Check it in the Synomeans window."}
        if "credit" in low or "spending limit" in low or e.code == 402:
            return {"error": "Your xAI account has no credits left. Add credits at console.x.ai."}
        if e.code == 429:
            return {"error": "Grok is busy right now (rate limit), so this is the dictionary meaning."}
        if e.code == 404 or "model" in low:
            return {"error": "That Grok model isn't available to your key. Pick another one in the Synomeans window."}
        msg = f": {str(detail)[:120]}" if detail else ""
        return {"error": f"Grok error ({e.code}){msg}"}
    except (urllib.error.URLError, TimeoutError, OSError):
        return {"error": "Couldn't reach Grok (no internet?), so this is the dictionary meaning."}
    try:
        parts = [c.get("text", "") for item in data.get("output") or [] if item.get("type") == "message"
                 for c in item.get("content") or [] if c.get("type") == "output_text"]
        text_out = "".join(parts) or data.get("output_text", "")
        out = json.loads(text_out)
        if not isinstance(out, dict) or not out.get("meaning"):
            raise ValueError
        return out
    except Exception:
        return {"error": "Grok's answer couldn't be read, so this is the dictionary meaning."}


# ---------------------------------------------------------------- Groq (OpenAI-compatible chat API, plain HTTPS)

def _groq(text: str, sentence: str, api_key: str, model: str) -> dict:
    body = {
        "model": model,
        # Groq's reasoning models work best with all instructions in the user message
        "messages": [{"role": "user", "content": SYSTEM + "\n\n" + _prompt(text, sentence)}],
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "word_meaning", "strict": True, "schema": SCHEMA}},
        "max_completion_tokens": 1024,
    }
    if model.startswith("openai/gpt-oss"):
        body["reasoning_effort"] = "low"   # quicker answers; low/medium/high are allowed on these models
    elif model.startswith("qwen/"):
        body["reasoning_effort"] = "none"
    req = urllib.request.Request(GROQ_URL, data=json.dumps(body).encode("utf-8"), method="POST", headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {api_key}", "User-Agent": "Synomeans/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = (json.loads(e.read().decode("utf-8", "replace")).get("error") or {}).get("message", "")
        except Exception:
            pass
        if e.code == 401:
            return {"error": "Your Groq API key was rejected. Check it in the Synomeans window."}
        if e.code == 429:
            return {"error": "Groq's free limit is used up for now, so this is the dictionary meaning."}
        if e.code == 404:
            return {"error": "That Groq model isn't available. Pick another one in the Synomeans window."}
        msg = f": {detail[:120]}" if detail else ""
        return {"error": f"Groq error ({e.code}){msg}"}
    except (urllib.error.URLError, TimeoutError, OSError):
        return {"error": "Couldn't reach Groq (no internet?), so this is the dictionary meaning."}
    try:
        out = json.loads(data["choices"][0]["message"]["content"])
        if not isinstance(out, dict) or not out.get("meaning"):
            raise ValueError
        return out
    except Exception:
        return {"error": "Groq's answer couldn't be read, so this is the dictionary meaning."}


# ---------------------------------------------------------------- helpers

def test_key(api_key: str, model: str, provider: str = DEFAULT_PROVIDER) -> str | None:
    """Checks a key with one tiny look-up. Returns None if it works, else a message for the user."""
    return explain("serene", "The lake was serene at dawn.", api_key, model, provider).get("error")


def merge(free: dict, ai: dict, word: str, provider: str = DEFAULT_PROVIDER) -> dict:
    """The dictionary result, upgraded with the AI's answer."""
    if not ai or ai.get("error"):
        return {**free, "aiError": (ai or {}).get("error")}
    return {
        **free, "error": None, "notFound": False, "word": word,
        "lemma": word.lower(),  # the AI's synonyms already match the word's form
        "baseForm": ai.get("base_form") or free.get("baseForm"),
        "pos": ai.get("part_of_speech") or free.get("pos"),
        "best": {"def": ai.get("meaning", ""), "example": ""},
        "synonyms": [s for s in (ai.get("synonyms") or []) if s.lower() != word.lower()][:8],
        "others": ([{"pos": free.get("pos", ""), "def": free["best"]["def"]}] if free.get("best") else [])
                  + (free.get("others") or [])[:5],
        "ai": True, "aiBy": provider_name(provider),
    }
