from __future__ import annotations

from starrail_radar.pipeline import run_demo_pipeline


def main() -> None:
    result = run_demo_pipeline()
    print("Demo pipeline completed.")
    print(f"Database: {result['db_path']}")
    print(f"Report: {result['report_path']}")
    print(f"Imported comments: {result['raw_post_count']}")
    print(f"Metric rows: {result['metric_row_count']}")
    print(f"Latest date: {result['latest_date']}")
    print(f"High risk comments on latest date: {result['high_risk_count_latest_date']}")
    print(f"Top topics on latest date: {result['top_topics_latest_date']}")


if __name__ == "__main__":
    main()
