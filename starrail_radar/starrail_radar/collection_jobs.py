from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from starrail_radar.collectors.bilibili import collect_comments_by_keyword
from starrail_radar.collectors.miyoushe import collect_posts_by_keyword
from starrail_radar.config import AppConfig
from starrail_radar.db import clear_all_data, init_db, upsert_event_nodes, upsert_raw_posts
from starrail_radar.pipeline import process_current_database


@dataclass
class CollectionTask:
    platform: str
    keyword: str
    campaign_name: str = ""
    event_key: str = ""
    max_pages: int = 1
    max_videos: int = 5
    max_posts: int = 5
    comments_per_video: int = 20
    comments_per_post: int = 10
    max_reply_pages: int = 2

    @classmethod
    def from_dict(cls, payload: dict) -> "CollectionTask":
        return cls(
            platform=str(payload.get("platform") or "bilibili"),
            keyword=str(payload.get("keyword") or "").strip(),
            campaign_name=str(payload.get("campaign_name") or "").strip(),
            event_key=str(payload.get("event_key") or "").strip(),
            max_pages=int(payload.get("max_pages") or 1),
            max_videos=int(payload.get("max_videos") or 5),
            max_posts=int(payload.get("max_posts") or payload.get("max_videos") or 5),
            comments_per_video=int(payload.get("comments_per_video") or 20),
            comments_per_post=int(payload.get("comments_per_post") or payload.get("comments_per_video") or 10),
            max_reply_pages=int(payload.get("max_reply_pages") or 2),
        )


@dataclass
class EventNode:
    campaign_name: str
    event_key: str
    title: str
    event_date: str = ""
    notes: str = ""
    tags: str = ""
    metadata: str = "{}"

    @classmethod
    def from_dict(cls, payload: dict) -> "EventNode":
        metadata = payload.get("metadata", "{}")
        if not isinstance(metadata, str):
            metadata = json.dumps(metadata, ensure_ascii=False)
        return cls(
            campaign_name=str(payload.get("campaign_name") or "").strip(),
            event_key=str(payload.get("event_key") or "").strip(),
            title=str(payload.get("title") or "").strip(),
            event_date=str(payload.get("event_date") or "").strip(),
            notes=str(payload.get("notes") or "").strip(),
            tags=str(payload.get("tags") or "").strip(),
            metadata=metadata,
        )


@dataclass
class BatchCollectionJob:
    campaign_name: str = ""
    reset_db: bool = False
    tasks: list[CollectionTask] = field(default_factory=list)
    events: list[EventNode] = field(default_factory=list)

    @classmethod
    def from_dict(cls, payload: dict) -> "BatchCollectionJob":
        campaign_name = str(payload.get("campaign_name") or "").strip()
        tasks = [CollectionTask.from_dict(item) for item in payload.get("tasks") or []]
        normalized_tasks = []
        for task in tasks:
            if not task.keyword:
                continue
            if campaign_name and not task.campaign_name:
                task.campaign_name = campaign_name
            normalized_tasks.append(task)

        events = [EventNode.from_dict(item) for item in payload.get("events") or []]
        normalized_events = []
        for event in events:
            if campaign_name and not event.campaign_name:
                event.campaign_name = campaign_name
            if event.campaign_name and event.event_key and event.title:
                normalized_events.append(event)

        return cls(
            campaign_name=campaign_name,
            reset_db=bool(payload.get("reset_db")),
            tasks=normalized_tasks,
            events=normalized_events,
        )

    def to_dict(self) -> dict:
        return {
            "campaign_name": self.campaign_name,
            "reset_db": self.reset_db,
            "tasks": [asdict(task) for task in self.tasks],
            "events": [asdict(event) for event in self.events],
        }


def load_batch_job_from_file(path: Path) -> BatchCollectionJob:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return BatchCollectionJob.from_dict(payload)


def _tag_records(records: list[dict], task: CollectionTask) -> list[dict]:
    tagged = []
    for record in records:
        item = dict(record)
        item["campaign_name"] = task.campaign_name
        item["event_key"] = task.event_key
        tagged.append(item)
    return tagged


def run_batch_collection(job: BatchCollectionJob, config: AppConfig) -> dict:
    init_db(config.db_path)
    if job.reset_db:
        clear_all_data(config.db_path)

    if job.events:
        upsert_event_nodes([asdict(item) for item in job.events], config.db_path)

    total_comments = 0
    task_summaries: list[dict] = []
    for task in job.tasks:
        if task.platform not in {"bilibili", "miyoushe"}:
            task_summaries.append(
                {
                    "platform": task.platform,
                    "keyword": task.keyword,
                    "campaign_name": task.campaign_name,
                    "event_key": task.event_key,
                    "status": "skipped",
                    "reason": "Unsupported platform in current version.",
                    "imported_comments": 0,
                    "videos_processed": 0,
                }
            )
            continue

        try:
            if task.platform == "bilibili":
                records, sources = collect_comments_by_keyword(
                    keyword=task.keyword,
                    max_pages=task.max_pages,
                    max_videos=task.max_videos,
                    comments_per_video=task.comments_per_video,
                    max_reply_pages=task.max_reply_pages,
                )
            else:
                records, sources = collect_posts_by_keyword(
                    keyword=task.keyword,
                    max_posts=task.max_posts,
                    comments_per_post=task.comments_per_post,
                    max_reply_pages=task.max_reply_pages,
                )
            tagged_records = _tag_records(records, task)
            if tagged_records:
                upsert_raw_posts(tagged_records, config.db_path)
            total_comments += len(tagged_records)
            task_summaries.append(
                {
                    "platform": task.platform,
                    "keyword": task.keyword,
                    "campaign_name": task.campaign_name,
                    "event_key": task.event_key,
                    "status": "completed" if tagged_records else "empty",
                    "imported_comments": len(tagged_records),
                    "videos_processed": len(sources),
                }
            )
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            task_summaries.append(
                {
                    "platform": task.platform,
                    "keyword": task.keyword,
                    "campaign_name": task.campaign_name,
                    "event_key": task.event_key,
                    "status": "failed",
                    "reason": str(exc),
                    "imported_comments": 0,
                    "videos_processed": 0,
                }
            )

    pipeline_result = process_current_database()
    return {
        "campaign_name": job.campaign_name,
        "total_comments_imported": total_comments,
        "task_summaries": task_summaries,
        "pipeline_result": pipeline_result,
    }
