from __future__ import annotations

import json
from pathlib import Path

from starrail_radar.config import AppConfig
from starrail_radar.llm.deepseek_client import require_deepseek_client


SYSTEM_PROMPT = """
你是游戏社区运营分析助手。你的任务是把结构化舆情数据整理成一份简洁、专业、可执行的中文日报。

输出要求：
1. 使用 Markdown。
2. 只输出报告正文，不要解释你自己。
3. 必须包含四个一级标题：
   # 今日结论
   # 热点议题
   # 风险预警
   # 建议动作
4. 每个结论都要贴近运营判断，避免空话。
5. 如果证据不足，要明确写“当前样本有限”。
6. 不要使用 emoji。
""".strip()


def build_user_prompt(metric_date: str, daily_metrics: list[dict], risk_comments: list[dict]) -> str:
    payload = {
        "metric_date": metric_date,
        "daily_metrics": daily_metrics,
        "risk_comments": risk_comments[:8],
    }
    return (
        "请基于下面这份《崩坏：星穹铁道》社区舆情数据生成日报。\n"
        "要求突出版本运营和社区运营视角，并优先提炼正在升温的负面议题和可放大的正向亮点。\n\n"
        f"```json\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n```"
    )


def render_llm_daily_report(
    metric_date: str,
    daily_metrics: list[dict],
    risk_comments: list[dict],
    output_dir: Path,
    config: AppConfig,
) -> Path:
    client, settings = require_deepseek_client(config)
    response = client.chat.completions.create(
        model=settings.model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(metric_date, daily_metrics, risk_comments)},
        ],
        temperature=0.4,
        max_tokens=1200,
    )
    content = (response.choices[0].message.content or "").strip()
    if not content:
        raise RuntimeError("DeepSeek returned an empty report.")

    report_path = output_dir / f"daily_report_{metric_date}_llm.md"
    report_path.write_text(content, encoding="utf-8")
    return report_path
