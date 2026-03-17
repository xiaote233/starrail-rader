from __future__ import annotations

import argparse
import sys

from starrail_radar.collectors.bilibili import collect_comments_by_keyword
from starrail_radar.config import ensure_directories, get_config
from starrail_radar.db import clear_all_data, init_db, upsert_raw_posts
from starrail_radar.pipeline import process_current_database


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Collect real Bilibili comments by keyword.")
    parser.add_argument("--keyword", required=True, help="Search keyword, for example: 火花 星穹铁道")
    parser.add_argument("--campaign-name", default="", help="Optional campaign name for grouping records.")
    parser.add_argument("--event-key", default="", help="Optional event key for grouping records.")
    parser.add_argument("--max-pages", type=int, default=1, help="How many search result pages to scan.")
    parser.add_argument("--max-videos", type=int, default=5, help="How many videos to collect from.")
    parser.add_argument("--comments-per-video", type=int, default=20, help="How many comments to keep per video.")
    parser.add_argument("--max-reply-pages", type=int, default=2, help="How many comment pages to fetch per video.")
    parser.add_argument(
        "--reset-db",
        action="store_true",
        help="Clear current database before writing the newly collected records.",
    )
    args = parser.parse_args()

    config = ensure_directories(get_config())
    init_db(config.db_path)
    if args.reset_db:
        clear_all_data(config.db_path)

    records, videos = collect_comments_by_keyword(
        keyword=args.keyword,
        max_pages=args.max_pages,
        max_videos=args.max_videos,
        comments_per_video=args.comments_per_video,
        max_reply_pages=args.max_reply_pages,
    )
    if not records:
        raise RuntimeError("No comments were collected. Try widening the keyword or increasing max_videos.")

    tagged_records = []
    for record in records:
        item = dict(record)
        item["campaign_name"] = args.campaign_name
        item["event_key"] = args.event_key
        tagged_records.append(item)

    upsert_raw_posts(tagged_records, config.db_path)
    pipeline_result = process_current_database()

    print("Bilibili collection completed.")
    print(f"Keyword: {args.keyword}")
    print(f"Campaign: {args.campaign_name}")
    print(f"Event key: {args.event_key}")
    print(f"Videos processed: {len(videos)}")
    print(f"Comments imported: {len(tagged_records)}")
    print(f"Database: {pipeline_result['db_path']}")
    print(f"Report: {pipeline_result['report_path']}")
    print(f"Latest date: {pipeline_result['latest_date']}")


if __name__ == "__main__":
    main()
