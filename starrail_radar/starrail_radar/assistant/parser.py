from __future__ import annotations

import json
import re

from starrail_radar.assistant.models import AnalysisRequest, SUPPORTED_ANALYSIS_MODES, SUPPORTED_PLATFORMS
from starrail_radar.config import AppConfig
from starrail_radar.llm.deepseek_client import require_deepseek_client


JSON_BLOCK_RE = re.compile(r"```json\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)
DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
CHINESE_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]{2,8}")
GENERIC_TOKENS = {
    "请分析",
    "当前数据库",
    "热点议题",
    "风险点",
    "舆情变化",
    "宣传效果",
    "讨论重心",
    "重点关注",
    "输出结果",
}


def _extract_json(text: str) -> dict:
    match = JSON_BLOCK_RE.search(text)
    candidate = match.group(1) if match else text
    return json.loads(candidate)


def _fallback_parse(user_request: str) -> AnalysisRequest:
    lowered = user_request.lower()
    platforms = [platform for platform in SUPPORTED_PLATFORMS if platform != "all" and platform in lowered]
    dates = DATE_RE.findall(user_request)
    if "米游社" in user_request:
        platforms.append("miyoushe")
    if "b站" in user_request or "bilibili" in lowered:
        platforms.append("bilibili")

    keywords: list[str] = []
    for token in ["火花", "立绘", "PV", "pv", "版本", "技能", "上线", "舆情", "宣传", "风险"]:
        if token in user_request:
            normalized = token.lower() if token == "PV" else token
            keywords.append(normalized)

    modes: list[str] = ["summary", "trend", "topic", "risk"]
    if "宣传效果" in user_request or "传播效果" in user_request:
        modes.append("campaign_effect")
    if "对比" in user_request or "变化" in user_request:
        modes.append("comparison")
    if "情绪" in user_request:
        modes.append("sentiment")

    report_title = "舆情分析报告"
    if keywords:
        report_title = f"{keywords[0]}相关舆情分析报告"

    unique_platforms = list(dict.fromkeys(platforms)) or ["all"]
    unique_keywords = list(dict.fromkeys(keywords))
    unique_modes = [mode for mode in dict.fromkeys(modes) if mode in SUPPORTED_ANALYSIS_MODES]

    return AnalysisRequest(
        raw_request=user_request,
        objective=user_request.strip() or "Analyze current sentiment data",
        date_start=dates[0] if len(dates) >= 1 else None,
        date_end=dates[1] if len(dates) >= 2 else None,
        platforms=unique_platforms,
        keywords=unique_keywords,
        analysis_modes=unique_modes,
        report_style="report",
        report_title=report_title,
        comment_limit=1000,
    )


def parse_analysis_request(user_request: str, config: AppConfig) -> AnalysisRequest:
    if not user_request.strip():
        raise ValueError("Please provide a natural-language analysis request.")

    fallback_request = _fallback_parse(user_request)

    try:
        client, settings = require_deepseek_client(config)
    except Exception:
        return fallback_request

    response = client.chat.completions.create(
        model=settings.model,
        temperature=0,
        max_tokens=500,
        messages=[
            {
                "role": "system",
                "content": (
                    "你负责把游戏社区舆情分析需求转成严格 JSON。"
                    "只返回 JSON，不要解释。"
                    "Schema: {"
                    "\"objective\": string, "
                    "\"date_start\": string|null, "
                    "\"date_end\": string|null, "
                    "\"platforms\": string[], "
                    "\"keywords\": string[], "
                    "\"analysis_modes\": string[], "
                    "\"report_style\": string, "
                    "\"report_title\": string, "
                    "\"comment_limit\": integer"
                    "}. "
                    "Allowed platforms: miyoushe, bilibili, weibo, tieba, nga, all. "
                    "Allowed analysis_modes: trend, topic, risk, sentiment, campaign_effect, comparison, summary. "
                    "如果用户没有指定平台，返回 [\"all\"]。"
                    "如果没有日期，date_start 和 date_end 返回 null。"
                ),
            },
            {"role": "user", "content": user_request},
        ],
    )
    content = (response.choices[0].message.content or "").strip()

    try:
        payload = _extract_json(content)
    except Exception:
        return fallback_request

    parsed_request = AnalysisRequest(
        raw_request=user_request,
        objective=str(payload.get("objective") or user_request).strip(),
        date_start=payload.get("date_start"),
        date_end=payload.get("date_end"),
        platforms=list(payload.get("platforms") or ["all"]),
        keywords=list(payload.get("keywords") or []),
        analysis_modes=list(payload.get("analysis_modes") or ["summary", "trend", "topic", "risk"]),
        report_style=str(payload.get("report_style") or "report"),
        report_title=str(payload.get("report_title") or "AI Sentiment Analysis"),
        comment_limit=int(payload.get("comment_limit") or 1000),
    )

    fallback_tokens = set(fallback_request.keywords)
    if not fallback_tokens:
        fallback_tokens = {
            token
            for token in CHINESE_TOKEN_RE.findall(user_request)
            if token not in GENERIC_TOKENS
        }
    parsed_text = " ".join(
        [
            parsed_request.objective,
            parsed_request.report_title,
            " ".join(parsed_request.keywords),
        ]
    )
    if fallback_tokens and not any(token in parsed_text for token in fallback_tokens):
        return fallback_request

    return parsed_request
