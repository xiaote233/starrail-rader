from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from starrail_radar.assistant.workflow import run_analysis_assistant
from starrail_radar.collection_jobs import BatchCollectionJob, EventNode, run_batch_collection
from starrail_radar.collectors.bilibili import collect_comments_by_keyword
from starrail_radar.collectors.miyoushe import collect_posts_by_keyword
from starrail_radar.config import ensure_directories, get_config
from starrail_radar.db import (
    clear_all_data,
    load_analysis_records,
    load_fact_candidates,
    load_facts,
    load_fact_sources,
    init_db,
    load_database_overview,
    load_event_nodes,
    upsert_event_nodes,
    upsert_raw_posts,
)
from starrail_radar.event_date_resolver import resolve_event_dates_for_job
from starrail_radar.knowledge_base import find_entity_by_request, load_knowledge_base
from starrail_radar.planner import plan_collection_job_from_request
from starrail_radar.pipeline import process_current_database
from starrail_radar.workflow_runner import run_full_workflow_from_request


app = FastAPI(title="Starrail Radar API", version="0.1.0")


def _frontend_dist_dir() -> Path:
    return get_config().project_root / "frontend" / "dist"


def _frontend_index_file() -> Path:
    return _frontend_dist_dir() / "index.html"


assets_dir = _frontend_dist_dir() / "assets"
if assets_dir.exists():
    app.mount("/assets", StaticFiles(directory=assets_dir), name="frontend-assets")


class BilibiliCollectRequest(BaseModel):
    keyword: str
    campaign_name: str = ""
    event_key: str = ""
    max_pages: int = 1
    max_videos: int = 5
    comments_per_video: int = 20
    max_reply_pages: int = 2
    reset_db: bool = False


class MiyousheCollectRequest(BaseModel):
    keyword: str
    campaign_name: str = ""
    event_key: str = ""
    max_posts: int = 5
    comments_per_post: int = 10
    max_reply_pages: int = 2
    reset_db: bool = False


class BatchCollectionRequest(BaseModel):
    campaign_name: str = ""
    reset_db: bool = False
    tasks: list[dict[str, Any]] = Field(default_factory=list)
    events: list[dict[str, Any]] = Field(default_factory=list)


class EventNodeRequest(BaseModel):
    campaign_name: str
    event_key: str
    title: str
    event_date: str
    notes: str = ""
    tags: str = ""
    metadata: dict[str, Any] | str = Field(default_factory=dict)


class AnalyzeRequest(BaseModel):
    user_request: str


class FullWorkflowRequest(BaseModel):
    user_request: str
    reset_db: bool = True
    save_generated_config: bool = True
    resolve_event_dates: bool = True


@app.on_event("startup")
def startup() -> None:
    config = ensure_directories(get_config())
    init_db(config.db_path)


def _prepared_config():
    config = ensure_directories(get_config())
    init_db(config.db_path)
    return config


@app.get("/health")
def health() -> dict[str, Any]:
    config = _prepared_config()
    return {
        "status": "ok",
        "database": str(config.db_path),
        "overview": load_database_overview(config.db_path),
    }


@app.get("/overview")
def overview() -> dict[str, Any]:
    config = _prepared_config()
    kb = load_knowledge_base(config)
    return {
        "overview": load_database_overview(config.db_path),
        "events": load_event_nodes(config.db_path),
        "knowledge_summary": {
            "entities": [entity.canonical_name for entity in kb.entities],
            "companies": [item.get("canonical_name") for item in kb.companies],
            "industry_docs": [item.get("domain") for item in kb.industry_docs],
        },
    }


@app.get("/knowledge/summary")
def knowledge_summary() -> dict[str, Any]:
    config = _prepared_config()
    kb = load_knowledge_base(config)
    return {
        "game_context": kb.game_context,
        "entities": [
            {
                "canonical_name": entity.canonical_name,
                "aliases": entity.aliases,
                "campaign_name": entity.campaign_name,
                "event_count": len(entity.event_nodes),
                "source_path": str(entity.source_path),
            }
            for entity in kb.entities
        ],
        "companies": kb.companies,
        "industry_docs": kb.industry_docs,
    }


