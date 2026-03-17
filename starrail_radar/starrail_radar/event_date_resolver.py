from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone

from starrail_radar.collection_jobs import BatchCollectionJob, EventNode
from starrail_radar.collectors.bilibili import BilibiliVideo, build_session, fetch_video_detail, search_video_ids_by_keyword
from starrail_radar.config import AppConfig
from starrail_radar.db import (
    insert_fact_candidates,
    replace_fact_sources,
    update_event_node_date,
    upsert_fact,
)
from starrail_radar.llm.deepseek_client import require_deepseek_client


OFFICIAL_OWNER_TOKENS = ["崩坏：星穹铁道", "星穹铁道", "米哈游", "HoYoverse", "hoyoverse"]


@dataclass
class EventDateCandidate:
    event_key: str
    event_title: str
    query: str
    candidate_date: str
    confidence: float
    source_url: str
    source_title: str
    source_type: str
    source_published_at: str
    metadata: dict


@dataclass
class EventDateResolutionResult:
    campaign_name: str
    entity_name: str
    confirmed_facts: list[dict]
    candidate_facts: list[dict]


def _timestamp_to_date(value: int) -> str:
    return datetime.fromtimestamp(int(value), tz=timezone.utc).astimezone().strftime("%Y-%m-%d")


def _score_video(entity_name: str, event: EventNode, video: BilibiliVideo, query: str) -> float:
    score = 0.0
    haystack = f"{video.title} {video.desc} {video.owner_name}".lower()
    if entity_name.lower() in haystack:
        score += 0.3
    if any(token.lower() in video.owner_name.lower() for token in OFFICIAL_OWNER_TOKENS):
        score += 0.3
    title_tokens = [event.title, *query.split()]
    overlap = sum(1 for token in title_tokens if token and token.lower() in haystack)
    score += min(overlap * 0.08, 0.3)
    if video.pubdate:
        score += 0.1
    return round(min(score, 0.98), 4)


def _candidate_from_video(entity_name: str, event: EventNode, query: str, video: BilibiliVideo) -> EventDateCandidate:
    candidate_date = _timestamp_to_date(video.pubdate) if video.pubdate else ""
    confidence = _score_video(entity_name, event, video, query)
    source_published_at = (
        datetime.fromtimestamp(video.pubdate, tz=timezone.utc).astimezone().isoformat()
        if video.pubdate
        else ""
    )
    return EventDateCandidate(
        event_key=event.event_key,
        event_title=event.title,
        query=query,
        candidate_date=candidate_date,
        confidence=confidence,
        source_url=video.url,
        source_title=video.title,
        source_type="bilibili_video",
        source_published_at=source_published_at,
        metadata={
            "bvid": video.bvid,
            "aid": video.aid,
            "owner_name": video.owner_name,
            "desc": video.desc,
            "query": query,
        },
    )


def _build_search_queries(entity_name: str, event: EventNode) -> list[str]:
    queries = []
    base_terms = [entity_name, "星穹铁道"]
    if "立绘" in event.title:
        queries.append(f"{entity_name} 立绘 星穹铁道")
    if "PV" in event.title or "pv" in event.title:
        queries.append(f"{entity_name} pv 星穹铁道")
    if "上线" in event.title or "实装" in event.title:
        queries.append(f"{entity_name} 上线 星穹铁道")
    if "技能" in event.title or "V1" in event.title or "V2" in event.title or "V3" in event.title:
        queries.append(f"{entity_name} 技能 星穹铁道")
    queries.append(" ".join(base_terms))
    return list(dict.fromkeys(queries))


def _search_candidates_for_event(entity_name: str, event: EventNode) -> list[EventDateCandidate]:
    session = build_session()
    candidates: list[EventDateCandidate] = []
    for query in _build_search_queries(entity_name, event):
        try:
            bvids = search_video_ids_by_keyword(query, max_pages=1, max_videos=3, session=session)
        except Exception:
            continue
        for bvid in bvids:
            try:
                video = fetch_video_detail(bvid, session=session)
            except Exception:
                continue
            candidates.append(_candidate_from_video(entity_name, event, query, video))
    unique: dict[tuple[str, str], EventDateCandidate] = {}
    for item in candidates:
        key = (item.event_key, item.source_url)
        if key not in unique or item.confidence > unique[key].confidence:
            unique[key] = item
    return sorted(unique.values(), key=lambda item: (-item.confidence, item.source_published_at))


