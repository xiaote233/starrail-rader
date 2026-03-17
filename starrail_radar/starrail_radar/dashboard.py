from __future__ import annotations

from collections import Counter
from datetime import date
from html import escape

from starrail_radar.assistant.workflow import run_analysis_assistant
from starrail_radar.config import get_config
from starrail_radar.db import (
    load_analysis_records,
    load_database_overview,
    load_event_nodes,
    load_facts,
)
from starrail_radar.reporting.daily_report import topic_title
from starrail_radar.workflow_runner import run_full_workflow_from_request


PRIMARY_COLOR = "#C8A96E"       # 星穹金
ACCENT_COLOR = "#7B9FD4"        # 星光蓝
POSITIVE_COLOR = "#6EC8A9"      # 翠星绿
PANEL_BG = "rgba(10, 14, 35, 0.85)"
TEXT_MUTED = "#8A9BB8"
BORDER_COLOR = "rgba(200, 169, 110, 0.20)"
RISK_STYLES = {
    "critical": ("rgba(220, 60, 60, 0.18)", "#FF7B7B"),
    "high": ("rgba(220, 130, 40, 0.18)", "#FFB347"),
    "medium": ("rgba(200, 169, 110, 0.18)", "#C8A96E"),
    "low": ("rgba(110, 200, 169, 0.18)", "#6EC8A9"),
}