@app.get("/knowledge/match")
def knowledge_match(user_request: str) -> dict[str, Any]:
    config = _prepared_config()
    kb = load_knowledge_base(config)
    entity = find_entity_by_request(user_request, kb)
    return {
        "user_request": user_request,
        "matched_entity": None
        if entity is None
        else {
            "canonical_name": entity.canonical_name,
            "aliases": entity.aliases,
            "campaign_name": entity.campaign_name,
            "source_path": str(entity.source_path),
        },
    }


@app.get("/events")
def get_events(campaign_name: str | None = None) -> dict[str, Any]:
    config = _prepared_config()
    return {"events": load_event_nodes(config.db_path, campaign_name=campaign_name)}


@app.get("/facts")
def get_facts(
    campaign_name: str | None = None,
    entity_name: str | None = None,
) -> dict[str, Any]:
    config = _prepared_config()
    facts = load_facts(config.db_path, campaign_name=campaign_name, entity_name=entity_name)
    enriched = []
    for item in facts:
        enriched.append({**item, "sources": load_fact_sources(item["id"], config.db_path)})
    return {"facts": enriched}


@app.get("/records")
def get_records(
    campaign_name: str | None = None,
    platform: str | None = None,
    relevance: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 200,
) -> dict[str, Any]:
    config = _prepared_config()
    platforms = [platform] if platform and platform != "all" else None
    records = load_analysis_records(
        config.db_path,
        date_start=start_date,
        date_end=end_date,
        platforms=platforms,
        campaign_name=campaign_name or None,
        limit=limit,
    )
    if relevance and relevance != "all":
        records = [r for r in records if r.get("relevance_label") == relevance]
    return {"records": records}


@app.get("/fact-candidates")
def get_fact_candidates(
    campaign_name: str | None = None,
    entity_name: str | None = None,
    fact_key: str | None = None,
) -> dict[str, Any]:
    config = _prepared_config()
    return {
        "candidates": load_fact_candidates(
            config.db_path,
            campaign_name=campaign_name,
            entity_name=entity_name,
            fact_key=fact_key,
        )
    }


@app.post("/events")
def post_events(payload: list[EventNodeRequest]) -> dict[str, Any]:
    config = _prepared_config()
    records = []
    for item in payload:
        node = EventNode.from_dict(item.model_dump())
        records.append(
            {
                "campaign_name": node.campaign_name,
                "event_key": node.event_key,
                "title": node.title,
                "event_date": node.event_date,
                "notes": node.notes,
                "tags": node.tags,
                "metadata": node.metadata,
            }
        )
    upsert_event_nodes(records, config.db_path)
    return {"events": load_event_nodes(config.db_path)}


@app.post("/collect/bilibili")
def collect_bilibili(payload: BilibiliCollectRequest) -> dict[str, Any]:
    config = _prepared_config()
    if payload.reset_db:
        clear_all_data(config.db_path)

    records, videos = collect_comments_by_keyword(
        keyword=payload.keyword,
        max_pages=payload.max_pages,
        max_videos=payload.max_videos,
        comments_per_video=payload.comments_per_video,
        max_reply_pages=payload.max_reply_pages,
    )
    tagged_records = []
    for record in records:
        item = dict(record)
        item["campaign_name"] = payload.campaign_name
        item["event_key"] = payload.event_key
        tagged_records.append(item)
    upsert_raw_posts(tagged_records, config.db_path)
    pipeline_result = process_current_database()
    return {
        "keyword": payload.keyword,
        "videos_processed": len(videos),
        "comments_imported": len(tagged_records),
        "pipeline_result": pipeline_result,
    }


@app.post("/collect/miyoushe")
def collect_miyoushe(payload: MiyousheCollectRequest) -> dict[str, Any]:
    config = _prepared_config()
    if payload.reset_db:
        clear_all_data(config.db_path)

    records, posts = collect_posts_by_keyword(
        keyword=payload.keyword,
        max_posts=payload.max_posts,
        comments_per_post=payload.comments_per_post,
        max_reply_pages=payload.max_reply_pages,
    )
    tagged_records = []
    for record in records:
        item = dict(record)
        item["campaign_name"] = payload.campaign_name
        item["event_key"] = payload.event_key
        tagged_records.append(item)
    upsert_raw_posts(tagged_records, config.db_path)
    pipeline_result = process_current_database()
    return {
        "keyword": payload.keyword,
        "posts_processed": len(posts),
        "comments_imported": len(tagged_records),
        "pipeline_result": pipeline_result,
    }


