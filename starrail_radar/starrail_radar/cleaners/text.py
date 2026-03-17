from __future__ import annotations

import re


URL_RE = re.compile(r"https?://\S+")
MULTI_SPACE_RE = re.compile(r"\s+")
REPEATED_PUNCT_RE = re.compile(r"([!！?？~～。])\1+")


def clean_text(text: str) -> str:
    cleaned = URL_RE.sub("", text)
    cleaned = REPEATED_PUNCT_RE.sub(r"\1", cleaned)
    cleaned = MULTI_SPACE_RE.sub(" ", cleaned)
    return cleaned.strip()


def token_count(text: str) -> int:
    return len(text.replace(" ", ""))
