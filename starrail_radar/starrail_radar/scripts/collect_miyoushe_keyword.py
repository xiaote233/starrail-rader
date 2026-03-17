from __future__ import annotations

import argparse
import sys

from starrail_radar.collectors.miyoushe import collect_posts_by_keyword
from starrail_radar.config import ensure_directories, get_config
from starrail_radar.db import clear_all_data, init_db, upsert_raw_posts
from starrail_radar.pipeline import process_current_database


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Collect real Miyoushe posts and replies by keyword.")
    parser.add_argument("--keyword", required=True, help="Search keyword, for example: 火花 星穹铁道")
    parser.add_argument("--campaign-name", default="", help="Optional campaign name for grouping records.")
    parser.add_argument("--event-key", default="", help="Optional event key for grouping records.")
    parser.add_argument("--max-posts", type=int, default=5, help="How many posts to collect from.")
    parser.add_argument("--comments-per-post", type=int, default=10, help="How many replies to keep per post.")
    parser.add_argument("--max-reply-pages", type=int, default=2, help="How many reply pages to fetch per post.")
    parser.add_argument("--reset-db", action="store_true", help="Clear current database before writing records.")
    args = parser.parse_args()

    config = ensure_directories(get_config())
    init_db(config.db_path)
    if args.reset_db:
        clear_all_data(config.db_path)

    records, posts = collect_posts_by_keyword(
        keyword=args.keyword,
        max_posts=args.max_posts,
        comments_per_post=args.comments_per_post,
        max_reply_pages=args.max_reply_pages,
    )
    if not records:
        raise RuntimeError("No Miyoushe data was collected. Try widening the keyword or increasing max_posts.")

    tagged_records = []
    for record in records:
        item = dict(record)
        item["campaign_name"] = args.campaign_name
        item["event_key"] = args.event_key
        tagged_records.append(item)

    upsert_raw_posts(tagged_records, config.db_path)
    pipeline_result = process_current_database()

    print("Miyoushe collection completed.")
    print(f"Keyword: {args.keyword}")
    print(f"Campaign: {args.campaign_name}")
    print(f"Event key: {args.event_key}")
    print(f"Posts processed: {len(posts)}")
    print(f"Comments imported: {len(tagged_records)}")
    print(f"Database: {pipeline_result['db_path']}")
    print(f"Report: {pipeline_result['report_path']}")
    print(f"Latest date: {pipeline_result['latest_date']}")


if __name__ == "__main__":
    main()