@app.post("/collect/batch")
def collect_batch(payload: BatchCollectionRequest) -> dict[str, Any]:
    config = _prepared_config()
    job = BatchCollectionJob.from_dict(payload.model_dump())
    return run_batch_collection(job, config)


@app.post("/analyze/request")
def analyze_request(payload: AnalyzeRequest) -> dict[str, Any]:
    config = _prepared_config()
    result = run_analysis_assistant(payload.user_request, config)
    return {
        "request": result.request.to_dict(),
        "snapshot": result.snapshot,
        "markdown_report": result.markdown_report,
    }


@app.post("/workflow/full")
def workflow_full(payload: FullWorkflowRequest) -> dict[str, Any]:
    config = _prepared_config()
    result = run_full_workflow_from_request(
        payload.user_request,
        config,
        reset_db=payload.reset_db,
        save_generated_config=payload.save_generated_config,
        resolve_event_dates=payload.resolve_event_dates,
    )
    return {
        "planning": {
            "entity": result.planning.entity,
            "planner_mode": result.planning.planner_mode,
            "knowledge_source": result.planning.knowledge_source,
            "job": result.planning.job.to_dict(),
            "generated_config_path": str(result.generated_config_path) if result.generated_config_path else None,
        },
        "resolution_result": None
        if result.resolution_result is None
        else {
            "campaign_name": result.resolution_result.campaign_name,
            "entity_name": result.resolution_result.entity_name,
            "confirmed_facts": result.resolution_result.confirmed_facts,
            "candidate_count": len(result.resolution_result.candidate_facts),
        },
        "collection_result": result.collection_result,
        "analysis_result": {
            "request": result.analysis_result.request.to_dict(),
            "snapshot": result.analysis_result.snapshot,
            "markdown_report": result.analysis_result.markdown_report,
            "saved_report_path": str(result.saved_report_path) if result.saved_report_path else None,
        },
    }


@app.post("/resolve/event-dates")
def resolve_event_dates(payload: FullWorkflowRequest) -> dict[str, Any]:
    config = _prepared_config()
    planning = plan_collection_job_from_request(payload.user_request, config, reset_db=False)
    result = resolve_event_dates_for_job(planning.entity, planning.job, config)
    return {
        "planning": {
            "entity": planning.entity,
            "planner_mode": planning.planner_mode,
            "knowledge_source": planning.knowledge_source,
            "job": planning.job.to_dict(),
        },
        "resolution_result": {
            "campaign_name": result.campaign_name,
            "entity_name": result.entity_name,
            "confirmed_facts": result.confirmed_facts,
            "candidate_count": len(result.candidate_facts),
        },
    }


@app.get("/", include_in_schema=False)
def frontend_index():
    index_file = _frontend_index_file()
    if not index_file.exists():
        return {
            "status": "frontend_build_missing",
            "message": "Frontend build not found. Run `npm run build` in `starrail_radar/frontend` first.",
            "api_docs_hint": "Use /overview, /records, /events and /facts for API access.",
        }
    return FileResponse(index_file)


@app.get("/{full_path:path}", include_in_schema=False)
def frontend_spa(full_path: str):
    dist_dir = _frontend_dist_dir()
    index_file = _frontend_index_file()
    if not index_file.exists():
        return {
            "status": "frontend_build_missing",
            "message": "Frontend build not found. Run `npm run build` in `starrail_radar/frontend` first.",
        }

    candidate = (dist_dir / full_path).resolve()
    try:
        candidate.relative_to(dist_dir.resolve())
    except ValueError:
        return FileResponse(index_file)

    if candidate.exists() and candidate.is_file():
        return FileResponse(candidate)
    return FileResponse(index_file)
