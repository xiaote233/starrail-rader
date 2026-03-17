from __future__ import annotations

from starrail_radar.config import get_config
from starrail_radar.db import load_comments_for_date, load_daily_metrics
from starrail_radar.llm.report_writer import render_llm_daily_report


def main() -> None:
    config = get_config()
    all_metrics = load_daily_metrics(config.db_path, limit=180)
    if not all_metrics:
        raise RuntimeError(
            "No metrics found. Run `python -m starrail_radar.scripts.run_demo_pipeline` first."
        )

    latest_date = max(item["metric_date"] for item in all_metrics)
    latest_metrics = [item for item in all_metrics if item["metric_date"] == latest_date]
    latest_comments = load_comments_for_date(latest_date, config.db_path, limit=12)
    risk_comments = [item for item in latest_comments if item["risk_level"] in {"high", "critical"}]

    report_path = render_llm_daily_report(
        metric_date=latest_date,
        daily_metrics=latest_metrics,
        risk_comments=risk_comments,
        output_dir=config.report_dir,
        config=config,
    )
    print(f"LLM report written to: {report_path}")


if __name__ == "__main__":
    main()
