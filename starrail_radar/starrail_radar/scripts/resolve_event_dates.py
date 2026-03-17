from __future__ import annotations

import argparse
import json
import sys

from starrail_radar.config import ensure_directories, get_config
from starrail_radar.event_date_resolver import resolve_event_dates_for_job
from starrail_radar.knowledge_base import find_entity_by_request, load_knowledge_base
from starrail_radar.planner import plan_collection_job_from_request


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Resolve event dates from network sources and store facts.")
    parser.add_argument("--request", default="", help="Natural-language request for planning event resolution.")
    args = parser.parse_args()

    user_request = args.request.strip()
    if not user_request:
        user_request = input("请输入要解析事件日期的需求: ").strip()
    if not user_request:
        raise RuntimeError("未提供解析需求。")

    config = ensure_directories(get_config())
    planning = plan_collection_job_from_request(user_request, config, reset_db=False)
    result = resolve_event_dates_for_job(planning.entity, planning.job, config)
    print(json.dumps(
        {
            "entity": planning.entity,
            "campaign_name": result.campaign_name,
            "confirmed_facts": result.confirmed_facts,
            "candidate_count": len(result.candidate_facts),
        },
        ensure_ascii=False,
        indent=2,
    ))


if __name__ == "__main__":
    main()
