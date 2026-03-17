from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from starrail_radar.config import AppConfig


@dataclass(frozen=True)
class KnowledgeEntity:
    canonical_name: str
    aliases: list[str]
    game: str
    company: str
    description: str
    keyword_core: list[str]
    campaign_name: str
    event_nodes: list[dict]
    source_path: Path


@dataclass(frozen=True)
class KnowledgeBase:
    game_context: dict
    entities: list[KnowledgeEntity]
    companies: list[dict]
    industry_docs: list[dict]


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_knowledge_base(config: AppConfig) -> KnowledgeBase:
    game_context_path = config.knowledge_dir / "game_context.json"
    entities_dir = config.knowledge_dir / "entities"
    companies_dir = config.knowledge_dir / "companies"
    industry_dir = config.knowledge_dir / "industry"

    game_context = _read_json(game_context_path) if game_context_path.exists() else {}

    entities = []
    if entities_dir.exists():
        for path in sorted(entities_dir.glob("*.json")):
            payload = _read_json(path)
            entities.append(
                KnowledgeEntity(
                    canonical_name=str(payload.get("canonical_name") or "").strip(),
                    aliases=list(payload.get("aliases") or []),
                    game=str(payload.get("game") or "").strip(),
                    company=str(payload.get("company") or "").strip(),
                    description=str(payload.get("description") or "").strip(),
                    keyword_core=list(payload.get("keyword_core") or []),
                    campaign_name=str(payload.get("campaign_name") or "").strip(),
                    event_nodes=list(payload.get("event_nodes") or []),
                    source_path=path,
                )
            )

    companies = []
    if companies_dir.exists():
        for path in sorted(companies_dir.glob("*.json")):
            payload = _read_json(path)
            payload["_source_path"] = str(path)
            companies.append(payload)

    industry_docs = []
    if industry_dir.exists():
        for path in sorted(industry_dir.glob("*.json")):
            payload = _read_json(path)
            payload["_source_path"] = str(path)
            industry_docs.append(payload)

    return KnowledgeBase(
        game_context=game_context,
        entities=entities,
        companies=companies,
        industry_docs=industry_docs,
    )


def find_entity_by_request(user_request: str, kb: KnowledgeBase) -> KnowledgeEntity | None:
    normalized_request = user_request.lower()
    best_entity: KnowledgeEntity | None = None
    best_score = 0
    for entity in kb.entities:
        score = 0
        candidates = [entity.canonical_name, *entity.aliases, *entity.keyword_core]
        for candidate in candidates:
            candidate = candidate.strip()
            if not candidate:
                continue
            if candidate.lower() in normalized_request:
                score += 2 if candidate == entity.canonical_name else 1
        if score > best_score:
            best_entity = entity
            best_score = score
    return best_entity


def find_entity_by_name(name: str, kb: KnowledgeBase) -> KnowledgeEntity | None:
    normalized = name.strip().lower()
    if not normalized:
        return None
    for entity in kb.entities:
        if entity.canonical_name.lower() == normalized:
            return entity
        if any(alias.lower() == normalized for alias in entity.aliases):
            return entity
        if any(keyword.lower() == normalized for keyword in entity.keyword_core):
            return entity
    return None
