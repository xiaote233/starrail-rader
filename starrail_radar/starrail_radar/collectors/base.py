from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CollectionSummary:
    platform: str
    keyword: str
    video_count: int
    comment_count: int
