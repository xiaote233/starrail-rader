from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass

from starrail_radar.assistant.models import AnalysisRequest
from starrail_radar.assistant.parser import parse_analysis_request
from starrail_radar.config import AppConfig
from starrail_radar.db import load_analysis_records, load_event_nodes, load_facts, load_fact_sources
from starrail_radar.llm.deepseek_client import require_deepseek_client


@dataclass
class AssistantResult:
    request: AnalysisRequest
    snapshot: dict
    markdown_report: str


def build_snapshot(request: AnalysisRequest, records: list[dict]) -> dict:
    topic_counter = Counter()
    sentiment_counter = Counter()
    risk_counter = Counter()
    relevance_counter = Counter()
    platform_counter = Counter()
    campaign_counter = Counter()
    event_counter = Counter()
    trend_buckets: dict[str, dict[str, float]] = defaultdict(lambda: {"comment_count": 0, "avg_risk": 0.0})

    for record in records:
        topic_counter[record["topic_label"]] += 1
        sentiment_counter[record["sentiment_label"]] += 1
        risk_counter[record["risk_level"]] += 1
        relevance_counter[record.get("relevance_label") or "unknown"] += 1
        platform_counter[record["platform"]] += 1
        if record.get("campaign_name"):
            campaign_counter[record["campaign_name"]] += 1
        if record.get("event_key"):
            event_counter[record["event_key"]] += 1
        bucket = trend_buckets[record["metric_date"]]
        bucket["comment_count"] += 1
        bucket["avg_risk"] += float(record["risk_score"])

    trend = []
    for metric_date in sorted(trend_buckets.keys()):
        bucket = trend_buckets[metric_date]
        comment_count = int(bucket["comment_count"])
        trend.append(
            {
                "metric_date": metric_date,
                "comment_count": comment_count,
                "avg_risk": round(bucket["avg_risk"] / comment_count, 2) if comment_count else 0.0,
            }
        )

    high_risk_samples = [
        {
            "platform": item["platform"],
            "publish_time": item["publish_time"],
            "content": item["content"],
            "source_title": item.get("source_title", ""),
            "event_key": item.get("event_key", ""),
            "topic_label": item["topic_label"],
            "risk_level": item["risk_level"],
            "risk_score": item["risk_score"],
            "relevance_label": item.get("relevance_label", "unknown"),
            "relevance_score": item.get("relevance_score", 0),
        }
        for item in sorted(records, key=lambda row: (-float(row["risk_score"]), row["publish_time"]))[:8]
    ]

    event_nodes = []
    confirmed_facts = []
    if request.campaign_name:
        event_nodes = load_event_nodes(campaign_name=request.campaign_name)
        facts = load_facts(campaign_name=request.campaign_name)
        for fact in facts:
            confirmed_facts.append(
                {
                    **fact,
                    "sources": load_fact_sources(fact["id"]),
                }
            )

    return {
        "request_scope": request.to_dict(),
        "record_count": len(records),
        "date_coverage": {
            "start": min((item["metric_date"] for item in records), default=None),
            "end": max((item["metric_date"] for item in records), default=None),
        },
        "platform_breakdown": dict(platform_counter),
        "campaign_breakdown": dict(campaign_counter),
        "event_breakdown": dict(event_counter),
        "topic_breakdown": topic_counter.most_common(10),
        "sentiment_breakdown": dict(sentiment_counter),
        "risk_breakdown": dict(risk_counter),
        "relevance_breakdown": dict(relevance_counter),
        "trend": trend,
        "high_risk_samples": high_risk_samples,
        "event_nodes": event_nodes,
        "confirmed_facts": confirmed_facts,
    }


