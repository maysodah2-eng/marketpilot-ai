"""Groq client (OpenAI-compatible chat endpoint). The key and the model come from environment variables,
never from the code:   GROQ_API_KEY, GROQ_MODEL.   MARKETPILOT_LLM=mock gives offline, canned answers for tests."""
import os, re, time
import requests

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class LLMError(Exception):
    pass


class LLMNotConfigured(LLMError):
    pass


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
    """One chat completion. Retries rate limits and server errors; raises LLMError with a clear reason."""
    post = post or requests.post
    payload = {"model": model, "temperature": temperature, "max_completion_tokens": max_tokens,
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    last = "no attempt"
    for attempt in range(retries):
        try:
            r = post(GROQ_URL, headers=headers, json=payload, timeout=timeout)
        except requests.RequestException as e:
            last = f"network error: {e}"
            sleep(2 ** attempt)
            continue
        if r.status_code == 200:
            try:
                content = r.json()["choices"][0]["message"]["content"]
            except (KeyError, IndexError, ValueError, TypeError):
                raise LLMError("unexpected response shape from Groq")
            if not isinstance(content, str):
                raise LLMError("unexpected response shape from Groq")
            if content and clean(content):
                return clean(content)
            last = "empty answer"
            continue
        if r.status_code in (401, 403):
            raise LLMError("Groq rejected the API key (HTTP 401/403)")
        if r.status_code == 404:
            raise LLMError(f"model '{model}' was not found for this key")
        if r.status_code == 400 and "max_completion_tokens" in payload:
            payload.pop("max_completion_tokens")          # some models may not accept this field
            last = "HTTP 400 (retrying without a token limit)"
            continue
        if r.status_code in (429, 500, 502, 503):
            last = f"HTTP {r.status_code}"
            sleep(2 ** attempt)
            continue
        raise LLMError(f"HTTP {r.status_code}: {str(r.text)[:200]}")
    raise LLMError(f"Groq failed after {retries} tries ({last})")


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
    """Offline stand-in for the model: a safe caption that matches the topic found in the prompt."""
    for marker, text in _MOCK_BY_TOPIC:
        if marker in user:
            return text
    return "غرفتك الجديدة بتتفصّل على ذوقك ومقاسك ✨ راسلينا على الخاص وبنساعدك."


def get_llm():
    """Return a function (system, user) -> text, or raise LLMNotConfigured with instructions."""
    if os.environ.get("MARKETPILOT_LLM") == "mock":
        return mock_llm
    key, model = os.environ.get("GROQ_API_KEY"), os.environ.get("GROQ_MODEL")
    if not key:
        raise LLMNotConfigured("GROQ_API_KEY is not set")
    if not model:
        raise LLMNotConfigured("GROQ_MODEL is not set (choose an id from GET https://api.groq.com/openai/v1/models)")
    fn = lambda system, user: chat(system, user, model=model, api_key=key)
    fn.model = model
    return fn


def describe(llm):
    return {"provider": "mock" if llm is mock_llm else "groq", "model": getattr(llm, "model", "mock" if llm is mock_llm else "custom")}
