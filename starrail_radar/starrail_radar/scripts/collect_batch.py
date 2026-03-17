from __future__ import annotations

import argparse
import sys
from pathlib import Path

from starrail_radar.collection_jobs import load_batch_job_from_file, run_batch_collection
from starrail_radar.config import ensure_directories, get_config


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Run a batch collection job from a JSON config file.")
    parser.add_argument("--config", required=True, help="Path to a batch collection JSON config file.")
    args = parser.parse_args()

    config = ensure_directories(get_config())
    job = load_batch_job_from_file(Path(args.config))
    result = run_batch_collection(job, config)

    print("Batch collection completed.")
    print(f"Campaign: {result['campaign_name']}")
    print(f"Imported comments: {result['total_comments_imported']}")
    print(f"Latest date: {result['pipeline_result']['latest_date']}")
    print(f"Report: {result['pipeline_result']['report_path']}")
    for item in result["task_summaries"]:
        print(
            f"- {item['platform']} | {item['keyword']} | {item['status']} | "
            f"videos={item['videos_processed']} | comments={item['imported_comments']}"
        )


if __name__ == "__main__":
    main()
