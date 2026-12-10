import re

_MARKS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u0640]")   # diacritics and tatweel


def normalize(text):
    """Lowercase and unify Arabic letter variants so 'مراية' and 'مرايه' match."""
    if not isinstance(text, str):
        return ""
    t = _MARKS.sub("", text.lower())
    t = re.sub("[أإآ]", "ا", t)
    return t.replace("ى", "ي").replace("ة", "ه")