def _inject_styles() -> None:
    import streamlit as st

    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@400;500;700&display=swap');

        .stApp {
            background:
                radial-gradient(ellipse at 20% 0%, rgba(123, 159, 212, 0.18) 0%, transparent 50%),
                radial-gradient(ellipse at 80% 10%, rgba(200, 169, 110, 0.12) 0%, transparent 45%),
                radial-gradient(ellipse at 50% 100%, rgba(110, 200, 169, 0.08) 0%, transparent 50%),
                linear-gradient(180deg, #05081a 0%, #080d22 40%, #0a0f28 100%);
            color: #d4dff0;
            font-family: 'Noto Sans SC', sans-serif;
        }
        /* 星点背景 */
        .stApp::before {
            content: '';
            position: fixed;
            inset: 0;
            background-image:
                radial-gradient(1px 1px at 15% 20%, rgba(255,255,255,0.6) 0%, transparent 100%),
                radial-gradient(1px 1px at 35% 8%, rgba(255,255,255,0.4) 0%, transparent 100%),
                radial-gradient(1.5px 1.5px at 55% 35%, rgba(200,169,110,0.7) 0%, transparent 100%),
                radial-gradient(1px 1px at 72% 15%, rgba(255,255,255,0.5) 0%, transparent 100%),
                radial-gradient(1px 1px at 88% 28%, rgba(255,255,255,0.3) 0%, transparent 100%),
                radial-gradient(1px 1px at 8% 55%, rgba(255,255,255,0.4) 0%, transparent 100%),
                radial-gradient(1.5px 1.5px at 25% 70%, rgba(123,159,212,0.6) 0%, transparent 100%),
                radial-gradient(1px 1px at 45% 62%, rgba(255,255,255,0.3) 0%, transparent 100%),
                radial-gradient(1px 1px at 65% 80%, rgba(255,255,255,0.5) 0%, transparent 100%),
                radial-gradient(1px 1px at 92% 65%, rgba(200,169,110,0.5) 0%, transparent 100%);
            pointer-events: none;
            z-index: 0;
        }
        .block-container {
            max-width: 1320px;
            padding-top: 1.6rem;
            padding-bottom: 3rem;
            position: relative;
            z-index: 1;
        }
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, rgba(8, 13, 34, 0.97) 0%, rgba(10, 15, 40, 0.97) 100%);
            border-right: 1px solid rgba(200, 169, 110, 0.15);
        }
        [data-testid="stSidebar"] .stMarkdown h2,
        [data-testid="stSidebar"] .stMarkdown p {
            color: #c8a96e !important;
        }
        /* Hero 区域 */
        .hero-shell {
            background:
                linear-gradient(135deg, rgba(8,13,34,0.95) 0%, rgba(15,22,55,0.92) 50%, rgba(20,15,45,0.95) 100%);
            border-radius: 20px;
            padding: 2rem 2.2rem;
            color: white;
            box-shadow:
                0 0 0 1px rgba(200, 169, 110, 0.25),
                0 0 40px rgba(200, 169, 110, 0.08),
                0 30px 60px rgba(0, 0, 0, 0.5);
            border: 1px solid rgba(200, 169, 110, 0.20);
            margin-bottom: 1.2rem;
            position: relative;
            overflow: hidden;
        }
        /* 英雄区装饰线 */
        .hero-shell::before {
            content: '';
            position: absolute;
            top: 0; left: 0; right: 0;
            height: 2px;
            background: linear-gradient(90deg, transparent, #c8a96e, #7b9fd4, transparent);
        }
        .hero-shell::after {
            content: '';
            position: absolute;
            bottom: 0; left: 0; right: 0;
            height: 1px;
            background: linear-gradient(90deg, transparent, rgba(200,169,110,0.3), transparent);
        }
        .hero-kicker {
            font-size: 0.78rem;
            letter-spacing: 0.22em;
            text-transform: uppercase;
            color: #c8a96e;
            margin-bottom: 0.6rem;
            opacity: 0.9;
        }
        .hero-title {
            font-size: 2.1rem;
            font-weight: 700;
            line-height: 1.15;
            margin-bottom: 0.65rem;
            background: linear-gradient(135deg, #ffffff 0%, #c8a96e 60%, #7b9fd4 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
        }
        .hero-summary {
            font-size: 0.96rem;
            line-height: 1.7;
            max-width: 980px;
            color: rgba(212, 223, 240, 0.85);
        }
        .hero-pills {
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
            margin-top: 1.1rem;
        }
        .scope-pill {
            display: inline-flex;
            align-items: center;
            gap: 0.35rem;
            padding: 0.38rem 0.82rem;
            border-radius: 999px;
            background: rgba(200, 169, 110, 0.10);
            border: 1px solid rgba(200, 169, 110, 0.28);
            font-size: 0.82rem;
            color: #c8a96e;
            letter-spacing: 0.02em;
        }
        /* 指标卡 */
        .metric-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 0.9rem;
            margin: 1rem 0 1.3rem 0;
        }
        .metric-card {
            background: rgba(15, 22, 55, 0.7);
            border: 1px solid rgba(200, 169, 110, 0.18);
            border-radius: 16px;
            padding: 1.1rem 1.15rem 1rem 1.15rem;
            box-shadow: 0 8px 32px rgba(0, 0, 0, 0.35), inset 0 1px 0 rgba(200,169,110,0.08);
            backdrop-filter: blur(12px);
            position: relative;
            overflow: hidden;
        }
        .metric-card::before {
            content: '';
            position: absolute;
            top: 0; left: 0; right: 0;
            height: 1px;
            background: linear-gradient(90deg, transparent, rgba(200,169,110,0.4), transparent);
        }
        .metric-label {
            font-size: 0.78rem;
            text-transform: uppercase;
            letter-spacing: 0.12em;
            color: #8a9bb8;
            margin-bottom: 0.45rem;
        }
        .metric-value {
            font-size: 1.9rem;
            font-weight: 700;
            color: #c8a96e;
            line-height: 1.05;
            text-shadow: 0 0 20px rgba(200, 169, 110, 0.4);
        }
        .metric-caption {
            font-size: 0.85rem;
            color: #8a9bb8;
            margin-top: 0.38rem;
            line-height: 1.5;
        }
        /* 区块标题 */
        .section-heading {
            font-size: 0.88rem;
            font-weight: 700;
            color: #c8a96e;
            margin: 0.3rem 0 0.8rem 0;
            letter-spacing: 0.12em;
            text-transform: uppercase;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }
        .section-heading::before {
            content: '';
            display: inline-block;
            width: 3px;
            height: 1em;
            background: linear-gradient(180deg, #c8a96e, #7b9fd4);
            border-radius: 2px;
        }
        /* 通用信息卡 */
        .info-card {
            background: rgba(15, 22, 55, 0.65);
            border: 1px solid rgba(200, 169, 110, 0.15);
            border-radius: 16px;
            padding: 1rem 1.1rem;
            box-shadow: 0 8px 28px rgba(0, 0, 0, 0.3);
            margin-bottom: 0.85rem;
            backdrop-filter: blur(10px);
        }
        /* 时间线卡 */
        .timeline-card {
            background: rgba(15, 22, 55, 0.65);
            border: 1px solid rgba(200, 169, 110, 0.12);
            border-left: 3px solid #c8a96e;
            border-radius: 12px;
            padding: 0.85rem 1rem;
            box-shadow: 0 6px 20px rgba(0, 0, 0, 0.25);
            margin-bottom: 0.65rem;
            backdrop-filter: blur(8px);
        }
        .timeline-date {
            font-size: 0.8rem;
            color: #c8a96e;
            font-weight: 700;
            margin-bottom: 0.28rem;
            letter-spacing: 0.06em;
        }
        .timeline-title {
            font-size: 0.96rem;
            font-weight: 700;
            color: #d4dff0;
            margin-bottom: 0.22rem;
        }
        .timeline-note {
            font-size: 0.85rem;
            color: #8a9bb8;
            line-height: 1.5;
        }
        /* 议题卡 */
        .topic-grid {
            display: grid;
            grid-template-columns: repeat(1, minmax(0, 1fr));
            gap: 0.6rem;
        }
        .topic-card {
            background: rgba(15, 22, 55, 0.65);
            border: 1px solid rgba(200, 169, 110, 0.12);
            border-radius: 14px;
            padding: 0.75rem 1rem;
            box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28);
            backdrop-filter: blur(8px);
            display: flex;
            align-items: center;
            gap: 0.85rem;
        }
        .topic-rank {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 1.6rem;
            height: 1.6rem;
            flex-shrink: 0;
            border-radius: 999px;
            background: rgba(200, 169, 110, 0.15);
            border: 1px solid rgba(200, 169, 110, 0.3);
            color: #c8a96e;
            font-size: 0.8rem;
            font-weight: 700;
        }
        .topic-body {
            flex: 1;
            min-width: 0;
        }
        .topic-name {
            font-size: 0.92rem;
            font-weight: 700;
            color: #d4dff0;
            margin-bottom: 0.35rem;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .topic-count {
            font-size: 1.1rem;
            font-weight: 700;
            color: #c8a96e;
            flex-shrink: 0;
        }
        .topic-bar {
            width: 100%;
            height: 0.4rem;
            border-radius: 999px;
            background: rgba(255, 255, 255, 0.06);
            overflow: hidden;
        }
        .topic-fill {
            height: 100%;
            border-radius: 999px;
            background: linear-gradient(90deg, #7b9fd4 0%, #c8a96e 100%);
            box-shadow: 0 0 8px rgba(200, 169, 110, 0.4);
        }
        /* 样本卡 */
        .sample-card {
            background: rgba(15, 22, 55, 0.65);
            border: 1px solid rgba(200, 169, 110, 0.12);
            border-radius: 14px;
            padding: 1rem 1.05rem;
            box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28);
            margin-bottom: 0.75rem;
            backdrop-filter: blur(8px);
        }
        .sample-topline {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 0.5rem;
            margin-bottom: 0.55rem;
        }
        .sample-chip {
            display: inline-flex;
            align-items: center;
            padding: 0.22rem 0.6rem;
            border-radius: 999px;
            font-size: 0.76rem;
            font-weight: 700;
            border: 1px solid currentColor;
        }
        .sample-meta {
            font-size: 0.8rem;
            color: #8a9bb8;
        }
        .sample-title {
            font-size: 0.9rem;
            font-weight: 700;
            color: #c8a96e;
            margin-bottom: 0.32rem;
        }
        .sample-content {
            font-size: 0.9rem;
            line-height: 1.65;
            color: #b8c8e0;
        }
        .sample-footer {
            font-size: 0.8rem;
            color: #8a9bb8;
            margin-top: 0.5rem;
        }
        /* AI 助手区 */
        .assistant-note {
            background: rgba(15, 22, 55, 0.7);
            border: 1px solid rgba(123, 159, 212, 0.20);
            border-radius: 16px;
            padding: 1rem 1.1rem;
            line-height: 1.7;
            color: #b8c8e0;
            box-shadow: 0 8px 28px rgba(0, 0, 0, 0.3);
            backdrop-filter: blur(10px);
        }
        /* 图表容器 */
        div[data-testid="stPlotlyChart"],
        div[data-testid="stDataFrame"] {
            background: rgba(15, 22, 55, 0.65);
            border: 1px solid rgba(200, 169, 110, 0.15);
            border-radius: 18px;
            padding: 0.2rem 0.35rem;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.35);
            backdrop-filter: blur(10px);
        }
        div[data-testid="stExpander"] {
            border-radius: 14px;
            border: 1px solid rgba(200, 169, 110, 0.15);
            background: rgba(15, 22, 55, 0.6);
            overflow: hidden;
        }
        /* 隐藏 Streamlit 默认顶部工具栏和页脚 */
        #MainMenu, header[data-testid="stHeader"], footer { display: none !important; }
        .stDeployButton { display: none !important; }
        /* 侧边栏标题和标签美化 */
        [data-testid="stSidebar"] label,
        [data-testid="stSidebar"] .stMarkdown p {
            color: #8a9bb8 !important;
            font-size: 0.8rem !important;
            letter-spacing: 0.06em !important;
            text-transform: uppercase !important;
        }
        [data-testid="stSidebar"] .stSelectbox > label,
        [data-testid="stSidebar"] .stMultiSelect > label,
        [data-testid="stSidebar"] .stDateInput > label {
            color: #c8a96e !important;
            font-size: 0.75rem !important;
            letter-spacing: 0.1em !important;
            text-transform: uppercase !important;
            margin-bottom: 0.3rem !important;
        }
        /* 侧边栏分隔线 */
        [data-testid="stSidebar"] hr {
            border-color: rgba(200, 169, 110, 0.15) !important;
        }
        /* Streamlit 原生组件深色适配 */
        .stTextArea textarea {
            background: rgba(15, 22, 55, 0.8) !important;
            border: 1px solid rgba(200, 169, 110, 0.25) !important;
            color: #d4dff0 !important;
            border-radius: 12px !important;
        }
        .stSelectbox > div > div,
        .stMultiSelect > div > div {
            background: rgba(15, 22, 55, 0.8) !important;
            border: 1px solid rgba(200, 169, 110, 0.20) !important;
            color: #d4dff0 !important;
        }
        .stButton > button[kind="primary"] {
            background: linear-gradient(135deg, #c8a96e, #a8894e) !important;
            border: none !important;
            color: #05081a !important;
            font-weight: 700 !important;
            border-radius: 10px !important;
            box-shadow: 0 4px 16px rgba(200, 169, 110, 0.35) !important;
        }
        .stButton > button[kind="primary"]:hover {
            box-shadow: 0 6px 24px rgba(200, 169, 110, 0.55) !important;
            transform: translateY(-1px);
        }
        .stButton > button:not([kind="primary"]) {
            background: rgba(15, 22, 55, 0.8) !important;
            border: 1px solid rgba(200, 169, 110, 0.25) !important;
            color: #c8a96e !important;
            border-radius: 10px !important;
        }
        @media (max-width: 1080px) {
            .metric-grid,
            .topic-grid {
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }
        }
        @media (max-width: 720px) {
            .metric-grid,
            .topic-grid {
                grid-template-columns: repeat(1, minmax(0, 1fr));
            }
            .hero-title {
                font-size: 1.65rem;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _safe_text(value: object, limit: int | None = None) -> str:
    text = str(value or "").strip()
    if limit and len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return escape(text or "未提供")


def _format_scope_title(selected_campaign: str, entity_hint: str) -> str:
    if selected_campaign == "全部数据":
        return "星穹铁道社区舆情总览台"
    if entity_hint and entity_hint != selected_campaign:
        return f"{entity_hint} 宣传链路舆情复盘台"
    return f"{selected_campaign} 舆情复盘台"


def _build_scope_summary(records_df, scope_label: str) -> str:
    if records_df.empty:
        return f"{scope_label} 当前没有命中记录，建议扩大平台、时间范围或补充真实采集任务。"

    top_platform = records_df["platform"].value_counts().idxmax()
    topic_counter = Counter(records_df["topic_label"])
    top_topic = topic_title(topic_counter.most_common(1)[0][0]) if topic_counter else "综合讨论"
    high_risk_count = int(records_df["risk_level"].isin({"high", "critical"}).sum())
    start_date = records_df["metric_date"].min()
    end_date = records_df["metric_date"].max()

    if high_risk_count:
        risk_sentence = f"当前共识别出 {high_risk_count} 条高风险样本，需要重点复核。"
    else:
        risk_sentence = "当前未出现明显高风险集中爆发，更接近平稳讨论态势。"

    return (
        f"当前范围共纳入 {len(records_df)} 条评论，主要来源于 {top_platform}；"
        f"讨论重心集中在「{top_topic}」，时间覆盖 {start_date} 至 {end_date}。{risk_sentence}"
    )


def _render_hero(title: str, summary: str, pills: list[str]) -> None:
    import streamlit as st

    pill_html = "".join(f"<span class='scope-pill'>{_safe_text(item, 36)}</span>" for item in pills if item)
    st.markdown(
        f"""
        <div class="hero-shell">
            <div class="hero-kicker">Starrail Radar / Campaign Review</div>
            <div class="hero-title">{_safe_text(title)}</div>
            <div class="hero-summary">{_safe_text(summary, 240)}</div>
            <div class="hero-pills">{pill_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_metric_cards(records_df) -> None:
    import streamlit as st

    if records_df.empty:
        return

    date_span = (records_df["metric_date"].max() - records_df["metric_date"].min()).days + 1
    high_risk_count = int(records_df["risk_level"].isin({"high", "critical"}).sum())
    related_count = int(records_df["relevance_label"].isin({"strong", "medium"}).sum())
    platform_count = int(records_df["platform"].nunique())
    cards = [
        ("入库样本", f"{len(records_df)}", "当前筛选范围内实际参与分析的评论数量。"),
        ("高风险样本", f"{high_risk_count}", "被判定为 high / critical 的样本数量。"),
        ("平台覆盖", f"{platform_count}", "当前页面命中的真实平台数量。"),
        ("时间跨度", f"{date_span} 天", f"强相关 / 中相关样本 {related_count} 条。"),
    ]
    card_html = "".join(
        (
            f'<div class="metric-card">'
            f'<div class="metric-label">{_safe_text(label)}</div>'
            f'<div class="metric-value">{_safe_text(value)}</div>'
            f'<div class="metric-caption">{_safe_text(caption, 80)}</div>'
            f"</div>"
        )
        for label, value, caption in cards
    )
    st.markdown(f"<div class='metric-grid'>{card_html}</div>", unsafe_allow_html=True)


def _build_campaign_metrics(records_df):
    import pandas as pd

    if records_df.empty:
        return pd.DataFrame()

    grouped_rows = []
    for metric_date, group in records_df.groupby("metric_date", dropna=False):
        weights = group["relevance_score"].fillna(1.0).astype(float)
        weighted_total = float(weights.sum())
        if weighted_total <= 0:
            weights = weights * 0 + 1.0
            weighted_total = float(len(group))

        grouped_rows.append(
            {
                "metric_date": metric_date,
                "comment_count": int(len(group)),
                "weighted_count": round(weighted_total, 2),
                "avg_risk": round(float((group["risk_score"].astype(float) * weights).sum() / weighted_total), 2),
                "high_risk_count": int(group["risk_level"].isin({"high", "critical"}).sum()),
            }
        )
    return pd.DataFrame(grouped_rows).sort_values("metric_date")


def _add_event_markers(fig, event_nodes) -> None:
    date_offsets: dict[str, int] = {}
    for item in sorted(event_nodes, key=lambda row: (row.get("event_date") or "", row.get("event_key") or "")):
        event_date = item.get("event_date")
        title = item.get("title") or item.get("event_key") or "事件"
        if not event_date or str(event_date).startswith("unknown"):
            continue
        offset_index = date_offsets.get(str(event_date), 0)
        date_offsets[str(event_date)] = offset_index + 1
        fig.add_shape(
            type="line",
            x0=event_date,
            x1=event_date,
            y0=0,
            y1=1,
            xref="x",
            yref="paper",
            line=dict(color="#C8A96E", width=1.2, dash="dot"),
        )
        fig.add_annotation(
            x=event_date,
            y=1,
            xref="x",
            yref="paper",
            text=_safe_text(title, 18),
            showarrow=False,
            xanchor="left",
            yanchor="bottom",
            yshift=10 + offset_index * 16,
            font=dict(color="#C8A96E", size=11),
            bgcolor="rgba(8, 13, 34, 0.88)",
            bordercolor="rgba(200, 169, 110, 0.35)",
            borderpad=3,
        )


def _render_trend_chart(records_df, event_nodes) -> None:
    import streamlit as st
    from plotly.subplots import make_subplots
    import plotly.graph_objects as go

    trend_df = _build_campaign_metrics(records_df)
    if trend_df.empty:
        st.info("当前筛选范围没有可绘制的趋势数据。")
        return

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Bar(
            x=trend_df["metric_date"],
            y=trend_df["comment_count"],
            name="入库样本",
            marker_color="rgba(123, 159, 212, 0.35)",
            marker_line_color="rgba(123, 159, 212, 0.6)",
            marker_line_width=1,
            hovertemplate="%{x}<br>入库样本：%{y}<extra></extra>",
        ),
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=trend_df["metric_date"],
            y=trend_df["avg_risk"],
            name="平均风险",
            mode="lines+markers",
            line=dict(color="#C8A96E", width=2.5),
            marker=dict(size=7, color="#C8A96E", line=dict(color="#05081a", width=1.5)),
            hovertemplate="%{x}<br>平均风险：%{y}<extra></extra>",
        ),
        secondary_y=True,
    )
    fig.add_trace(
        go.Scatter(
            x=trend_df["metric_date"],
            y=trend_df["high_risk_count"],
            name="高风险样本",
            mode="lines+markers",
            line=dict(color="#FF7B7B", width=2, dash="dot"),
            marker=dict(size=6, color="#FF7B7B"),
            hovertemplate="%{x}<br>高风险样本：%{y}<extra></extra>",
        ),
        secondary_y=False,
    )
    _add_event_markers(fig, event_nodes)
    fig.update_layout(
        title=dict(text="讨论量与风险走势", font=dict(color="#c8a96e", size=14)),
        margin=dict(l=14, r=14, t=52, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hovermode="x unified",
        legend=dict(
            orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
            font=dict(color="#8a9bb8"), bgcolor="rgba(0,0,0,0)",
        ),
        font=dict(color="#8a9bb8"),
    )
    fig.update_xaxes(title="日期", showgrid=False, color="#8a9bb8", linecolor="rgba(200,169,110,0.15)")
    fig.update_yaxes(title="评论量 / 高风险样本", secondary_y=False, showgrid=True, gridcolor="rgba(200,169,110,0.08)", color="#8a9bb8")
    fig.update_yaxes(title="平均风险", secondary_y=True, showgrid=False, rangemode="tozero", color="#8a9bb8")
    st.plotly_chart(fig, use_container_width=True)


def _render_platform_chart(records_df) -> None:
    import pandas as pd
    import plotly.express as px
    import streamlit as st

    if records_df.empty:
        st.info("没有可展示的平台来源。")
        return

    platform_df = (
        records_df.groupby("platform", dropna=False)
        .size()
        .reset_index(name="count")
        .sort_values("count", ascending=False)
    )
    fig = px.pie(
        platform_df,
        names="platform",
        values="count",
        hole=0.62,
        color="platform",
        color_discrete_sequence=["#C8A96E", "#7B9FD4", "#6EC8A9", "#9B7FD4"],
    )
    fig.update_traces(textposition="inside", textinfo="percent+label", textfont=dict(color="#d4dff0"))
    fig.update_layout(
        title=dict(text="平台来源分布", font=dict(color="#c8a96e", size=14)),
        margin=dict(l=0, r=0, t=42, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        font=dict(color="#8a9bb8"),
    )
    st.plotly_chart(fig, use_container_width=True)


def _render_event_timeline(event_nodes, facts) -> None:
    import streamlit as st

    if not event_nodes:
        st.info("当前范围没有事件节点。")
        return

    fact_map = {item["fact_key"]: item for item in facts}
    sorted_nodes = sorted(
        event_nodes,
        key=lambda item: item.get("event_date") or "9999-99-99",
    )
    for item in sorted_nodes:
        fact = fact_map.get(f"event_date:{item['event_key']}")
        date_label = item.get("event_date") or "待确认"
        note_parts = [item.get("tags") or "未标注标签"]
        if fact:
            note_parts.append(f"置信度 {float(fact.get('confidence', 0)):.2f}")
        st.markdown(
            f"""
            <div class="timeline-card">
                <div class="timeline-date">{_safe_text(date_label)}</div>
                <div class="timeline-title">{_safe_text(item.get("title"))}</div>
                <div class="timeline-note">{_safe_text(" / ".join(note_parts), 90)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_topic_cards(records_df) -> None:
    import streamlit as st

    if records_df.empty:
        st.info("当前范围没有热点议题可展示。")
        return

    topic_counter = Counter(records_df["topic_label"])
    total = max(len(records_df), 1)
    cards = []
    for rank, (topic, count) in enumerate(topic_counter.most_common(6), start=1):
        share = round(count / total * 100, 1)
        width = max(share, 8)
        cards.append(
            (
                f'<div class="topic-card">'
                f'<div class="topic-rank">{rank}</div>'
                f'<div class="topic-body">'
                f'<div class="topic-name">{_safe_text(topic_title(topic))}</div>'
                f'<div class="topic-bar"><div class="topic-fill" style="width: {width}%"></div></div>'
                f'</div>'
                f'<div class="topic-count">{count}</div>'
                f"</div>"
            )
        )
    st.markdown(f"<div class='topic-grid'>{''.join(cards)}</div>", unsafe_allow_html=True)


def _sample_chip(label: str, tone: str) -> str:
    bg, fg = RISK_STYLES.get(tone, ("#EEF2F7", PRIMARY_COLOR))
    return (
        f"<span class='sample-chip' style='background:{bg}; color:{fg};'>"
        f"{_safe_text(label, 18)}</span>"
    )


def _render_sample_cards(records_df, *, positive: bool) -> None:
    import streamlit as st

    if records_df.empty:
        st.info("当前范围没有可展示的样本。")
        return

    if positive:
        sample_df = records_df[records_df["sentiment_label"].isin({"weak_positive", "strong_positive"})].copy()
        sample_df = sample_df.sort_values(
            by=["like_count", "reply_count", "publish_time"],
            ascending=[False, False, False],
        ).head(4)
        empty_message = "当前范围内还没有明显的正向亮点样本。"
    else:
        sample_df = records_df[records_df["risk_level"].isin({"high", "critical"})].copy()
        sample_df = sample_df.sort_values(
            by=["risk_score", "publish_time"],
            ascending=[False, False],
        ).head(5)
        empty_message = "当前范围内没有 high / critical 风险样本。"

    if sample_df.empty:
        st.info(empty_message)
        return

    for _, item in sample_df.iterrows():
        risk_label = str(item.get("risk_level") or "low")
        chip = _sample_chip(
            "正向反馈" if positive else risk_label.upper(),
            "low" if positive else risk_label,
        )
        meta = f"{item.get('platform', 'unknown')} · {str(item.get('publish_time', ''))[:10]}"
        footer_bits = []
        if item.get("event_key"):
            footer_bits.append(str(item["event_key"]))
        footer_bits.append(f"点赞 {int(item.get('like_count', 0) or 0)}")
        footer_bits.append(f"回复 {int(item.get('reply_count', 0) or 0)}")
        st.markdown(
            f"""
            <div class="sample-card">
                <div class="sample-topline">
                    {chip}
                    <span class="sample-meta">{_safe_text(meta)}</span>
                </div>
                <div class="sample-title">{_safe_text(item.get("source_title"), 42)}</div>
                <div class="sample-content">{_safe_text(item.get("content"), 170)}</div>
                <div class="sample-footer">{_safe_text(" / ".join(footer_bits), 80)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _normalize_date_input(value, min_date: date, max_date: date) -> tuple[date, date]:
    if isinstance(value, tuple) and len(value) == 2:
        return value[0], value[1]
    if isinstance(value, list) and len(value) == 2:
        return value[0], value[1]
    if isinstance(value, date):
        return value, value
    return min_date, max_date


def _infer_entity_hint(records_df, selected_campaign: str) -> str:
    if not records_df.empty:
        candidates = [item for item in records_df["entity_name"].tolist() if str(item or "").strip()]
        if candidates:
            return Counter(candidates).most_common(1)[0][0]
    return selected_campaign


def _default_request(entity_hint: str, selected_campaign: str) -> str:
    if selected_campaign != "全部数据" and entity_hint:
        return (
            f"请分析 {entity_hint} 当前 campaign 的热点议题、风险点、宣传节点表现和讨论重心变化，"
            "输出适合运营复盘的结论。"
        )
    return "请总结当前数据库整体舆情，重点看热点议题、风险点和近期趋势。"


def main() -> None:
    import pandas as pd
    import streamlit as st

    st.set_page_config(page_title="Starrail Radar", layout="wide")
    _inject_styles()

    config = get_config()
    overview = load_database_overview(config.db_path)

    if overview["raw_post_count"] == 0:
        st.title("Starrail Radar")
        st.warning("当前数据库还没有数据。请先运行采集或 demo pipeline。")
        return

    campaign_names = [
        item["campaign_name"]
        for item in overview["campaign_breakdown"]
        if item.get("campaign_name")
    ]
    campaign_options = campaign_names + ["全部数据"]
    default_campaign = campaign_names[0] if campaign_names else "全部数据"

    with st.sidebar:
        st.markdown(
            """
            <div style="padding: 1rem 0 1.2rem 0; border-bottom: 1px solid rgba(200,169,110,0.15); margin-bottom: 1rem;">
                <div style="font-size:0.7rem; letter-spacing:0.2em; text-transform:uppercase; color:#8a9bb8; margin-bottom:0.4rem;">Starrail Radar</div>
                <div style="font-size:1.25rem; font-weight:700; background:linear-gradient(90deg,#c8a96e,#7b9fd4); -webkit-background-clip:text; -webkit-text-fill-color:transparent; background-clip:text;">舆情监测看板</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        selected_campaign = st.selectbox(
            "案例范围",
            campaign_options,
            index=campaign_options.index(default_campaign),
        )

    scoped_records = load_analysis_records(
        db_path=config.db_path,
        campaign_name=None if selected_campaign == "全部数据" else selected_campaign,
        limit=5000,
    )
    records_df = pd.DataFrame(scoped_records)
    if records_df.empty:
        st.warning("当前案例没有可展示记录。")
        return

    records_df["metric_date"] = pd.to_datetime(records_df["metric_date"], errors="coerce").dt.date
    records_df["publish_time"] = pd.to_datetime(records_df["publish_time"], errors="coerce")
    records_df["publish_time_display"] = records_df["publish_time"].dt.strftime("%Y-%m-%d").fillna("")

    min_date = records_df["metric_date"].min()
    max_date = records_df["metric_date"].max()
    platform_options = sorted(records_df["platform"].dropna().unique().tolist())

    with st.sidebar:
        selected_platforms = st.multiselect("平台筛选", platform_options, default=platform_options)
        selected_relevance = st.selectbox(
            "相关性筛选",
            ["全部相关性", "strong", "medium", "weak", "unknown"],
            index=0,
        )
        date_value = st.date_input(
            "时间范围",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date,
        )
        st.markdown(
            f"""
            <div style="margin-top:1.5rem; padding:0.85rem; border-radius:12px; background:rgba(200,169,110,0.06); border:1px solid rgba(200,169,110,0.12);">
                <div style="font-size:0.7rem; letter-spacing:0.1em; text-transform:uppercase; color:#8a9bb8; margin-bottom:0.5rem;">数据库状态</div>
                <div style="font-size:1.1rem; font-weight:700; color:#c8a96e;">{overview['raw_post_count']}</div>
                <div style="font-size:0.75rem; color:#8a9bb8; margin-bottom:0.4rem;">原始评论</div>
                <div style="font-size:1.1rem; font-weight:700; color:#7b9fd4;">{overview['analysis_result_count']}</div>
                <div style="font-size:0.75rem; color:#8a9bb8;">分析结果</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    start_date, end_date = _normalize_date_input(date_value, min_date, max_date)

    filtered_df = records_df.copy()
    if selected_platforms:
        filtered_df = filtered_df[filtered_df["platform"].isin(selected_platforms)]
    if selected_relevance != "全部相关性":
        filtered_df = filtered_df[filtered_df["relevance_label"] == selected_relevance]
    filtered_df = filtered_df[
        (filtered_df["metric_date"] >= start_date) & (filtered_df["metric_date"] <= end_date)
    ].copy()

    campaign_events = (
        load_event_nodes(config.db_path, campaign_name=selected_campaign)
        if selected_campaign != "全部数据"
        else []
    )
    confirmed_facts = (
        load_facts(config.db_path, campaign_name=selected_campaign)
        if selected_campaign != "全部数据"
        else []
    )

    entity_hint = _infer_entity_hint(filtered_df if not filtered_df.empty else records_df, selected_campaign)
    title = _format_scope_title(selected_campaign, entity_hint)
    summary = _build_scope_summary(filtered_df, selected_campaign)
    pills = [
        f"范围：{selected_campaign}",
        f"平台：{' / '.join(selected_platforms) if selected_platforms else '全部'}",
        f"日期：{start_date} 至 {end_date}",
        f"相关性：{selected_relevance}",
    ]

    _render_hero(title, summary, pills)

    if filtered_df.empty:
        st.warning("筛选后没有可展示记录，建议放宽平台、日期或相关性条件。")
        return

    _render_metric_cards(filtered_df)

    # Row 2: 趋势图全宽
    st.markdown("<div class='section-heading'>讨论趋势</div>", unsafe_allow_html=True)
    _render_trend_chart(filtered_df, campaign_events)

    # Row 3: 热点议题 | 宣传节点
    col_topic, col_timeline = st.columns([1, 1], gap="large")
    with col_topic:
        st.markdown("<div class='section-heading'>热点议题</div>", unsafe_allow_html=True)
        _render_topic_cards(filtered_df)
    with col_timeline:
        st.markdown("<div class='section-heading'>宣传节点</div>", unsafe_allow_html=True)
        _render_event_timeline(campaign_events, confirmed_facts)

    # Row 4: 平台分布（独立一行，给饼图足够空间）
    _, col_pie, _ = st.columns([1, 2, 1], gap="large")
    with col_pie:
        st.markdown("<div class='section-heading'>平台来源</div>", unsafe_allow_html=True)
        _render_platform_chart(filtered_df)

    # Row 4: 高风险样本 | 正向亮点
    col_risk, col_pos = st.columns([3, 2], gap="large")
    with col_risk:
        st.markdown("<div class='section-heading'>高风险样本</div>", unsafe_allow_html=True)
        _render_sample_cards(filtered_df, positive=False)
    with col_pos:
        st.markdown("<div class='section-heading'>正向亮点</div>", unsafe_allow_html=True)
        _render_sample_cards(filtered_df, positive=True)

    st.divider()
    st.markdown("<div class='section-heading'>分析工作台</div>", unsafe_allow_html=True)
    st.markdown(
        """
        <div class="assistant-note">
            这里保留原有 AI 助手能力，但把它从“主页面入口”调整成“基于当前数据库继续追问”的工作台。
            如果你希望重新跑规划与采集，也可以继续使用完整工作流按钮；只是这一步会比普通分析慢很多。
        </div>
        """,
        unsafe_allow_html=True,
    )

    user_request = st.text_area(
        "分析需求",
        value=_default_request(entity_hint, selected_campaign),
        height=140,
        help="建议明确写出角色、节点、平台或你想要的输出角度。",
    )
    st.caption("“重新规划并采集” 会重新跑一遍完整工作流，适合刷新案例；只看现有结果时优先用“生成分析报告”。")

    action_left, action_right = st.columns(2)
    if action_left.button("生成分析报告", type="primary"):
        with st.spinner("正在基于当前数据库生成分析结果..."):
            try:
                result = run_analysis_assistant(user_request, config)
            except Exception as exc:  # pragma: no cover - depends on runtime services
                st.error(str(exc))
            else:
                st.markdown(result.markdown_report)
                with st.expander("解析后的请求"):
                    st.json(result.request.to_dict())
                with st.expander("结构化快照"):
                    st.json(result.snapshot)

    if action_right.button("重新规划并采集"):
        with st.spinner("正在重新规划、采集并生成分析..."):
            try:
                result = run_full_workflow_from_request(user_request, config)
            except Exception as exc:  # pragma: no cover - depends on runtime services
                st.error(str(exc))
            else:
                st.success("完整工作流已完成。刷新页面后即可看到新的 campaign 数据。")
                st.markdown(result.analysis_result.markdown_report)
                with st.expander("自动生成的采集计划"):
                    st.json(result.planning.job.to_dict())
                if result.generated_config_path:
                    st.caption(f"生成配置：{result.generated_config_path}")
                with st.expander("采集执行结果"):
                    st.json(result.collection_result)
                if result.resolution_result is not None:
                    with st.expander("事件事实解析结果"):
                        st.json(
                            {
                                "confirmed_facts": result.resolution_result.confirmed_facts,
                                "candidate_count": len(result.resolution_result.candidate_facts),
                            }
                        )


if __name__ == "__main__":
    main()
