from __future__ import annotations

from dataclasses import asdict, dataclass, field


SUPPORTED_PLATFORMS = {
    "miyoushe",
    "bilibili",
    "weibo",
    "tieba",
    "nga",
    "all",
}

SUPPORTED_ANALYSIS_MODES = {
    "trend",
    "topic",
    "risk",
    "sentiment",
    "campaign_effect",
    "comparison",
    "summary",
}


@dataclass
class AnalysisRequest:
    raw_request: str
    objective: str
    date_start: str | None = None
    date_end: str | None = None
    platforms: list[str] = field(default_factory=lambda: ["all"])
    keywords: list[str] = field(default_factory=list)
    analysis_modes: list[str] = field(default_factory=lambda: ["summary", "trend", "topic", "risk"])
    report_style: str = "report"
    report_title: str = "AI Sentiment Analysis"
    comment_limit: int = 200
    campaign_name: str | None = None
    event_keys: list[str] = field(default_factory=list)

    def normalized_platforms(self) -> list[str]:
        platforms = [item for item in self.platforms if item in SUPPORTED_PLATFORMS]
        if not platforms:
            return ["all"]
        if "all" in platforms:
            return ["all"]
        return platforms

    def normalized_modes(self) -> list[str]:
        modes = [item for item in self.analysis_modes if item in SUPPORTED_ANALYSIS_MODES]
        if not modes:
            return ["summary", "trend", "topic", "risk"]
        return modes

    def normalized_event_keys(self) -> list[str]:
        return [item for item in self.event_keys if item]

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["platforms"] = self.normalized_platforms()
        payload["analysis_modes"] = self.normalized_modes()
        payload["event_keys"] = self.normalized_event_keys()
        return payload
