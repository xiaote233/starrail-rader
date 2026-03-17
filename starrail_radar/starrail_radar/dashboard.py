from __future__ import annotations

from starrail_radar.assistant.workflow import run_analysis_assistant
from starrail_radar.config import get_config
from starrail_radar.db import (
    load_analysis_records,
    load_daily_metrics,
    load_database_overview,
    load_event_nodes,
    load_recent_high_risk_comments,
    load_topic_breakdown,
)
from starrail_radar.workflow_runner import run_full_workflow_from_request


def _build_campaign_metrics(records_df):
    import pandas as pd

    if records_df.empty:
        return pd.DataFrame()

    grouped_rows = []
    for (metric_date, platform), group in records_df.groupby(["metric_date", "platform"], dropna=False):
        weighted_count = float(group["relevance_score"].fillna(0).sum())
        avg_risk = (
            (group["risk_score"] * group["relevance_score"]).sum() / weighted_count if weighted_count else 0.0
        )
        grouped_rows.append(
            {
                "metric_date": metric_date,
                "platform": platform,
                "weighted_count": round(weighted_count, 2),
                "avg_risk": round(avg_risk, 2),
            }
        )
    return pd.DataFrame(grouped_rows).sort_values(["metric_date", "platform"])


def _add_event_markers(fig, event_nodes):
    for item in event_nodes:
        event_date = item.get("event_date")
        title = item.get("title") or item.get("event_key") or "event"
        if not event_date or str(event_date).startswith("unknown"):
            continue
        fig.add_vline(
            x=event_date,
            line_dash="dot",
            line_color="#d95f02",
            line_width=1,
            annotation_text=title,
            annotation_position="top left",
        )