def build_fallback_report(request: AnalysisRequest, snapshot: dict) -> str:
    if snapshot["record_count"] == 0:
        keyword_text = ", ".join(request.keywords) if request.keywords else "无"
        platform_text = ", ".join(request.normalized_platforms())
        campaign_text = request.campaign_name or "未指定"
        return (
            f"# {request.report_title}\n\n"
            "# 需求理解\n"
            f"- 原始需求：{request.raw_request}\n"
            f"- 当前关键词：{keyword_text}\n"
            f"- 当前平台范围：{platform_text}\n"
            f"- 当前 campaign：{campaign_text}\n\n"
            "# 数据范围\n"
            "- 当前数据库中没有命中本次需求的舆情记录。\n"
            "- 这通常意味着真实数据尚未入库，或者当前关键词、事件节点、日期范围过窄。\n\n"
            "# 核心发现\n"
            "- 现阶段不能直接判断该角色或宣传节点的舆情变化。\n"
            "- 当前系统已经具备按需求查询和生成分析报告的能力，但仍需要接入更多真实样本。\n\n"
            "# 风险与机会\n"
            "- 风险：如果继续基于极少量样本展示，会削弱作品说服力。\n"
            "- 机会：只要把目标角色相关真实评论入库，这套助手可以直接复用到实际案例。\n\n"
            "# 下一步建议\n"
            "- 扩大真实数据采集范围，至少覆盖立绘、技能调整、版本PV、角色PV、正式上线等节点。\n"
            "- 优先补足 B 站和米游社数据，然后再运行同一条需求。\n"
        )

    topic_lines = "\n".join(
        f"- {topic}: {count}" for topic, count in snapshot["topic_breakdown"][:5]
    ) or "- 无"
    risk_lines = "\n".join(
        f"- [{item['platform']}] {item['risk_level']} | {item['content']}"
        for item in snapshot["high_risk_samples"][:5]
    ) or "- 无"
    trend_lines = "\n".join(
        f"- {item['metric_date']}: {item['comment_count']} 条评论，平均风险 {item['avg_risk']}"
        for item in snapshot["trend"][:7]
    ) or "- 无"

    return (
        f"# {request.report_title}\n\n"
        "# 需求理解\n"
        f"- 原始需求：{request.raw_request}\n\n"
        "# 数据范围\n"
        f"- 命中记录数：{snapshot['record_count']}\n"
        f"- 日期范围：{snapshot['date_coverage']['start']} 至 {snapshot['date_coverage']['end']}\n\n"
        "# 核心发现\n"
        f"{trend_lines}\n\n"
        "# 风险与机会\n"
        f"{topic_lines}\n\n"
        "# 下一步建议\n"
        f"{risk_lines}\n"
    )


def render_assistant_report(request: AnalysisRequest, snapshot: dict, config: AppConfig) -> str:
    if snapshot["record_count"] == 0:
        return build_fallback_report(request, snapshot)

    try:
        client, settings = require_deepseek_client(config)
    except Exception:
        return build_fallback_report(request, snapshot)

    response = client.chat.completions.create(
        model=settings.model,
        temperature=0.3,
        max_tokens=1400,
        messages=[
            {
                "role": "system",
                "content": (
                "你是游戏社区舆情分析助手。"
                "请用中文 Markdown 输出分析报告，不要使用 emoji。"
                "你只能基于给定的结构化数据快照得出结论，如果数据不足必须明确说明。"
                "如果快照里包含 confirmed_facts 和 event_nodes，优先把其中已确认的事件日期与来源融入数据范围和核心发现。"
                "如果快照里包含 relevance_breakdown、relevance_label、relevance_score，请优先参考 strong 和 medium 相关样本，"
                "对 weak 相关样本保持谨慎，不要把弱相关评论当成核心证据。"
                "报告必须包含以下一级标题："
                "# 需求理解, # 数据范围, # 核心发现, # 风险与机会, # 下一步建议。"
                ),
            },
            {
                "role": "user",
                "content": (
                    "用户需求：\n"
                    f"{request.raw_request}\n\n"
                    "结构化数据快照：\n"
                    f"```json\n{json.dumps(snapshot, ensure_ascii=False, indent=2)}\n```"
                ),
            },
        ],
    )
    content = (response.choices[0].message.content or "").strip()
    return content or build_fallback_report(request, snapshot)


def run_analysis_from_request(request: AnalysisRequest, config: AppConfig) -> AssistantResult:
    records = load_analysis_records(
        db_path=config.db_path,
        date_start=request.date_start,
        date_end=request.date_end,
        platforms=request.normalized_platforms(),
        keywords=request.keywords,
        campaign_name=request.campaign_name,
        event_keys=request.normalized_event_keys(),
        limit=request.comment_limit,
    )
    snapshot = build_snapshot(request, records)
    markdown_report = render_assistant_report(request, snapshot, config)
    return AssistantResult(request=request, snapshot=snapshot, markdown_report=markdown_report)


def run_analysis_assistant(user_request: str, config: AppConfig) -> AssistantResult:
    request = parse_analysis_request(user_request, config)
    return run_analysis_from_request(request, config)
