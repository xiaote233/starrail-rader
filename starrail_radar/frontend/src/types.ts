export type CampaignBreakdownItem = {
  campaign_name: string
  count: number
}

export type PlatformBreakdownItem = {
  platform: string
  count: number
}

export type DatabaseOverview = {
  raw_post_count: number
  analysis_result_count: number
  date_range: {
    start: string | null
    end: string | null
  }
  campaign_breakdown: CampaignBreakdownItem[]
  platform_breakdown: PlatformBreakdownItem[]
}

export type OverviewResponse = {
  overview: DatabaseOverview
  events: EventNode[]
  knowledge_summary: {
    entities: string[]
    companies: string[]
    industry_docs: string[]
  }
}

export type RecordItem = {
  platform: string
  publish_time: string
  metric_date: string
  author_name: string
  content: string
  campaign_name: string
  event_key: string
  source_title: string
  source_keywords: string
  like_count: number
  reply_count: number
  entity_name: string
  topic_label: string
  aspect_label: string
  sentiment_label: string
  sentiment_score: number
  risk_level: string
  risk_score: number
  relevance_label: string
  relevance_score: number
  relevance_reason: string
}

export type RecordsResponse = {
  records: RecordItem[]
}

export type EventNode = {
  campaign_name: string
  event_key: string
  title: string
  event_date: string
  notes: string
  tags: string
  metadata: string
}

export type EventsResponse = {
  events: EventNode[]
}

export type FactSource = {
  source_url: string
  source_title: string
  source_type: string
  source_published_at: string
  metadata: string
}

export type FactItem = {
  id: number
  campaign_name: string
  entity_name: string
  fact_key: string
  fact_value: string
  value_type: string
  confidence: number
  status: string
  resolver: string
  metadata: string
  updated_at: string
  sources: FactSource[]
}

export type FactsResponse = {
  facts: FactItem[]
}

export type AnalyzeResponse = {
  request: Record<string, unknown>
  snapshot: Record<string, unknown>
  markdown_report: string
}

export type WorkflowResponse = {
  planning: {
    entity: string
    planner_mode: string
    knowledge_source: string | null
    job: Record<string, unknown>
    generated_config_path: string | null
  }
  resolution_result: {
    campaign_name: string
    entity_name: string
    confirmed_facts: Array<Record<string, unknown>>
    candidate_count: number
  } | null
  collection_result: Record<string, unknown>
  analysis_result: {
    request: Record<string, unknown>
    snapshot: Record<string, unknown>
    markdown_report: string
    saved_report_path: string | null
  }
}

export type TrendPoint = {
  metricDate: string
  commentCount: number
  weightedCount: number
  avgRisk: number
  highRiskCount: number
}

export type TopicMetric = {
  key: string
  label: string
  count: number
  share: number
}

export type SummaryMetrics = {
  totalRecords: number
  highRiskCount: number
  positiveCount: number
  platformCount: number
  relatedCount: number
  dateSpan: number
}
