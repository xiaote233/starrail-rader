from __future__ import annotations

from collections import Counter

from .analyzers.risk import build_daily_metrics, classify_comment_risk
from .analyzers.relevance import classify_relevance
from .analyzers.sentiment import classify_sentiment
from .analyzers.topic import detect_aspect, detect_topic
from .cleaners.text import clean_text, token_count
from .collectors.sample_loader import load_sample_comments
from .config import ensure_directories, get_config
from .db import (
    fetch_raw_posts,
    init_db,
    load_comments_for_date,
    load_daily_metrics,
    replace_daily_metrics,
    upsert_analysis_result,
    upsert_clean_post,
    upsert_raw_posts,
)
from .reporting.daily_report import render_daily_report


MODEL_VERSION = "rules-v1"


def process_current_database() -> dict:
    config = ensure_directories(get_config())
    raw_posts = fetch_raw_posts(config.db_path)
    if not raw_posts:
        return {
            "db_path": str(config.db_path),
            "report_path": None,
            "raw_post_count": 0,
            "metric_row_count": 0,
            "latest_date": None,
            "top_topics_latest_date": [],
            "high_risk_count_latest_date": 0,
        }

    seen_texts: set[str] = set()
    processed_rows: list[dict] = []

    for row in raw_posts:
        normalized_text = clean_text(row["content"])
        is_duplicate = normalized_text in seen_texts
        seen_texts.add(normalized_text)

        upsert_clean_post(
            {
                "source_id": row["id"],
                "clean_text": normalized_text,
                "is_duplicate": is_duplicate,
                "token_count": token_count(normalized_text),
            },
            config.db_path,
        )

        sentiment_label, sentiment_score = classify_sentiment(normalized_text)
        topic_label = detect_topic(normalized_text)
        aspect_label = detect_aspect(normalized_text)
        entity_name, relevance_score, relevance_label, relevance_reason = classify_relevance(row)
        risk_level, risk_score = classify_comment_risk(
            sentiment_label=sentiment_label,
            like_count=int(row["like_count"]),
            reply_count=int(row["reply_count"]),
            topic_label=topic_label,
        )

        upsert_analysis_result(
            {
                "source_id": row["id"],
                "entity_name": entity_name,
                "sentiment_label": sentiment_label,
                "sentiment_score": sentiment_score,
                "topic_label": topic_label,
                "aspect_label": aspect_label,
                "risk_level": risk_level,
                "risk_score": risk_score,
                "relevance_label": relevance_label,
                "relevance_score": relevance_score,
                "relevance_reason": relevance_reason,
                "model_version": MODEL_VERSION,
            },
            config.db_path,
        )

        processed_rows.append(
            {
                "metric_date": row["publish_time"][:10],
                "platform": row["platform"],
                "sentiment_label": sentiment_label,
                "topic_label": topic_label,
                "risk_score": risk_score,
                "relevance_score": relevance_score,
                "like_count": int(row["like_count"]),
                "reply_count": int(row["reply_count"]),
            }
        )

    metrics = build_daily_metrics(processed_rows)
    replace_daily_metrics(metrics, config.db_path)

    all_metrics = load_daily_metrics(config.db_path)
    if not all_metrics:
        return {
            "db_path": str(config.db_path),
            "report_path": None,
            "raw_post_count": len(raw_posts),
            "metric_row_count": 0,
            "latest_date": None,
            "top_topics_latest_date": [],
            "high_risk_count_latest_date": 0,
        }
    latest_date = max(item["metric_date"] for item in all_metrics)
    latest_metrics = [item for item in all_metrics if item["metric_date"] == latest_date]
    latest_comments = load_comments_for_date(latest_date, config.db_path, limit=10)
    risk_comments = [item for item in latest_comments if item["risk_level"] in {"high", "critical"}]
    report_path = render_daily_report(latest_date, latest_metrics, risk_comments, config.report_dir)

    topic_counter = Counter(item["topic_label"] for item in latest_comments)

    return {
        "db_path": str(config.db_path),
        "report_path": str(report_path),
        "raw_post_count": len(raw_posts),
        "metric_row_count": len(metrics),
        "latest_date": latest_date,
        "top_topics_latest_date": topic_counter.most_common(3),
        "high_risk_count_latest_date": len(risk_comments),
    }


def run_demo_pipeline() -> dict:
    config = ensure_directories(get_config())
    init_db(config.db_path)

    sample_path = config.raw_data_dir / "demo_comments.csv"
    records = load_sample_comments(sample_path)
    upsert_raw_posts(records, config.db_path)

    return process_current_database()
