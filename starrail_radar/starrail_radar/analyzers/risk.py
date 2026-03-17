from __future__ import annotations

from collections import defaultdict


POSITIVE_LABELS = {"weak_positive", "strong_positive"}
NEGATIVE_LABELS = {"weak_negative", "strong_negative"}


def classify_comment_risk(sentiment_label: str, like_count: int, reply_count: int, topic_label: str) -> tuple[str, float]:
    engagement = like_count + reply_count
    risk_score = 0.0

    if sentiment_label == "strong_negative":
        risk_score += 75
    elif sentiment_label == "weak_negative":
        risk_score += 45
    elif sentiment_label == "neutral":
        risk_score += 15

    if topic_label in {"bug_performance", "ops_communication", "gacha_economy"}:
        risk_score += 15

    risk_score += min(engagement / 5, 20)

    if risk_score >= 85:
        return "critical", round(risk_score, 2)
    if risk_score >= 60:
        return "high", round(risk_score, 2)
    if risk_score >= 35:
        return "medium", round(risk_score, 2)
    return "low", round(risk_score, 2)


def build_daily_metrics(processed_rows: list[dict]) -> list[dict]:
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in processed_rows:
        grouped[(row["metric_date"], row["platform"])].append(row)

    max_comment_count = max(sum(item.get("relevance_score", 1.0) for item in rows) for rows in grouped.values()) if grouped else 1
    max_engagement = (
        max(
            sum((item["like_count"] + item["reply_count"]) * item.get("relevance_score", 1.0) for item in rows)
            for rows in grouped.values()
        )
        if grouped
        else 1
    )

    metrics = []
    for (metric_date, platform), rows in sorted(grouped.items()):
        weighted_comment_count = sum(row.get("relevance_score", 1.0) for row in rows)
        comment_count = len(rows)
        positive_count = sum(row.get("relevance_score", 1.0) for row in rows if row["sentiment_label"] in POSITIVE_LABELS)
        negative_count = sum(row.get("relevance_score", 1.0) for row in rows if row["sentiment_label"] in NEGATIVE_LABELS)
        strong_negative_count = sum(
            row.get("relevance_score", 1.0)
            for row in rows
            if row["sentiment_label"] == "strong_negative"
        )
        engagement = sum(
            (row["like_count"] + row["reply_count"]) * row.get("relevance_score", 1.0)
            for row in rows
        )
        risk_avg = sum(row["risk_score"] * row.get("relevance_score", 1.0) for row in rows) / weighted_comment_count

        topic_counts: dict[str, int] = defaultdict(int)
        for row in rows:
            topic_counts[row["topic_label"]] += row.get("relevance_score", 1.0)

        top_topics = [
            {"topic": topic, "count": round(count, 2)}
            for topic, count in sorted(topic_counts.items(), key=lambda item: (-item[1], item[0]))[:3]
        ]

        comment_norm = weighted_comment_count / max_comment_count if max_comment_count else 0
        engagement_norm = engagement / max_engagement if max_engagement else 0
        negative_ratio = negative_count / weighted_comment_count
        strong_negative_ratio = strong_negative_count / weighted_comment_count
        positive_ratio = positive_count / weighted_comment_count

        heat_score = round(
            100 * (0.45 * comment_norm + 0.30 * engagement_norm + 0.25 * negative_ratio),
            2,
        )
        risk_score = round(
            100 * (0.45 * strong_negative_ratio + 0.20 * negative_ratio + 0.35 * (risk_avg / 100)),
            2,
        )

        metrics.append(
            {
                "metric_date": metric_date,
                "platform": platform,
                "comment_count": comment_count,
                "positive_ratio": round(positive_ratio, 4),
                "negative_ratio": round(negative_ratio, 4),
                "strong_negative_ratio": round(strong_negative_ratio, 4),
                "heat_score": heat_score,
                "risk_score": risk_score,
                "top_topics": top_topics,
            }
        )

    return metrics
