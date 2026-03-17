from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterable

from .config import get_config


SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS raw_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    post_id TEXT NOT NULL,
    comment_id TEXT NOT NULL,
    author_name TEXT,
    publish_time TEXT NOT NULL,
    content TEXT NOT NULL,
    campaign_name TEXT NOT NULL DEFAULT '',
    event_key TEXT NOT NULL DEFAULT '',
    source_title TEXT NOT NULL DEFAULT '',
    source_keywords TEXT NOT NULL DEFAULT '',
    source_metadata TEXT NOT NULL DEFAULT '{}',
    like_count INTEGER NOT NULL DEFAULT 0,
    reply_count INTEGER NOT NULL DEFAULT 0,
    url TEXT,
    crawl_time TEXT,
    UNIQUE(platform, comment_id)
);

CREATE TABLE IF NOT EXISTS clean_posts (
    source_id INTEGER PRIMARY KEY,
    clean_text TEXT NOT NULL,
    is_duplicate INTEGER NOT NULL DEFAULT 0,
    token_count INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY(source_id) REFERENCES raw_posts(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS analysis_results (
    source_id INTEGER PRIMARY KEY,
    entity_name TEXT NOT NULL DEFAULT '',
    sentiment_label TEXT NOT NULL,
    sentiment_score REAL NOT NULL,
    topic_label TEXT NOT NULL,
    aspect_label TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    risk_score REAL NOT NULL,
    relevance_label TEXT NOT NULL DEFAULT 'unknown',
    relevance_score REAL NOT NULL DEFAULT 0,
    relevance_reason TEXT NOT NULL DEFAULT '',
    model_version TEXT NOT NULL,
    FOREIGN KEY(source_id) REFERENCES raw_posts(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS daily_metrics (
    metric_date TEXT NOT NULL,
    platform TEXT NOT NULL,
    comment_count INTEGER NOT NULL,
    positive_ratio REAL NOT NULL,
    negative_ratio REAL NOT NULL,
    strong_negative_ratio REAL NOT NULL,
    heat_score REAL NOT NULL,
    risk_score REAL NOT NULL,
    top_topics TEXT NOT NULL,
    PRIMARY KEY(metric_date, platform)
);

CREATE TABLE IF NOT EXISTS event_nodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_name TEXT NOT NULL,
    event_key TEXT NOT NULL,
    title TEXT NOT NULL,
    event_date TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT '',
    metadata TEXT NOT NULL DEFAULT '{}',
    UNIQUE(campaign_name, event_key)
);

CREATE TABLE IF NOT EXISTS fact_candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_name TEXT NOT NULL DEFAULT '',
    entity_name TEXT NOT NULL DEFAULT '',
    fact_key TEXT NOT NULL,
    candidate_value TEXT NOT NULL,
    value_type TEXT NOT NULL DEFAULT 'text',
    confidence REAL NOT NULL DEFAULT 0,
    source_url TEXT NOT NULL DEFAULT '',
    source_title TEXT NOT NULL DEFAULT '',
    source_type TEXT NOT NULL DEFAULT '',
    source_published_at TEXT NOT NULL DEFAULT '',
    resolver TEXT NOT NULL DEFAULT '',
    raw_evidence TEXT NOT NULL DEFAULT '{}',
    review_status TEXT NOT NULL DEFAULT 'candidate',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_name TEXT NOT NULL DEFAULT '',
    entity_name TEXT NOT NULL DEFAULT '',
    fact_key TEXT NOT NULL,
    fact_value TEXT NOT NULL,
    value_type TEXT NOT NULL DEFAULT 'text',
    confidence REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'confirmed',
    resolver TEXT NOT NULL DEFAULT '',
    metadata TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(campaign_name, entity_name, fact_key)
);

CREATE TABLE IF NOT EXISTS fact_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fact_id INTEGER NOT NULL,
    source_url TEXT NOT NULL,
    source_title TEXT NOT NULL DEFAULT '',
    source_type TEXT NOT NULL DEFAULT '',
    source_published_at TEXT NOT NULL DEFAULT '',
    metadata TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY(fact_id) REFERENCES facts(id) ON DELETE CASCADE
);
"""


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    resolved_path = Path(db_path or get_config().db_path)
    connection = sqlite3.connect(resolved_path)
    connection.row_factory = sqlite3.Row
    return connection


def _ensure_column(connection: sqlite3.Connection, table_name: str, column_name: str, definition: str) -> None:
    existing_columns = {
        row["name"]
        for row in connection.execute(f"PRAGMA table_info({table_name})").fetchall()
    }
    if column_name not in existing_columns:
        connection.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}")


def init_db(db_path: Path | None = None) -> None:
    with get_connection(db_path) as connection:
        connection.executescript(SCHEMA)
        _ensure_column(connection, "raw_posts", "campaign_name", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, "raw_posts", "event_key", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, "raw_posts", "source_title", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, "raw_posts", "source_keywords", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, "raw_posts", "source_metadata", "TEXT NOT NULL DEFAULT '{}'")
        _ensure_column(connection, "analysis_results", "entity_name", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, "analysis_results", "relevance_label", "TEXT NOT NULL DEFAULT 'unknown'")
        _ensure_column(connection, "analysis_results", "relevance_score", "REAL NOT NULL DEFAULT 0")
        _ensure_column(connection, "analysis_results", "relevance_reason", "TEXT NOT NULL DEFAULT ''")


def upsert_raw_posts(records: Iterable[dict], db_path: Path | None = None) -> None:
    rows = [
        (
            record["platform"],
            record["post_id"],
            record["comment_id"],
            record.get("author_name", ""),
            record["publish_time"],
            record["content"],
            record.get("campaign_name", ""),
            record.get("event_key", ""),
            record.get("source_title", ""),
            record.get("source_keywords", ""),
            record.get("source_metadata", "{}"),
            int(record.get("like_count", 0) or 0),
            int(record.get("reply_count", 0) or 0),
            record.get("url", ""),
            record.get("crawl_time", ""),
        )
        for record in records
    ]
    with get_connection(db_path) as connection:
        connection.executemany(
            """
            INSERT INTO raw_posts (
                platform, post_id, comment_id, author_name, publish_time, content,
                campaign_name, event_key,
                source_title, source_keywords, source_metadata,
                like_count, reply_count, url, crawl_time
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(platform, comment_id) DO UPDATE SET
                post_id = excluded.post_id,
                author_name = excluded.author_name,
                publish_time = excluded.publish_time,
                content = excluded.content,
                campaign_name = excluded.campaign_name,
                event_key = excluded.event_key,
                source_title = excluded.source_title,
                source_keywords = excluded.source_keywords,
                source_metadata = excluded.source_metadata,
                like_count = excluded.like_count,
                reply_count = excluded.reply_count,
                url = excluded.url,
                crawl_time = excluded.crawl_time
            """,
            rows,
        )


def fetch_raw_posts(db_path: Path | None = None) -> list[dict]:
    with get_connection(db_path) as connection:
        result = connection.execute(
            """
            SELECT id, platform, post_id, comment_id, author_name, publish_time,
                   content, campaign_name, event_key, source_title, source_keywords, source_metadata,
                   like_count, reply_count, url, crawl_time
            FROM raw_posts
            ORDER BY publish_time ASC
            """
        ).fetchall()
    return [dict(row) for row in result]


def upsert_clean_post(record: dict, db_path: Path | None = None) -> None:
    with get_connection(db_path) as connection:
        connection.execute(
            """
            INSERT INTO clean_posts (source_id, clean_text, is_duplicate, token_count)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(source_id) DO UPDATE SET
                clean_text = excluded.clean_text,
                is_duplicate = excluded.is_duplicate,
                token_count = excluded.token_count
            """,
            (
                record["source_id"],
                record["clean_text"],
                int(record["is_duplicate"]),
                int(record["token_count"]),
            ),
        )


def upsert_analysis_result(record: dict, db_path: Path | None = None) -> None:
    with get_connection(db_path) as connection:
        connection.execute(
            """
            INSERT INTO analysis_results (
                source_id, entity_name, sentiment_label, sentiment_score, topic_label,
                aspect_label, risk_level, risk_score, relevance_label, relevance_score,
                relevance_reason, model_version
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_id) DO UPDATE SET
                entity_name = excluded.entity_name,
                sentiment_label = excluded.sentiment_label,
                sentiment_score = excluded.sentiment_score,
                topic_label = excluded.topic_label,
                aspect_label = excluded.aspect_label,
                risk_level = excluded.risk_level,
                risk_score = excluded.risk_score,
                relevance_label = excluded.relevance_label,
                relevance_score = excluded.relevance_score,
                relevance_reason = excluded.relevance_reason,
                model_version = excluded.model_version
            """,
            (
                record["source_id"],
                record.get("entity_name", ""),
                record["sentiment_label"],
                float(record["sentiment_score"]),
                record["topic_label"],
                record["aspect_label"],
                record["risk_level"],
                float(record["risk_score"]),
                record.get("relevance_label", "unknown"),
                float(record.get("relevance_score", 0)),
                record.get("relevance_reason", ""),
                record["model_version"],
            ),
        )


def replace_daily_metrics(records: Iterable[dict], db_path: Path | None = None) -> None:
    rows = [
        (
            record["metric_date"],
            record["platform"],
            int(record["comment_count"]),
            float(record["positive_ratio"]),
            float(record["negative_ratio"]),
            float(record["strong_negative_ratio"]),
            float(record["heat_score"]),
            float(record["risk_score"]),
            json.dumps(record["top_topics"], ensure_ascii=False),
        )
        for record in records
    ]
    with get_connection(db_path) as connection:
        connection.executemany(
            """
            INSERT INTO daily_metrics (
                metric_date, platform, comment_count, positive_ratio,
                negative_ratio, strong_negative_ratio, heat_score,
                risk_score, top_topics
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(metric_date, platform) DO UPDATE SET
                comment_count = excluded.comment_count,
                positive_ratio = excluded.positive_ratio,
                negative_ratio = excluded.negative_ratio,
                strong_negative_ratio = excluded.strong_negative_ratio,
                heat_score = excluded.heat_score,
                risk_score = excluded.risk_score,
                top_topics = excluded.top_topics
            """,
            rows,
        )


def load_daily_metrics(db_path: Path | None = None, limit: int = 90) -> list[dict]:
    init_db(db_path)
    with get_connection(db_path) as connection:
        result = connection.execute(
            """
            SELECT metric_date, platform, comment_count, positive_ratio,
                   negative_ratio, strong_negative_ratio, heat_score,
                   risk_score, top_topics
            FROM daily_metrics
            ORDER BY metric_date DESC, platform ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    metrics = []
    for row in result:
        item = dict(row)
        item["top_topics"] = json.loads(item["top_topics"])
        metrics.append(item)
    return metrics


def load_recent_high_risk_comments(db_path: Path | None = None, limit: int = 10) -> list[dict]:
    init_db(db_path)
    with get_connection(db_path) as connection:
        result = connection.execute(
            """
            SELECT rp.platform, rp.publish_time, rp.author_name, rp.content,
                   rp.source_title, rp.campaign_name, rp.event_key,
                   rp.like_count, rp.reply_count, ar.topic_label,
                   ar.sentiment_label, ar.risk_level, ar.risk_score,
                   ar.entity_name, ar.relevance_label, ar.relevance_score
            FROM raw_posts rp
            JOIN analysis_results ar ON rp.id = ar.source_id
            WHERE ar.risk_level IN ('high', 'critical')
            ORDER BY ar.risk_score DESC, rp.publish_time DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in result]


def load_topic_breakdown(db_path: Path | None = None, limit: int = 10) -> list[dict]:
    init_db(db_path)
    with get_connection(db_path) as connection:
        result = connection.execute(
            """
            SELECT ar.topic_label, COUNT(*) AS comment_count
            FROM analysis_results ar
            GROUP BY ar.topic_label
            ORDER BY comment_count DESC, ar.topic_label ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in result]


def load_comments_for_date(metric_date: str, db_path: Path | None = None, limit: int = 20) -> list[dict]:
    init_db(db_path)
    with get_connection(db_path) as connection:
        result = connection.execute(
            """
            SELECT rp.platform, rp.publish_time, rp.content, rp.like_count,
                   rp.reply_count, rp.source_title, rp.campaign_name, rp.event_key,
                   ar.topic_label, ar.sentiment_label,
                   ar.risk_level, ar.risk_score,
                   ar.entity_name, ar.relevance_label, ar.relevance_score
            FROM raw_posts rp
            JOIN analysis_results ar ON rp.id = ar.source_id
            WHERE substr(rp.publish_time, 1, 10) = ?
            ORDER BY ar.risk_score DESC, rp.like_count DESC
            LIMIT ?
            """,
            (metric_date, limit),
        ).fetchall()
    return [dict(row) for row in result]


def load_analysis_records(
    db_path: Path | None = None,
    date_start: str | None = None,
    date_end: str | None = None,
    platforms: list[str] | None = None,
    keywords: list[str] | None = None,
    campaign_name: str | None = None,
    event_keys: list[str] | None = None,
    limit: int = 200,
) -> list[dict]:
    init_db(db_path)
    query = """
        SELECT rp.platform, rp.publish_time, substr(rp.publish_time, 1, 10) AS metric_date,
               rp.author_name, rp.content, rp.campaign_name, rp.event_key,
               rp.source_title, rp.source_keywords,
               rp.like_count, rp.reply_count,
               ar.entity_name, ar.topic_label, ar.aspect_label, ar.sentiment_label,
               ar.sentiment_score, ar.risk_level, ar.risk_score,
               ar.relevance_label, ar.relevance_score, ar.relevance_reason
        FROM raw_posts rp
        JOIN analysis_results ar ON rp.id = ar.source_id
        WHERE 1 = 1
    """
    parameters: list[object] = []

    if date_start:
        query += " AND substr(rp.publish_time, 1, 10) >= ?"
        parameters.append(date_start)
    if date_end:
        query += " AND substr(rp.publish_time, 1, 10) <= ?"
        parameters.append(date_end)
    if campaign_name:
        query += " AND rp.campaign_name = ?"
        parameters.append(campaign_name)

    normalized_platforms = [item for item in (platforms or []) if item and item != "all"]
    if normalized_platforms:
        placeholders = ", ".join("?" for _ in normalized_platforms)
        query += f" AND rp.platform IN ({placeholders})"
        parameters.extend(normalized_platforms)

    normalized_event_keys = [item.strip() for item in (event_keys or []) if item and item.strip()]
    if normalized_event_keys:
        placeholders = ", ".join("?" for _ in normalized_event_keys)
        query += f" AND rp.event_key IN ({placeholders})"
        parameters.extend(normalized_event_keys)

    normalized_keywords = [item.strip() for item in (keywords or []) if item and item.strip()]
    if normalized_keywords:
        keyword_clauses = []
        for keyword in normalized_keywords:
            keyword_clauses.append(
                "("
                "rp.content LIKE ? OR rp.source_title LIKE ? OR rp.source_keywords LIKE ? "
                "OR rp.campaign_name LIKE ? OR rp.event_key LIKE ? "
                "OR ar.topic_label LIKE ? OR ar.aspect_label LIKE ?"
                ")"
            )
            wildcard = f"%{keyword}%"
            parameters.extend([wildcard, wildcard, wildcard, wildcard, wildcard, wildcard, wildcard])
        query += " AND (" + " OR ".join(keyword_clauses) + ")"

    query += " ORDER BY rp.publish_time ASC LIMIT ?"
    parameters.append(int(limit))

    with get_connection(db_path) as connection:
        result = connection.execute(query, parameters).fetchall()
    return [dict(row) for row in result]


def clear_all_data(db_path: Path | None = None) -> None:
    with get_connection(db_path) as connection:
        connection.execute("DELETE FROM analysis_results")
        connection.execute("DELETE FROM clean_posts")
        connection.execute("DELETE FROM daily_metrics")
        connection.execute("DELETE FROM raw_posts")


def upsert_event_nodes(records: Iterable[dict], db_path: Path | None = None) -> None:
    rows = [
        (
            record["campaign_name"],
            record["event_key"],
            record["title"],
            record["event_date"],
            record.get("notes", ""),
            record.get("tags", ""),
            record.get("metadata", "{}"),
        )
        for record in records
    ]
    with get_connection(db_path) as connection:
        connection.executemany(
            """
            INSERT INTO event_nodes (
                campaign_name, event_key, title, event_date, notes, tags, metadata
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(campaign_name, event_key) DO UPDATE SET
                title = excluded.title,
                event_date = excluded.event_date,
                notes = excluded.notes,
                tags = excluded.tags,
                metadata = excluded.metadata
            """,
            rows,
        )


def load_event_nodes(db_path: Path | None = None, campaign_name: str | None = None) -> list[dict]:
    init_db(db_path)
    query = """
        SELECT campaign_name, event_key, title, event_date, notes, tags, metadata
        FROM event_nodes
    """
    parameters: list[object] = []
    if campaign_name:
        query += " WHERE campaign_name = ?"
        parameters.append(campaign_name)
    query += " ORDER BY event_date ASC, event_key ASC"
    with get_connection(db_path) as connection:
        result = connection.execute(query, parameters).fetchall()
    return [dict(row) for row in result]


def clear_event_nodes(db_path: Path | None = None, campaign_name: str | None = None) -> None:
    with get_connection(db_path) as connection:
        if campaign_name:
            connection.execute("DELETE FROM event_nodes WHERE campaign_name = ?", (campaign_name,))
        else:
            connection.execute("DELETE FROM event_nodes")


def update_event_node_date(
    campaign_name: str,
    event_key: str,
    event_date: str,
    db_path: Path | None = None,
) -> None:
    with get_connection(db_path) as connection:
        connection.execute(
            """
            UPDATE event_nodes
            SET event_date = ?
            WHERE campaign_name = ? AND event_key = ?
            """,
            (event_date, campaign_name, event_key),
        )


def upsert_fact(record: dict, db_path: Path | None = None) -> int:
    with get_connection(db_path) as connection:
        connection.execute(
            """
            INSERT INTO facts (
                campaign_name, entity_name, fact_key, fact_value,
                value_type, confidence, status, resolver, metadata, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(campaign_name, entity_name, fact_key) DO UPDATE SET
                fact_value = excluded.fact_value,
                value_type = excluded.value_type,
                confidence = excluded.confidence,
                status = excluded.status,
                resolver = excluded.resolver,
                metadata = excluded.metadata,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                record.get("campaign_name", ""),
                record.get("entity_name", ""),
                record["fact_key"],
                record["fact_value"],
                record.get("value_type", "text"),
                float(record.get("confidence", 0)),
                record.get("status", "confirmed"),
                record.get("resolver", ""),
                record.get("metadata", "{}"),
            ),
        )
        row = connection.execute(
            """
            SELECT id
            FROM facts
            WHERE campaign_name = ? AND entity_name = ? AND fact_key = ?
            """,
            (
                record.get("campaign_name", ""),
                record.get("entity_name", ""),
                record["fact_key"],
            ),
        ).fetchone()
    return int(row["id"])


def replace_fact_sources(fact_id: int, records: Iterable[dict], db_path: Path | None = None) -> None:
    with get_connection(db_path) as connection:
        connection.execute("DELETE FROM fact_sources WHERE fact_id = ?", (fact_id,))
        rows = [
            (
                fact_id,
                record.get("source_url", ""),
                record.get("source_title", ""),
                record.get("source_type", ""),
                record.get("source_published_at", ""),
                record.get("metadata", "{}"),
            )
            for record in records
            if record.get("source_url")
        ]
        if rows:
            connection.executemany(
                """
                INSERT INTO fact_sources (
                    fact_id, source_url, source_title, source_type, source_published_at, metadata
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                rows,
            )


def insert_fact_candidates(records: Iterable[dict], db_path: Path | None = None) -> None:
    rows = [
        (
            record.get("campaign_name", ""),
            record.get("entity_name", ""),
            record["fact_key"],
            record["candidate_value"],
            record.get("value_type", "text"),
            float(record.get("confidence", 0)),
            record.get("source_url", ""),
            record.get("source_title", ""),
            record.get("source_type", ""),
            record.get("source_published_at", ""),
            record.get("resolver", ""),
            record.get("raw_evidence", "{}"),
            record.get("review_status", "candidate"),
        )
        for record in records
    ]
    with get_connection(db_path) as connection:
        if rows:
            connection.executemany(
                """
                INSERT INTO fact_candidates (
                    campaign_name, entity_name, fact_key, candidate_value, value_type,
                    confidence, source_url, source_title, source_type, source_published_at,
                    resolver, raw_evidence, review_status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )


def load_facts(
    db_path: Path | None = None,
    campaign_name: str | None = None,
    entity_name: str | None = None,
) -> list[dict]:
    init_db(db_path)
    query = """
        SELECT id, campaign_name, entity_name, fact_key, fact_value,
               value_type, confidence, status, resolver, metadata, updated_at
        FROM facts
        WHERE 1 = 1
    """
    parameters: list[object] = []
    if campaign_name:
        query += " AND campaign_name = ?"
        parameters.append(campaign_name)
    if entity_name:
        query += " AND entity_name = ?"
        parameters.append(entity_name)
    query += " ORDER BY updated_at DESC, fact_key ASC"
    with get_connection(db_path) as connection:
        result = connection.execute(query, parameters).fetchall()
    return [dict(row) for row in result]


def load_fact_sources(fact_id: int, db_path: Path | None = None) -> list[dict]:
    init_db(db_path)
    with get_connection(db_path) as connection:
        result = connection.execute(
            """
            SELECT source_url, source_title, source_type, source_published_at, metadata
            FROM fact_sources
            WHERE fact_id = ?
            ORDER BY id ASC
            """,
            (fact_id,),
        ).fetchall()
    return [dict(row) for row in result]


def load_fact_candidates(
    db_path: Path | None = None,
    campaign_name: str | None = None,
    entity_name: str | None = None,
    fact_key: str | None = None,
) -> list[dict]:
    init_db(db_path)
    query = """
        SELECT id, campaign_name, entity_name, fact_key, candidate_value, value_type,
               confidence, source_url, source_title, source_type, source_published_at,
               resolver, raw_evidence, review_status, created_at
        FROM fact_candidates
        WHERE 1 = 1
    """
    parameters: list[object] = []
    if campaign_name:
        query += " AND campaign_name = ?"
        parameters.append(campaign_name)
    if entity_name:
        query += " AND entity_name = ?"
        parameters.append(entity_name)
    if fact_key:
        query += " AND fact_key = ?"
        parameters.append(fact_key)
    query += " ORDER BY confidence DESC, created_at DESC"
    with get_connection(db_path) as connection:
        result = connection.execute(query, parameters).fetchall()
    return [dict(row) for row in result]


def load_database_overview(db_path: Path | None = None) -> dict:
    init_db(db_path)
    with get_connection(db_path) as connection:
        raw_count = connection.execute("SELECT COUNT(*) AS count FROM raw_posts").fetchone()["count"]
        analyzed_count = connection.execute("SELECT COUNT(*) AS count FROM analysis_results").fetchone()["count"]
        date_range = connection.execute(
            """
            SELECT MIN(substr(publish_time, 1, 10)) AS min_date,
                   MAX(substr(publish_time, 1, 10)) AS max_date
            FROM raw_posts
            """
        ).fetchone()
        campaign_rows = connection.execute(
            """
            SELECT campaign_name, COUNT(*) AS count
            FROM raw_posts
            GROUP BY campaign_name
            ORDER BY count DESC, campaign_name ASC
            """
        ).fetchall()
        platform_rows = connection.execute(
            """
            SELECT platform, COUNT(*) AS count
            FROM raw_posts
            GROUP BY platform
            ORDER BY count DESC, platform ASC
            """
        ).fetchall()
    return {
        "raw_post_count": int(raw_count or 0),
        "analysis_result_count": int(analyzed_count or 0),
        "date_range": {
            "start": date_range["min_date"],
            "end": date_range["max_date"],
        },
        "campaign_breakdown": [dict(row) for row in campaign_rows],
        "platform_breakdown": [dict(row) for row in platform_rows],
    }
