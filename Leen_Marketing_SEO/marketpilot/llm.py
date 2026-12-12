"""Anthropic Messages API client.

Credentials and model selection come from ANTHROPIC_API_KEY and ANTHROPIC_MODEL;
MARKETPILOT_LLM=mock keeps the project usable offline and in tests.
"""
import os
import re
import time
from pathlib import Path

import requests

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


class LLMError(Exception):
    pass


class LLMNotConfigured(LLMError):
    pass


def _load_env_file():
    """Load simple KEY=value entries from the project .env without overriding shell values."""
    try:
        lines = ENV_FILE.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return
    for line in lines:
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        if entry.startswith("export "):
            entry = entry[7:].lstrip()
        name, separator, value = entry.partition("=")
        name = name.strip()
        if not separator or not name.isidentifier():
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].rstrip()
        os.environ.setdefault(name, value)


def clean(text):
    """Remove reasoning blocks, code fences, quotes and labels that models sometimes add."""
    if not isinstance(text, str):
        return ""
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    t = re.sub(r"^```\w*\n?|```$", "", t).strip()
    t = re.sub(r"^(الكابشن|caption)\s*[:：]\s*", "", t, flags=re.I).strip()
    if len(t) > 1 and t[0] in "\"'«“" and t[-1] in "\"'»”":
        t = t[1:-1].strip()
    return t


def chat(system, user, model, api_key, temperature=0.7, max_tokens=1500, timeout=40, retries=3, post=None, sleep=time.sleep):
    """Send one Messages API request; retry transient network, rate-limit and server errors."""
    post = post or requests.post
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    headers = {
        "x-api-key": api_key,
        "anthropic-version": ANTHROPIC_VERSION,
        "Content-Type": "application/json",
    }
    last = "no attempt"
    for attempt in range(retries):
        try:
            r = post(ANTHROPIC_URL, headers=headers, json=payload, timeout=timeout)
        except requests.RequestException as e:
            last = f"network error: {e}"
            sleep(2 ** attempt)
            continue
        if r.status_code == 200:
            try:
                blocks = r.json()["content"]
                if not isinstance(blocks, list):
                    raise TypeError
                content = "".join(
                    block["text"] for block in blocks
                    if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str)
                )
            except (KeyError, ValueError, TypeError):
                raise LLMError("unexpected response shape from Anthropic")
            if content and clean(content):
                return clean(content)
            last = "empty answer"
            continue
        if r.status_code in (401, 403):
            raise LLMError("Anthropic rejected the API key (HTTP 401/403)")
        if r.status_code == 404:
            raise LLMError(f"model '{model}' was not found for this key")
        if r.status_code in (429, 500, 502, 503):
            last = f"HTTP {r.status_code}"
            sleep(2 ** attempt)
            continue
        raise LLMError(f"HTTP {r.status_code}: {str(r.text)[:200]}")
    raise LLMError(f"Anthropic failed after {retries} tries ({last})")


_MOCK_BY_TOPIC = [
    ("Warranty", "الغرف مكفولة 4 سنين، والكنب والسفرة والكورنر مكفولين 3 سنين. راسلينا على الخاص."),
    ("We deliver inside Jordan only", "بنوصّل داخل الأردن بس، وللتفاصيل راسلينا على الخاص."),
    ("Delivery fees by governorate", "التوصيل للزرقاء 20 دينار، وللعقبة 120 دينار، ولباقي المحافظات 60 دينار. راسلينا على الخاص."),
    ("Pay by cash or CliQ", "الدفع كاش أو CliQ، وللتفاصيل راسلينا على الخاص."),
    ("Standard sizes", "الخزانة الستاندر 240 سم، والكورنر الستاندر 5.5 أو 6 متر. راسلينا على الخاص."),
    ("Beds are sold without mattresses", "التخت بيجي بدون فرشة، وللتفاصيل راسلينا على الخاص."),
    ("Confirmed prices only", "الخزانة الستاندر 450 دينار، والسرير الكينج من 250 إلى 400 دينار. راسلينا على الخاص."),
    ("Black Friday", "عروض بلاك فرايدي على التفصيل والجاهز، راسلينا على الخاص."),
]


def mock_llm(system, user):
    """Offline stand-in for the model: a canned answer matching the topic in the prompt."""
    for marker, text in _MOCK_BY_TOPIC:
        if marker in user:
            return text
    return "غرفتك الجديدة بتتفصّل على ذوقك ومقاسك ✨ راسلينا على الخاص وبنساعدك."


def get_llm():
    """Return a function (system, user) -> text, or raise with configuration guidance."""
    if os.environ.get("MARKETPILOT_LLM") == "mock":
        return mock_llm
    _load_env_file()
    key, model = os.environ.get("ANTHROPIC_API_KEY"), os.environ.get("ANTHROPIC_MODEL")
    if not key:
        raise LLMNotConfigured("ANTHROPIC_API_KEY is not set")
    if not model:
        raise LLMNotConfigured("ANTHROPIC_MODEL is not set (choose a model available to your Anthropic account)")
    fn = lambda system, user: chat(system, user, model=model, api_key=key)
    fn.model = model
    return fn


def describe(llm):
    return {"provider": "mock" if llm is mock_llm else "anthropic", "model": getattr(llm, "model", "mock" if llm is mock_llm else "custom")}