def _choose_confirmed_candidate(
    entity_name: str,
    event: EventNode,
    candidates: list[EventDateCandidate],
    config: AppConfig,
) -> EventDateCandidate | None:
    if not candidates:
        return None

    top_candidates = candidates[:5]
    try:
        client, settings = require_deepseek_client(config)
    except Exception:
        return top_candidates[0] if top_candidates[0].confidence >= 0.45 else None

    payload = [
        {
            "index": index,
            "event_title": item.event_title,
            "candidate_date": item.candidate_date,
            "confidence": item.confidence,
            "source_title": item.source_title,
            "source_url": item.source_url,
            "owner_name": item.metadata.get("owner_name", ""),
        }
        for index, item in enumerate(top_candidates)
    ]
    response = client.chat.completions.create(
        model=settings.model,
        temperature=0,
        max_tokens=300,
        messages=[
            {
                "role": "system",
                "content": (
                    "你负责从候选来源中选择最适合作为角色宣传事件日期的证据。"
                    "只返回 JSON，格式为 {\"selected_index\": integer|null, \"reason\": string, \"confidence\": number}。"
                    "优先选择官方账号、标题与事件高度一致、日期明确的来源。"
                    "如果没有足够可信的来源，selected_index 返回 null。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"实体：{entity_name}\n事件：{event.title}\n候选来源：\n"
                    f"```json\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n```"
                ),
            },
        ],
    )
    content = (response.choices[0].message.content or "").strip()
    try:
        data = json.loads(content)
    except Exception:
        return top_candidates[0] if top_candidates[0].confidence >= 0.45 else None

    selected_index = data.get("selected_index")
    if selected_index is None:
        return top_candidates[0] if top_candidates[0].confidence >= 0.55 else None
    if isinstance(selected_index, int) and 0 <= selected_index < len(top_candidates):
        candidate = top_candidates[selected_index]
        if candidate.confidence >= 0.35:
            return candidate
    return None


def resolve_event_dates_for_job(
    entity_name: str,
    job: BatchCollectionJob,
    config: AppConfig,
) -> EventDateResolutionResult:
    candidate_records: list[dict] = []
    confirmed_records: list[dict] = []

    for event in job.events:
        candidates = _search_candidates_for_event(entity_name, event)
        if not candidates:
            continue

        candidate_records.extend(
            [
                {
                    "campaign_name": job.campaign_name,
                    "entity_name": entity_name,
                    "fact_key": f"event_date:{event.event_key}",
                    "candidate_value": item.candidate_date,
                    "value_type": "date",
                    "confidence": item.confidence,
                    "source_url": item.source_url,
                    "source_title": item.source_title,
                    "source_type": item.source_type,
                    "source_published_at": item.source_published_at,
                    "resolver": "bilibili_event_date_resolver",
                    "raw_evidence": json.dumps(item.metadata, ensure_ascii=False),
                    "review_status": "candidate",
                }
                for item in candidates
                if item.candidate_date
            ]
        )

        confirmed = _choose_confirmed_candidate(entity_name, event, candidates, config)
        if confirmed is None or not confirmed.candidate_date:
            continue

        fact_id = upsert_fact(
            {
                "campaign_name": job.campaign_name,
                "entity_name": entity_name,
                "fact_key": f"event_date:{event.event_key}",
                "fact_value": confirmed.candidate_date,
                "value_type": "date",
                "confidence": confirmed.confidence,
                "status": "confirmed",
                "resolver": "bilibili_event_date_resolver",
                "metadata": json.dumps(
                    {
                        "event_title": event.title,
                        "source_url": confirmed.source_url,
                        "source_title": confirmed.source_title,
                        "owner_name": confirmed.metadata.get("owner_name", ""),
                    },
                    ensure_ascii=False,
                ),
            },
            config.db_path,
        )
        replace_fact_sources(
            fact_id,
            [
                {
                    "source_url": confirmed.source_url,
                    "source_title": confirmed.source_title,
                    "source_type": confirmed.source_type,
                    "source_published_at": confirmed.source_published_at,
                    "metadata": json.dumps(confirmed.metadata, ensure_ascii=False),
                }
            ],
            config.db_path,
        )
        update_event_node_date(job.campaign_name, event.event_key, confirmed.candidate_date, config.db_path)
        event.event_date = confirmed.candidate_date
        confirmed_records.append(
            {
                "campaign_name": job.campaign_name,
                "entity_name": entity_name,
                "fact_key": f"event_date:{event.event_key}",
                "fact_value": confirmed.candidate_date,
                "confidence": confirmed.confidence,
                "source_url": confirmed.source_url,
                "source_title": confirmed.source_title,
            }
        )

    if candidate_records:
        insert_fact_candidates(candidate_records, config.db_path)

    return EventDateResolutionResult(
        campaign_name=job.campaign_name,
        entity_name=entity_name,
        confirmed_facts=confirmed_records,
        candidate_facts=candidate_records,
    )
