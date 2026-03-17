from __future__ import annotations

from collections import Counter
from pathlib import Path


TOPIC_TITLES = {
    "plot_story": "剧情与演出",
    "event_gameplay": "活动体验",
    "character_power": "角色强度",
    "gacha_economy": "卡池与福利",
    "bug_performance": "性能与 bug",
    "ops_communication": "运营沟通",
    "art_audio": "美术与音乐",
    "general_discussion": "综合讨论",
}


def topic_title(topic_label: str) -> str:
    return TOPIC_TITLES.get(topic_label, topic_label)


def build_action_suggestions(top_topic: str, risk_comments: list[dict]) -> list[str]:
    suggestions = []
    if top_topic == "bug_performance":
        suggestions.append("优先确认复现路径，准备已知问题公告和修复进度同步。")
    if top_topic == "character_power":
        suggestions.append("整理角色定位与配队解释，用图文或短视频降低误解扩散。")
    if top_topic == "gacha_economy":
        suggestions.append("关注抽卡压力相关反馈，评估是否需要追加福利或预期管理。")
    if top_topic == "ops_communication":
        suggestions.append("缩短公告响应时间，优先回应玩家最集中质疑的点。")
    if not suggestions:
        suggestions.append("继续跟踪讨论量和情绪变化，准备二次沟通素材。")

    if any(item["risk_level"] == "critical" for item in risk_comments):
        suggestions.append("将高风险评论样本整理给运营同学，人工复核后决定是否发布说明。")

    return suggestions[:3]


def render_daily_report(
    metric_date: str,
    daily_metrics: list[dict],
    risk_comments: list[dict],
    output_dir: Path,
) -> Path:
    total_comments = sum(item["comment_count"] for item in daily_metrics)
    avg_heat = round(sum(item["heat_score"] for item in daily_metrics) / len(daily_metrics), 2)
    avg_risk = round(sum(item["risk_score"] for item in daily_metrics) / len(daily_metrics), 2)
    topic_counter = Counter()
    for item in daily_metrics:
        for topic_item in item["top_topics"]:
            topic_counter[topic_item["topic"]] += topic_item["count"]

    top_topics = topic_counter.most_common(3)
    top_topic = top_topics[0][0] if top_topics else "general_discussion"
    suggestions = build_action_suggestions(top_topic, risk_comments)

    lines = [
        f"# Starrail Radar Daily Report - {metric_date}",
        "",
        "## Overview",
        f"- Total comments: {total_comments}",
        f"- Average heat score: {avg_heat}",
        f"- Average risk score: {avg_risk}",
        "",
        "## Top Topics",
    ]

    for topic, count in top_topics:
        lines.append(f"- {topic_title(topic)}: {count}")

    lines.extend(["", "## High Risk Samples"])
    if risk_comments:
        for item in risk_comments[:5]:
            lines.append(
                f"- [{item['platform']}] {topic_title(item['topic_label'])} | "
                f"{item['risk_level']} | {item['content']}"
            )
    else:
        lines.append("- No high risk comments found.")

    lines.extend(["", "## Suggested Actions"])
    for suggestion in suggestions:
        lines.append(f"- {suggestion}")

    report_path = output_dir / f"daily_report_{metric_date}.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path
