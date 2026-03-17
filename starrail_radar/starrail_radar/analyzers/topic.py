from __future__ import annotations


TOPIC_KEYWORDS = {
    "plot_story": ["剧情", "演出", "丹恒", "看哭", "塑造"],
    "event_gameplay": ["活动", "坐牢", "流程", "文本", "拖沓", "刷"],
    "character_power": ["强度", "机制", "配队", "专武", "命座", "未来可期"],
    "gacha_economy": ["卡池", "抽", "补偿", "福利", "资源", "定价"],
    "bug_performance": ["bug", "卡死", "掉帧", "优化", "卡", "修"],
    "ops_communication": ["公告", "解释", "运营", "节奏"],
    "art_audio": ["立绘", "配音", "音乐", "美术"],
}

ASPECT_MAP = {
    "plot_story": "story",
    "event_gameplay": "gameplay",
    "character_power": "character_strength",
    "gacha_economy": "gacha_and_rewards",
    "bug_performance": "technical_performance",
    "ops_communication": "operations",
    "art_audio": "art_and_audio",
}


def detect_topic(text: str) -> str:
    best_topic = "general_discussion"
    best_score = 0
    for topic, keywords in TOPIC_KEYWORDS.items():
        score = sum(1 for keyword in keywords if keyword in text)
        if score > best_score:
            best_score = score
            best_topic = topic
    return best_topic


def detect_aspect(text: str) -> str:
    topic = detect_topic(text)
    return ASPECT_MAP.get(topic, "general")
