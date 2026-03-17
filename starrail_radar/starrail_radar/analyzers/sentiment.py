from __future__ import annotations


POSITIVE_WORDS = {
    "顶": 2.0,
    "好": 1.0,
    "不错": 1.5,
    "喜欢": 1.5,
    "未来可期": 2.0,
    "稳定": 1.2,
    "很能打": 1.8,
    "信息量很足": 1.6,
    "福利": 1.2,
    "有意思": 1.6,
    "看哭了": 2.0,
}

NEGATIVE_WORDS = {
    "坐牢": -2.5,
    "又臭又长": -2.0,
    "一般": -0.8,
    "压力很大": -1.8,
    "卡": -1.5,
    "掉帧": -2.0,
    "必须尽快修": -2.0,
    "拖沓": -1.5,
    "bug": -2.5,
    "卡死": -2.8,
    "糟糕": -2.5,
    "太慢": -1.3,
    "节奏都起来了": -1.8,
    "绑定感太强": -1.8,
}


def classify_sentiment(text: str) -> tuple[str, float]:
    score = 0.0
    for word, weight in POSITIVE_WORDS.items():
        if word in text:
            score += weight
    for word, weight in NEGATIVE_WORDS.items():
        if word in text:
            score += weight

    if score >= 2.5:
        return "strong_positive", score
    if score > 0.3:
        return "weak_positive", score
    if score <= -2.5:
        return "strong_negative", score
    if score < -0.3:
        return "weak_negative", score
    return "neutral", score
