from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from starrail_radar.collection_jobs import BatchCollectionJob, CollectionTask, EventNode
from starrail_radar.config import AppConfig
from starrail_radar.knowledge_base import KnowledgeEntity, find_entity_by_name, find_entity_by_request, load_knowledge_base
from starrail_radar.llm.deepseek_client import require_deepseek_client


JSON_BLOCK_RE = re.compile(r"```json\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)
STOPWORDS = {
    "请分析",
    "分析",
    "当前",
    "数据库",
    "相关",
    "热点议题",
    "风险点",
    "宣传效果",
    "讨论重心",
    "舆情变化",
    "重点关注",
    "自动生成",
    "舆情报表",
    "工作流程",
    "崩坏",
    "星穹铁道",
    "期间",
    "正式上线",
    "版本",
    "大版本",
    "角色",
}
PROJECT_GAME_TOKENS = ["星穹铁道", "崩坏：星穹铁道"]
OTHER_GAME_TOKENS = ["原神", "明日方舟", "鸣潮", "绝区零", "崩坏3"]

DEFAULT_STAGE_DEFINITIONS = [
    {
        "event_key": "visual_reveal",
        "title": "立绘公布",
        "patterns": ["立绘", "立绘公布", "角色立绘"],
        "keyword_suffixes": ["立绘", "角色立绘"],
    },
    {
        "event_key": "skill_v1",
        "title": "技能设计V1",
        "patterns": ["v1", "技能设计v1", "技能v1"],
        "keyword_suffixes": ["技能", "v1"],
    },
    {
        "event_key": "skill_v2",
        "title": "技能设计V2",
        "patterns": ["v2", "技能设计v2", "技能v2"],
        "keyword_suffixes": ["技能", "v2"],
    },
    {
        "event_key": "skill_v3",
        "title": "技能设计V3",
        "patterns": ["v3", "技能设计v3", "技能v3"],
        "keyword_suffixes": ["技能", "v3"],
    },
    {
        "event_key": "version_pv",
        "title": "大版本PV发布",
        "patterns": ["大版本pv", "版本pv", "前瞻"],
        "keyword_suffixes": ["版本 pv", "大版本 pv", "前瞻"],
    },
    {
        "event_key": "character_pv",
        "title": "角色PV发布",
        "patterns": ["角色pv", "pv发布", "角色PV", "PV发布"],
        "keyword_suffixes": ["pv", "角色 pv"],
    },
    {
        "event_key": "launch",
        "title": "正式上线",
        "patterns": ["正式上线", "上线", "实装"],
        "keyword_suffixes": ["上线", "实装"],
    },
]


@dataclass
class PlanningResult:
    user_request: str
    entity: str
    job: BatchCollectionJob
    config_path: Path | None
    planner_mode: str
    knowledge_source: str | None = None


def _extract_json(text: str) -> dict:
    match = JSON_BLOCK_RE.search(text)
    candidate = match.group(1) if match else text
    return json.loads(candidate)


def _extract_entity(user_request: str) -> str:
    direct_patterns = [
        r"(?:分析|关于)([\u4e00-\u9fff]{1,6})(?=从|相关|立绘|技能|PV|pv|正式上线|上线)",
        r"([\u4e00-\u9fff]{1,6})(?=从|相关|立绘|技能|PV|pv|正式上线|上线)",
    ]
    for pattern in direct_patterns:
        match = re.search(pattern, user_request)
        if match:
            candidate = re.sub(r"(从|相关|期间|阶段)+$", "", match.group(1).strip())
            if candidate and candidate not in STOPWORDS and "星穹铁道" not in candidate:
                return candidate

    tokens = re.findall(r"[\u4e00-\u9fff]{2,8}", user_request)
    for token in tokens:
        if token not in STOPWORDS and token not in {"米游社", "B站"}:
            return token
    return "目标角色"


def _detected_platforms(user_request: str, kb_platforms: list[str] | None = None) -> list[str]:
    platforms = []
    lowered = user_request.lower()
    if "b站" in user_request or "bilibili" in lowered:
        platforms.append("bilibili")
    if "米游社" in user_request:
        platforms.append("miyoushe")
    if not platforms and kb_platforms:
        platforms.extend(kb_platforms)
    if not platforms:
        platforms.append("bilibili")
    return list(dict.fromkeys(platforms))


def _build_tasks_from_stage_specs(
    *,
    entity: str,
    campaign_name: str,
    platforms: list[str],
    stage_specs: list[dict],
) -> tuple[list[EventNode], list[CollectionTask]]:
    events: list[EventNode] = []
    tasks: list[CollectionTask] = []
    for index, stage in enumerate(stage_specs, start=1):
        event_key = str(stage.get("event_key") or f"event_{index:02d}")
        title = str(stage.get("title") or f"{entity}事件{index}").strip()
        event_date = str(stage.get("event_date") or f"unknown-{index:02d}")
        suffixes = list(stage.get("keyword_suffixes") or [])
        query_templates = list(stage.get("query_templates") or [])
        collection = dict(stage.get("collection") or {})
        tags = str(stage.get("tags") or "auto_planned")
        events.append(
            EventNode(
                campaign_name=campaign_name,
                event_key=event_key,
                title=title if entity in title else f"{entity}{title}",
                event_date=event_date,
                notes="Auto-generated from natural-language request.",
                tags=tags,
            )
        )
        for platform in platforms:
            queries = query_templates or [" ".join(dict.fromkeys([entity, *suffixes, "星穹铁道"]))]
            for query in queries:
                if platform == "bilibili":
                    tasks.append(
                        CollectionTask(
                            platform=platform,
                            keyword=query,
                            campaign_name=campaign_name,
                            event_key=event_key,
                            max_pages=int(collection.get("max_pages") or 1),
                            max_videos=int(collection.get("max_videos") or 1),
                            comments_per_video=int(collection.get("comments_per_video") or 8),
                            max_reply_pages=int(collection.get("max_reply_pages") or 1),
                        )
                    )
                elif platform == "miyoushe":
                    miyoushe_queries = queries[:2]
                    if query not in miyoushe_queries:
                        continue
                    tasks.append(
                        CollectionTask(
                            platform=platform,
                            keyword=query,
                            campaign_name=campaign_name,
                            event_key=event_key,
                            max_posts=int(collection.get("max_posts") or 3),
                            comments_per_post=int(collection.get("comments_per_post") or 6),
                            max_reply_pages=int(collection.get("max_reply_pages") or 1),
                        )
                    )
    return events, tasks


def _plan_from_knowledge_entity(
    user_request: str,
    entity: KnowledgeEntity,
    *,
    reset_db: bool,
    kb_default_platforms: list[str] | None,
) -> PlanningResult:
    platforms = _detected_platforms(user_request, kb_default_platforms)
    requested_stage_specs = []
    lowered = user_request.lower()
    matched_indices: list[int] = []
    for index, node in enumerate(entity.event_nodes):
        haystacks = [node.get("title", ""), *node.get("keyword_suffixes", [])]
        if any(str(item).lower() in lowered for item in haystacks):
            requested_stage_specs.append(node)
            matched_indices.append(index)

    if ("从" in user_request and "到" in user_request) and len(matched_indices) >= 2:
        start_index = min(matched_indices)
        end_index = max(matched_indices)
        requested_stage_specs = entity.event_nodes[start_index : end_index + 1]

    if "v1-v3" in lowered or "v1到v3" in lowered or "v1-v2-v3" in lowered:
        skill_keys = {"skill_v1", "skill_v2", "skill_v3"}
        if not any(node.get("event_key") in skill_keys for node in requested_stage_specs):
            requested_stage_specs.extend(
                [node for node in entity.event_nodes if node.get("event_key") in skill_keys]
            )

    if requested_stage_specs:
        deduped = []
        seen_keys = set()
        for node in requested_stage_specs:
            event_key = node.get("event_key")
            if event_key in seen_keys:
                continue
            seen_keys.add(event_key)
            deduped.append(node)
        requested_stage_specs = deduped

    if not requested_stage_specs:
        requested_stage_specs = entity.event_nodes

    events, tasks = _build_tasks_from_stage_specs(
        entity=entity.canonical_name,
        campaign_name=entity.campaign_name or f"{entity.canonical_name}_campaign",
        platforms=platforms,
        stage_specs=requested_stage_specs,
    )
    job = BatchCollectionJob(
        campaign_name=entity.campaign_name or f"{entity.canonical_name}_campaign",
        reset_db=reset_db,
        tasks=tasks,
        events=events,
    )
    return PlanningResult(
        user_request=user_request,
        entity=entity.canonical_name,
        job=job,
        config_path=None,
        planner_mode="knowledge_base",
        knowledge_source=str(entity.source_path),
    )


def _fallback_plan_request(user_request: str, reset_db: bool, config: AppConfig) -> PlanningResult:
    kb = load_knowledge_base(config)
    matched_entity = find_entity_by_request(user_request, kb)
    if matched_entity is None:
        for entity in kb.entities:
            candidates = [entity.canonical_name, *entity.aliases, *entity.keyword_core]
            if any(candidate and candidate in user_request for candidate in candidates):
                matched_entity = entity
                break
    if matched_entity is None:
        extracted_entity = _extract_entity(user_request)
        matched_entity = find_entity_by_name(extracted_entity, kb)
    if matched_entity is not None:
        return _plan_from_knowledge_entity(
            user_request,
            matched_entity,
            reset_db=reset_db,
            kb_default_platforms=kb.game_context.get("default_platforms", []),
        )

    entity = _extract_entity(user_request)
    platforms = _detected_platforms(user_request, kb.game_context.get("default_platforms", []))
    lowered_request = user_request.lower()
    requested_stages = []
    for stage in DEFAULT_STAGE_DEFINITIONS:
        if any(pattern.lower() in lowered_request for pattern in stage["patterns"]):
            requested_stages.append(stage)

    if not requested_stages:
        requested_stages = [
            DEFAULT_STAGE_DEFINITIONS[0],
            DEFAULT_STAGE_DEFINITIONS[4],
            DEFAULT_STAGE_DEFINITIONS[5],
            DEFAULT_STAGE_DEFINITIONS[6],
        ]

    campaign_name = f"{entity}_campaign"
    events, tasks = _build_tasks_from_stage_specs(
        entity=entity,
        campaign_name=campaign_name,
        platforms=platforms,
        stage_specs=requested_stages,
    )
    if not tasks:
        tasks.append(
            CollectionTask(
                platform="bilibili",
                keyword=f"{entity} 星穹铁道",
                campaign_name=campaign_name,
                event_key="general_discussion",
                max_pages=1,
                max_videos=1,
                comments_per_video=8,
                max_reply_pages=1,
            )
        )
        events.append(
            EventNode(
                campaign_name=campaign_name,
                event_key="general_discussion",
                title=f"{entity}综合讨论",
                event_date="unknown-00",
                notes="Fallback event generated automatically.",
                tags="auto_planned",
            )
        )

    job = BatchCollectionJob(
        campaign_name=campaign_name,
        reset_db=reset_db,
        tasks=tasks,
        events=events,
    )
    return PlanningResult(
        user_request=user_request,
        entity=entity,
        job=job,
        config_path=None,
        planner_mode="fallback",
        knowledge_source=None,
    )


def plan_collection_job_from_request(
    user_request: str,
    config: AppConfig,
    *,
    reset_db: bool = True,
) -> PlanningResult:
    fallback_result = _fallback_plan_request(user_request, reset_db=reset_db, config=config)
    if fallback_result.planner_mode == "knowledge_base":
        return fallback_result

    try:
        client, settings = require_deepseek_client(config)
    except Exception:
        return fallback_result

    response = client.chat.completions.create(
        model=settings.model,
        temperature=0,
        max_tokens=900,
        messages=[
            {
                "role": "system",
                "content": (
                    "你负责把游戏角色舆情分析需求转换成采集计划 JSON。"
                    "当前真实可执行的平台只有 bilibili，因此 tasks 里的 platform 只能填 bilibili。"
                    "只返回 JSON。"
                    "Schema: {"
                    "\"entity\": string, "
                    "\"campaign_name\": string, "
                    "\"events\": [{\"event_key\": string, \"title\": string, \"event_date\": string, \"notes\": string, \"tags\": string}], "
                    "\"tasks\": [{\"platform\": string, \"keyword\": string, \"event_key\": string, \"max_pages\": integer, \"max_videos\": integer, \"comments_per_video\": integer, \"max_reply_pages\": integer}]"
                    "}."
                    "如果用户没有给出精确日期，event_date 允许空字符串。"
                    "如果用户提到多个宣传节点，必须拆成多个事件。"
                    "关键词必须保留《崩坏：星穹铁道》语境，不能切换到其他游戏。"
                ),
            },
            {"role": "user", "content": user_request},
        ],
    )
    content = (response.choices[0].message.content or "").strip()

    try:
        payload = _extract_json(content)
    except Exception:
        return fallback_result

    entity = str(payload.get("entity") or fallback_result.entity).strip() or fallback_result.entity
    campaign_name = str(payload.get("campaign_name") or f"{entity}_campaign").strip() or f"{entity}_campaign"

    tasks: list[CollectionTask] = []
    for item in payload.get("tasks") or []:
        task = CollectionTask.from_dict(
            {
                "platform": item.get("platform") or "bilibili",
                "keyword": item.get("keyword") or f"{entity} 星穹铁道",
                "campaign_name": campaign_name,
                "event_key": item.get("event_key") or "",
                "max_pages": item.get("max_pages") or 1,
                "max_videos": item.get("max_videos") or 1,
                "comments_per_video": item.get("comments_per_video") or 8,
                "max_reply_pages": item.get("max_reply_pages") or 1,
            }
        )
        if task.platform == "bilibili" and task.keyword:
            tasks.append(task)

    events: list[EventNode] = []
    for item in payload.get("events") or []:
        node = EventNode.from_dict(
            {
                "campaign_name": campaign_name,
                "event_key": item.get("event_key") or "",
                "title": item.get("title") or "",
                "event_date": item.get("event_date") or "",
                "notes": item.get("notes") or "Auto-generated from natural-language request.",
                "tags": item.get("tags") or "auto_planned",
            }
        )
        if node.event_key and node.title:
            events.append(node)

    if not tasks or not any(entity in task.keyword for task in tasks):
        return fallback_result
    if not any(any(token in task.keyword for token in PROJECT_GAME_TOKENS) for task in tasks):
        return fallback_result
    if any(any(token in task.keyword for token in OTHER_GAME_TOKENS) for task in tasks):
        return fallback_result
    if not events:
        return fallback_result

    job = BatchCollectionJob(
        campaign_name=campaign_name,
        reset_db=reset_db,
        tasks=tasks,
        events=events,
    )
    return PlanningResult(
        user_request=user_request,
        entity=entity,
        job=job,
        config_path=None,
        planner_mode="llm",
        knowledge_source=None,
    )


def save_planning_result(result: PlanningResult, config: AppConfig) -> Path:
    generated_dir = config.config_dir / "generated"
    generated_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = generated_dir / f"auto_plan_{timestamp}.json"
    payload = result.job.to_dict()
    payload["_planner_mode"] = result.planner_mode
    payload["_knowledge_source"] = result.knowledge_source
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