def main() -> None:
    import pandas as pd
    import plotly.express as px
    import plotly.graph_objects as go
    import streamlit as st

    config = get_config()
    metrics = load_daily_metrics(config.db_path, limit=180)
    risk_comments = load_recent_high_risk_comments(config.db_path, limit=10)
    topic_breakdown = load_topic_breakdown(config.db_path, limit=10)
    overview = load_database_overview(config.db_path)

    st.set_page_config(page_title="Starrail Radar", layout="wide")
    st.title("Starrail Radar")
    st.caption("MVP dashboard for Star Rail community monitoring")

    if not metrics and overview["raw_post_count"] == 0:
        st.warning("No data found. Run `python -m starrail_radar.scripts.run_demo_pipeline` first.")
        return

    metrics_df = pd.DataFrame(metrics)
    topic_df = pd.DataFrame(topic_breakdown)
    risk_df = pd.DataFrame(risk_comments)
    campaign_options = ["All Data"] + [
        item["campaign_name"]
        for item in overview["campaign_breakdown"]
        if item.get("campaign_name")
    ]

    overview_tab, assistant_tab = st.tabs(["Overview", "AI Assistant"])

    with overview_tab:
        selected_campaign = st.selectbox("Campaign Scope", campaign_options)

        if selected_campaign != "All Data":
            records = load_analysis_records(
                db_path=config.db_path,
                campaign_name=selected_campaign,
                limit=5000,
            )
            records_df = pd.DataFrame(records)
            campaign_metrics_df = _build_campaign_metrics(records_df)
            campaign_events = load_event_nodes(config.db_path, campaign_name=selected_campaign)

            if records_df.empty or campaign_metrics_df.empty:
                st.warning("No campaign records found for the selected scope.")
            else:
                latest_date = campaign_metrics_df["metric_date"].max()
                latest_df = campaign_metrics_df[campaign_metrics_df["metric_date"] == latest_date]

                weighted_total = records_df["relevance_score"].sum()
                col1, col2, col3 = st.columns(3)
                col1.metric("Latest date", latest_date)
                col2.metric("Weighted records", f"{weighted_total:.2f}")
                col3.metric("Avg risk", f"{latest_df['avg_risk'].mean():.2f}")

                left, right = st.columns([2, 1])
                with left:
                    trend_fig = go.Figure()
                    for platform in sorted(campaign_metrics_df["platform"].dropna().unique()):
                        platform_df = campaign_metrics_df[campaign_metrics_df["platform"] == platform]
                        trend_fig.add_trace(
                            go.Scatter(
                                x=platform_df["metric_date"],
                                y=platform_df["weighted_count"],
                                mode="lines+markers",
                                name=platform,
                            )
                        )
                    _add_event_markers(trend_fig, campaign_events)
                    trend_fig.update_layout(title=f"Weighted Campaign Trend: {selected_campaign}")
                    trend_fig.update_xaxes(title="Date")
                    trend_fig.update_yaxes(title="Weighted Comment Volume")
                    st.plotly_chart(trend_fig, use_container_width=True)

                with right:
                    relevance_df = (
                        records_df.groupby("relevance_label", dropna=False)["relevance_score"]
                        .sum()
                        .reset_index()
                        .sort_values("relevance_score", ascending=False)
                    )
                    relevance_fig = px.bar(
                        relevance_df,
                        x="relevance_label",
                        y="relevance_score",
                        color="relevance_label",
                        title="Relevance Weight Breakdown",
                    )
                    st.plotly_chart(relevance_fig, use_container_width=True)

                bottom_left, bottom_right = st.columns([1, 2])
                with bottom_left:
                    st.subheader("Event Timeline")
                    st.dataframe(pd.DataFrame(campaign_events), use_container_width=True, hide_index=True)

                with bottom_right:
                    st.subheader("Recent High Risk Comments")
                    filtered_risk_df = risk_df[risk_df["campaign_name"] == selected_campaign] if not risk_df.empty else risk_df
                    if filtered_risk_df.empty:
                        st.info("No high risk comments found.")
                    else:
                        st.dataframe(filtered_risk_df, use_container_width=True, hide_index=True)
        else:
            latest_date = metrics_df["metric_date"].max()
            latest_df = metrics_df[metrics_df["metric_date"] == latest_date]

            col1, col2, col3 = st.columns(3)
            col1.metric("Latest date", latest_date)
            col2.metric("Avg heat", f"{latest_df['heat_score'].mean():.2f}")
            col3.metric("Avg risk", f"{latest_df['risk_score'].mean():.2f}")

            left, right = st.columns([2, 1])
            with left:
                trend_fig = px.line(
                    metrics_df.sort_values(["metric_date", "platform"]),
                    x="metric_date",
                    y="heat_score",
                    color="platform",
                    markers=True,
                    title="Heat Score Trend",
                )
                st.plotly_chart(trend_fig, use_container_width=True)

            with right:
                risk_fig = px.bar(
                    latest_df.sort_values("risk_score", ascending=False),
                    x="platform",
                    y="risk_score",
                    color="platform",
                    title=f"Risk Score on {latest_date}",
                )
                st.plotly_chart(risk_fig, use_container_width=True)

            bottom_left, bottom_right = st.columns([1, 2])
            with bottom_left:
                st.subheader("Topic Breakdown")
                st.dataframe(topic_df, use_container_width=True, hide_index=True)

            with bottom_right:
                st.subheader("Recent High Risk Comments")
                if risk_df.empty:
                    st.info("No high risk comments found.")
                else:
                    st.dataframe(risk_df, use_container_width=True, hide_index=True)

    with assistant_tab:
        st.subheader("Natural-Language Sentiment Assistant")
        st.caption("Type a request, and the workflow will parse the task, query the database, and generate a report.")

        default_request = (
            "请分析火花从立绘公布、技能设计v1-v3、4.0大版本PV、角色PV发布到正式上线期间的舆情变化，"
            "重点关注宣传效果、风险点、讨论重心变化以及时间节点。"
        )
        user_request = st.text_area(
            "Analysis Request",
            value=default_request,
            height=140,
            help="You can describe platforms, dates, keywords, and the kind of output you want.",
        )

        action_left, action_right = st.columns(2)

        if action_left.button("Run AI Analysis", type="primary"):
            with st.spinner("Running AI workflow..."):
                try:
                    result = run_analysis_assistant(user_request, config)
                except Exception as exc:
                    st.error(str(exc))
                else:
                    st.markdown(result.markdown_report)
                    with st.expander("Parsed Request"):
                        st.json(result.request.to_dict())
                    with st.expander("Structured Snapshot"):
                        st.json(result.snapshot)

        if action_right.button("Run Full Workflow"):
            with st.spinner("Planning, collecting, and analyzing..."):
                try:
                    result = run_full_workflow_from_request(user_request, config)
                except Exception as exc:
                    st.error(str(exc))
                else:
                    st.success("Full workflow completed.")
                    st.markdown(result.analysis_result.markdown_report)
                    with st.expander("Auto-Generated Collection Plan"):
                        st.json(result.planning.job.to_dict())
                    if result.generated_config_path:
                        st.caption(f"Generated config: {result.generated_config_path}")
                    with st.expander("Collection Result"):
                        st.json(result.collection_result)
                    if result.resolution_result is not None:
                        with st.expander("Resolved Event Facts"):
                            st.json(
                                {
                                    "confirmed_facts": result.resolution_result.confirmed_facts,
                                    "candidate_count": len(result.resolution_result.candidate_facts),
                                }
                            )


if __name__ == "__main__":
    main()
