from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from starrail_radar.assistant.models import AnalysisRequest
from starrail_radar.assistant.workflow import AssistantResult, run_analysis_from_request
from starrail_radar.collection_jobs import run_batch_collection
from starrail_radar.config import AppConfig, ensure_directories, get_config
from starrail_radar.event_date_resolver import EventDateResolutionResult, resolve_event_dates_for_job
from starrail_radar.planner import PlanningResult, plan_collection_job_from_request, save_planning_result


@dataclass
class FullWorkflowResult:
    planning: PlanningResult
    resolution_result: EventDateResolutionResult | None
    collection_result: dict
    analysis_result: AssistantResult
    generated_config_path: Path | None
    saved_report_path: Path | None


def build_analysis_request_from_plan(user_request: str, planning: PlanningResult) -> AnalysisRequest:
    keywords = sorted({planning.entity, *[task.keyword.split()[0] for task in planning.job.tasks if task.keyword]})
    platforms = sorted({task.platform for task in planning.job.tasks}) or ["all"]
    event_keys = [event.event_key for event in planning.job.events]
    return AnalysisRequest(
        raw_request=user_request,
        objective=user_request,
        platforms=platforms,
        keywords=keywords,
        analysis_modes=["summary", "trend", "topic", "risk", "campaign_effect", "comparison"],
        report_style="campaign_report",
        report_title=f"{planning.entity}宣传链路舆情分析报告",
        comment_limit=2000,
        campaign_name=planning.job.campaign_name,
        event_keys=event_keys,
    )


def run_full_workflow_from_request(
    user_request: str,
    config: AppConfig | None = None,
    *,
    reset_db: bool = True,
    save_generated_config: bool = True,
    resolve_event_dates: bool = True,
) -> FullWorkflowResult:
    config = ensure_directories(config or get_config())
    planning = plan_collection_job_from_request(user_request, config, reset_db=reset_db)
    resolution_result = None
    if resolve_event_dates and planning.job.events:
        resolution_result = resolve_event_dates_for_job(planning.entity, planning.job, config)
    generated_config_path = save_planning_result(planning, config) if save_generated_config else None
    planning.config_path = generated_config_path

    collection_result = run_batch_collection(planning.job, config)
    analysis_request = build_analysis_request_from_plan(user_request, planning)
    analysis_result = run_analysis_from_request(analysis_request, config)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_campaign = planning.job.campaign_name or planning.entity
    saved_report_path = config.report_dir / f"campaign_report_{safe_campaign}_{timestamp}.md"
    saved_report_path.write_text(analysis_result.markdown_report, encoding="utf-8")

    return FullWorkflowResult(
        planning=planning,
        resolution_result=resolution_result,
        collection_result=collection_result,
        analysis_result=analysis_result,
        generated_config_path=generated_config_path,
        saved_report_path=saved_report_path,
    )
