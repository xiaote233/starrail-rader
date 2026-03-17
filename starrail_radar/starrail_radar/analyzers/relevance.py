from __future__ import annotations

from functools import lru_cache

from starrail_radar.config import get_config
from starrail_radar.knowledge_base import find_entity_by_request, load_knowledge_base


GENERIC_GAME_TOKENS = {"星穹铁道", "崩坏：星穹铁道", "崩坏星穹铁道"}


@lru_cache(maxsize=1)
def _knowledge_base():
    return load_knowledge_base(get_config())


def _find_entity_for_row(row: dict):
    kb = _knowledge_base()
    campaign_name = str(row.get("campaign_name") or "")
    if campaign_name:
        for entity in kb.entities:
            if entity.campaign_name == campaign_name:
                return entity

    context = " ".join(
        [
            str(row.get("source_keywords") or ""),
            str(row.get("source_title") or ""),
            str(row.get("content") or ""),
        ]
    )
    return find_entity_by_request(context, kb)


def classify_relevance(row: dict) -> tuple[str, float, str, str]:
    entity = _find_entity_for_row(row)
    if entity is None:
        return "", 0.2, "unknown", "No entity matched from campaign or content."

    entity_name = entity.canonical_name
    aliases = [entity.canonical_name, *entity.aliases, *entity.keyword_core]
    aliases = [item for item in aliases if item and item not in GENERIC_GAME_TOKENS]

    content = str(row.get("content") or "")
    title = str(row.get("source_title") or "")
    query = str(row.get("source_keywords") or "")
    event_key = str(row.get("event_key") or "")
    combined_text = f"{title} {content}"

    if any(alias in combined_text for alias in aliases):
        return entity_name, 1.0, "strong", "Entity name appears directly in title or content."

    related_stage_tokens = []
    for node in entity.event_nodes:
        if node.get("event_key") == event_key:
            related_stage_tokens.extend(node.get("keyword_suffixes") or [])
            related_stage_tokens.extend(node.get("query_templates") or [])
    if related_stage_tokens and any(token and token in combined_text for token in related_stage_tokens):
        return entity_name, 0.7, "medium", "Event-specific keywords appear in title or content."

    if any(alias in query for alias in aliases):
        return entity_name, 0.4, "weak", "Collected under entity-related query, but content/title has no direct entity mention."

    if row.get("campaign_name"):
        return entity_name, 0.3, "weak", "Attached to campaign context without direct entity mention."

    return entity_name, 0.2, "unknown", "Low-confidence entity linkage."
