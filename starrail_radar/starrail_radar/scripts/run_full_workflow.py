from __future__ import annotations

import argparse
import sys

from starrail_radar.config import ensure_directories, get_config
from starrail_radar.workflow_runner import run_full_workflow_from_request


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Run the full workflow from a natural-language request.")
    parser.add_argument("--request", default="", help="Natural-language workflow request.")
    parser.add_argument("--keep-db", action="store_true", help="Do not reset the database before collecting.")
    parser.add_argument("--no-save-config", action="store_true", help="Do not save the auto-generated config file.")
    args = parser.parse_args()

    user_request = args.request.strip()
    if not user_request:
        user_request = input("请输入你的舆情工作流需求: ").strip()
    if not user_request:
        raise RuntimeError("未提供工作流需求。")

    config = ensure_directories(get_config())
    result = run_full_workflow_from_request(
        user_request=user_request,
        config=config,
        reset_db=not args.keep_db,
        save_generated_config=not args.no_save_config,
    )

    print("Full workflow completed.")
    print(f"Planner mode: {result.planning.planner_mode}")
    print(f"Entity: {result.planning.entity}")
    print(f"Campaign: {result.planning.job.campaign_name}")
    if result.generated_config_path:
        print(f"Generated config: {result.generated_config_path}")
    if result.resolution_result is not None:
        print(f"Resolved facts: {len(result.resolution_result.confirmed_facts)} confirmed / "
              f"{len(result.resolution_result.candidate_facts)} candidates")
    print(f"Imported comments: {result.collection_result['total_comments_imported']}")
    if result.saved_report_path is not None:
        print(f"Saved analysis report: {result.saved_report_path}")
    print(f"Report path: {result.collection_result['pipeline_result']['report_path']}")
    print(result.analysis_result.markdown_report)


if __name__ == "__main__":
    main()
