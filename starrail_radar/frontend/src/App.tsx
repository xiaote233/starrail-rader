import { useEffect, useState } from 'react'
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  Pie,
  PieChart,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  fetchEvents,
  fetchFacts,
  fetchOverview,
  fetchRecords,
  requestAnalysis,
  runFullWorkflow,
} from './api'
import type {
  EventNode,
  FactItem,
  OverviewResponse,
  RecordItem,
  SummaryMetrics,
  TopicMetric,
  TrendPoint,
} from './types'

type ReportSection = {
  title: string
  bullets: string[]
  paragraphs: string[]
}

const PRIMARY_COLOR = '#C8A96E'
const ACCENT_COLOR = '#7B9FD4'
const POSITIVE_COLOR = '#6EC8A9'
const DANGER_COLOR = '#FF7B7B'

const TOPIC_TITLES: Record<string, string> = {
  plot_story: '剧情与演出',
  event_gameplay: '活动体验',
  character_power: '角色强度',
  gacha_economy: '卡池与福利',
  bug_performance: '性能与 Bug',
  ops_communication: '运营沟通',
  art_audio: '美术与音乐',
  general_discussion: '综合讨论',
}

function topicTitle(topic: string) {
  return TOPIC_TITLES[topic] || topic || '综合讨论'
}

function clampText(value: string | undefined, limit = 120) {
  const text = (value || '').trim()
  if (!text) {
    return '未提供'
  }
  if (text.length <= limit) {
    return text
  }
  return `${text.slice(0, limit - 1).trim()}…`
}

function countBy<T>(items: T[], getKey: (item: T) => string) {
  const counter = new Map<string, number>()
  items.forEach((item) => {
    const key = getKey(item) || '未标注'
    counter.set(key, (counter.get(key) || 0) + 1)
  })

  return Array.from(counter.entries())
    .map(([key, count]) => ({ key, count }))
    .sort((a, b) => b.count - a.count)
}

function buildSummary(records: RecordItem[], scopeLabel: string) {
  if (records.length === 0) {
    return `${scopeLabel} 当前没有命中记录，建议扩大平台、时间范围或补充真实采集任务。`
  }

  const topPlatform = countBy(records, (item) => item.platform)[0]?.key || '未知平台'
  const topTopic = topicTitle(countBy(records, (item) => item.topic_label)[0]?.key || 'general_discussion')
  const highRiskCount = records.filter((item) => ['high', 'critical'].includes(item.risk_level)).length
  const dateStart = records[0]?.metric_date
  const dateEnd = records[records.length - 1]?.metric_date

  if (highRiskCount > 0) {
    return `当前范围共纳入 ${records.length} 条评论，主要来源于 ${topPlatform}；讨论重心集中在「${topTopic}」，时间覆盖 ${dateStart} 至 ${dateEnd}。当前共识别出 ${highRiskCount} 条高风险样本，需要重点复核。`
  }

  return `当前范围共纳入 ${records.length} 条评论，主要来源于 ${topPlatform}；讨论重心集中在「${topTopic}」，时间覆盖 ${dateStart} 至 ${dateEnd}。当前未出现明显高风险集中爆发，更接近平稳讨论态势。`
}

function inferEntityHint(records: RecordItem[], selectedCampaign: string) {
  const entity = countBy(
    records.filter((item) => Boolean(item.entity_name)),
    (item) => item.entity_name,
  )[0]?.key
  return entity || selectedCampaign
}

function buildDefaultRequest(entityHint: string, selectedCampaign: string) {
  if (selectedCampaign !== '全部数据' && entityHint && entityHint !== selectedCampaign) {
    return `请分析 ${entityHint} 当前 campaign 的热点议题、风险点、宣传节点表现和讨论重心变化，输出适合运营复盘的结论。`
  }
  return '请总结当前数据库整体舆情，重点看热点议题、风险点和近期趋势。'
}

function buildMetrics(records: RecordItem[]): SummaryMetrics {
  if (records.length === 0) {
    return {
      totalRecords: 0,
      highRiskCount: 0,
      positiveCount: 0,
      platformCount: 0,
      relatedCount: 0,
      dateSpan: 0,
    }
  }

  const dates = Array.from(new Set(records.map((item) => item.metric_date))).sort()
  const start = new Date(dates[0])
  const end = new Date(dates[dates.length - 1])
  const dateSpan = Math.max(1, Math.round((end.getTime() - start.getTime()) / 86400000) + 1)

  return {
    totalRecords: records.length,
    highRiskCount: records.filter((item) => ['high', 'critical'].includes(item.risk_level)).length,
    positiveCount: records.filter((item) =>
      ['weak_positive', 'strong_positive'].includes(item.sentiment_label),
    ).length,
    platformCount: new Set(records.map((item) => item.platform)).size,
    relatedCount: records.filter((item) => ['strong', 'medium'].includes(item.relevance_label)).length,
    dateSpan,
  }
}

function buildTrend(records: RecordItem[]): TrendPoint[] {
  const groups = new Map<string, RecordItem[]>()
  records.forEach((record) => {
    const bucket = groups.get(record.metric_date) || []
    bucket.push(record)
    groups.set(record.metric_date, bucket)
  })

  return Array.from(groups.entries())
    .sort((a, b) => a[0].localeCompare(b[0]))
    .map(([metricDate, group]) => {
      const weights = group.map((item) => (item.relevance_score > 0 ? item.relevance_score : 1))
      const weightedCount = weights.reduce((sum, current) => sum + current, 0)
      const avgRisk =
        group.reduce((sum, item, index) => sum + item.risk_score * weights[index], 0) / weightedCount

      return {
        metricDate,
        commentCount: group.length,
        weightedCount: Number(weightedCount.toFixed(2)),
        avgRisk: Number(avgRisk.toFixed(2)),
        highRiskCount: group.filter((item) => ['high', 'critical'].includes(item.risk_level)).length,
      }
    })
}

function buildTopicMetrics(records: RecordItem[]): TopicMetric[] {
  const totals = countBy(records, (item) => item.topic_label)
  const totalCount = Math.max(records.length, 1)
  return totals.slice(0, 6).map(({ key, count }) => ({
    key,
    label: topicTitle(key),
    count,
    share: Number(((count / totalCount) * 100).toFixed(1)),
  }))
}

function buildPlatformMetrics(records: RecordItem[]) {
  return countBy(records, (item) => item.platform).map(({ key, count }) => ({
    name: key,
    value: count,
  }))
}

function buildEventMarkers(events: EventNode[]) {
  const buckets = new Map<string, string[]>()
  events.forEach((event) => {
    if (!event.event_date || event.event_date.startsWith('unknown')) {
      return
    }
    const labels = buckets.get(event.event_date) || []
    labels.push(event.title)
    buckets.set(event.event_date, labels)
  })

  return Array.from(buckets.entries())
    .sort((a, b) => a[0].localeCompare(b[0]))
    .map(([date, titles]) => ({
      date,
      label: titles.join(' / '),
    }))
}

function pickRiskSamples(records: RecordItem[]) {
  return [...records]
    .filter((item) => ['high', 'critical'].includes(item.risk_level))
    .sort((a, b) => b.risk_score - a.risk_score || b.publish_time.localeCompare(a.publish_time))
    .slice(0, 5)
}

function pickPositiveSamples(records: RecordItem[]) {
  return [...records]
    .filter((item) => ['weak_positive', 'strong_positive'].includes(item.sentiment_label))
    .sort(
      (a, b) =>
        b.like_count - a.like_count ||
        b.reply_count - a.reply_count ||
        b.publish_time.localeCompare(a.publish_time),
    )
    .slice(0, 4)
}

function buildFactMap(facts: FactItem[]) {
  const map = new Map<string, FactItem>()
  facts.forEach((fact) => {
    map.set(fact.fact_key, fact)
  })
  return map
}

function parseMarkdownReport(markdown: string): ReportSection[] {
  const lines = markdown.replace(/\r/g, '').split('\n')
  const sections: ReportSection[] = []
  let current: ReportSection = {
    title: '',
    bullets: [],
    paragraphs: [],
  }

  const pushCurrent = () => {
    if (current.bullets.length > 0 || current.paragraphs.length > 0 || current.title) {
      sections.push(current)
    }
  }

  lines.forEach((line) => {
    const trimmed = line.trim()
    if (!trimmed) {
      return
    }

    if (trimmed.startsWith('# ')) {
      pushCurrent()
      current = {
        title: trimmed.slice(2).trim(),
        bullets: [],
        paragraphs: [],
      }
      return
    }

    if (trimmed.startsWith('- ')) {
      current.bullets.push(trimmed.slice(2).trim())
      return
    }

    current.paragraphs.push(trimmed.replace(/^##\s+/, ''))
  })

  pushCurrent()
  return sections.filter((section) => section.title || section.bullets.length > 0 || section.paragraphs.length > 0)
}

function MetricCard({ label, value, caption }: { label: string; value: string; caption: string }) {
  return (
    <article className="metric-card">
      <div className="metric-label">{label}</div>
      <div className="metric-value">{value}</div>
      <p className="metric-caption">{caption}</p>
    </article>
  )
}

function SampleCard({ record, positive = false }: { record: RecordItem; positive?: boolean }) {
  return (
    <article className="sample-card">
      <div className="sample-topline">
        <span className={`pill ${positive ? 'risk-low' : `risk-${record.risk_level || 'low'}`}`}>
          {positive ? '正向反馈' : record.risk_level || 'low'}
        </span>
        <span className="sample-meta">
          {record.platform} · {record.publish_time.slice(0, 10)}
        </span>
      </div>
      <div className="sample-title">{clampText(record.source_title || topicTitle(record.topic_label), 44)}</div>
      <p className="sample-content">{clampText(record.content, 180)}</p>
      <div className="sample-footer">
        {[record.event_key || 'general', `点赞 ${record.like_count}`, `回复 ${record.reply_count}`].join(' / ')}
      </div>
    </article>
  )
}

function TopicCard({ topic, rank }: { topic: TopicMetric; rank: number }) {
  return (
    <article className="topic-card">
      <div className="topic-rank">{rank}</div>
      <div className="topic-body">
        <div className="topic-name">{topic.label}</div>
        <div className="topic-bar">
          <div className="topic-fill" style={{ width: `${Math.max(topic.share, 8)}%` }} />
        </div>
      </div>
      <div className="topic-count">{topic.count}</div>
    </article>
  )
}

function ReportSectionCard({ section }: { section: ReportSection }) {
  return (
    <article className="report-section-card">
      <div className="report-section-title">{section.title}</div>
      {section.paragraphs.map((paragraph, index) => (
        <p key={`${section.title}-p-${index}`} className="report-paragraph">
          {paragraph}
        </p>
      ))}
      {section.bullets.length > 0 ? (
        <ul className="report-bullets">
          {section.bullets.map((bullet, index) => (
            <li key={`${section.title}-b-${index}`}>{bullet}</li>
          ))}
        </ul>
      ) : null}
    </article>
  )
}

function App() {
  const [overview, setOverview] = useState<OverviewResponse | null>(null)
  const [selectedCampaign, setSelectedCampaign] = useState('全部数据')
  const [rawRecords, setRawRecords] = useState<RecordItem[]>([])
  const [events, setEvents] = useState<EventNode[]>([])
  const [facts, setFacts] = useState<FactItem[]>([])
  const [selectedPlatforms, setSelectedPlatforms] = useState<string[]>([])
  const [selectedRelevance, setSelectedRelevance] = useState('all')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [analysisRequest, setAnalysisRequest] = useState('')
  const [analysisReport, setAnalysisReport] = useState('')
  const [analysisLoading, setAnalysisLoading] = useState(false)
  const [workflowLoading, setWorkflowLoading] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [statusMessage, setStatusMessage] = useState('')

  async function loadCampaignData(campaignName: string) {
    const campaign = campaignName === '全部数据' ? undefined : campaignName
    const [recordsResponse, eventsResponse, factsResponse] = await Promise.all([
      fetchRecords(campaign),
      campaign ? fetchEvents(campaign) : Promise.resolve({ events: [] }),
      campaign ? fetchFacts(campaign) : Promise.resolve({ facts: [] }),
    ])

    const sortedRecords = [...recordsResponse.records].sort((a, b) => a.metric_date.localeCompare(b.metric_date))
    setRawRecords(sortedRecords)
    setEvents(eventsResponse.events)
    setFacts(factsResponse.facts)

    const platforms = Array.from(new Set(sortedRecords.map((item) => item.platform))).sort()
    setSelectedPlatforms(platforms)
    setSelectedRelevance('all')

    const dates = Array.from(new Set(sortedRecords.map((item) => item.metric_date))).sort()
    setStartDate(dates[0] || '')
    setEndDate(dates[dates.length - 1] || '')

    const entityHint = inferEntityHint(sortedRecords, campaignName)
    setAnalysisRequest(buildDefaultRequest(entityHint, campaignName))
  }

  async function bootstrap() {
    try {
      setLoading(true)
      setError('')
      const overviewResponse = await fetchOverview()
      setOverview(overviewResponse)

      const defaultCampaign =
        overviewResponse.overview.campaign_breakdown.find((item) => item.campaign_name)?.campaign_name ||
        '全部数据'
      setSelectedCampaign(defaultCampaign)
      await loadCampaignData(defaultCampaign)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : '加载前端数据失败。')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void bootstrap()
  }, [])

  async function handleCampaignChange(nextCampaign: string) {
    try {
      setLoading(true)
      setSelectedCampaign(nextCampaign)
      setStatusMessage('')
      setAnalysisReport('')
      await loadCampaignData(nextCampaign)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : '切换案例失败。')
    } finally {
      setLoading(false)
    }
  }

  async function handleRunAnalysis() {
    try {
      setAnalysisLoading(true)
      setStatusMessage('')
      const response = await requestAnalysis(analysisRequest)
      setAnalysisReport(response.markdown_report)
    } catch (requestError) {
      setStatusMessage(requestError instanceof Error ? requestError.message : '生成分析报告失败。')
    } finally {
      setAnalysisLoading(false)
    }
  }

  async function handleRunWorkflow() {
    try {
      setWorkflowLoading(true)
      setStatusMessage('')
      const response = await runFullWorkflow(analysisRequest)
      setAnalysisReport(response.analysis_result.markdown_report)
      await bootstrap()
      const nextCampaign = (response.planning.job as { campaign_name?: string }).campaign_name
      if (nextCampaign) {
        setSelectedCampaign(nextCampaign)
      }
      setStatusMessage('完整工作流已完成，页面数据已刷新。')
    } catch (requestError) {
      setStatusMessage(requestError instanceof Error ? requestError.message : '完整工作流执行失败。')
    } finally {
      setWorkflowLoading(false)
    }
  }

  const filteredRecords = rawRecords.filter((record) => {
    const platformMatch = selectedPlatforms.length === 0 || selectedPlatforms.includes(record.platform)
    const relevanceMatch = selectedRelevance === 'all' || record.relevance_label === selectedRelevance
    const startMatch = !startDate || record.metric_date >= startDate
    const endMatch = !endDate || record.metric_date <= endDate
    return platformMatch && relevanceMatch && startMatch && endMatch
  })

  const entityHint = inferEntityHint(filteredRecords.length > 0 ? filteredRecords : rawRecords, selectedCampaign)
  const summary = buildSummary(filteredRecords, selectedCampaign)
  const metrics = buildMetrics(filteredRecords)
  const trend = buildTrend(filteredRecords)
  const topics = buildTopicMetrics(filteredRecords)
  const platformMetrics = buildPlatformMetrics(filteredRecords)
  const riskSamples = pickRiskSamples(filteredRecords)
  const positiveSamples = pickPositiveSamples(filteredRecords)
  const eventMarkers = buildEventMarkers(events)
  const factMap = buildFactMap(facts)
  const eventMarkerMap = new Map(eventMarkers.map((marker) => [marker.date, marker.label]))
  const platformOptions = Array.from(new Set(rawRecords.map((item) => item.platform))).sort()
  const campaignOptions = overview
    ? [
        ...overview.overview.campaign_breakdown
          .filter((item) => item.campaign_name)
          .map((item) => item.campaign_name),
        '全部数据',
      ]
    : ['全部数据']
  const parsedReport = analysisReport ? parseMarkdownReport(analysisReport) : []
  const dominantTopic = topics[0]?.label || '综合讨论'
  const leadPlatform = platformMetrics[0]?.name || '未识别'
  const positiveRatio = metrics.totalRecords
    ? Math.round((metrics.positiveCount / metrics.totalRecords) * 100)
    : 0

  if (loading && !overview) {
    return <div className="state-shell">正在加载 React 前端看板…</div>
  }

  if (error && !overview) {
    return <div className="state-shell error">{error}</div>
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="sidebar-kicker">Starrail Radar</div>
          <h1>舆情监测看板</h1>
          <p className="sidebar-subtitle">React 版案例复盘台，沿用现有 FastAPI 数据链路。</p>
        </div>

        <section className="sidebar-section">
          <div className="section-label">案例范围</div>
          <select value={selectedCampaign} onChange={(event) => void handleCampaignChange(event.target.value)}>
            {campaignOptions.map((campaign) => (
              <option key={campaign} value={campaign}>
                {campaign}
              </option>
            ))}
          </select>
        </section>

        <section className="sidebar-section">
          <div className="section-label">平台筛选</div>
          <div className="checkbox-group">
            {platformOptions.map((platform) => (
              <label key={platform} className="checkbox-item">
                <input
                  type="checkbox"
                  checked={selectedPlatforms.includes(platform)}
                  onChange={(event) => {
                    if (event.target.checked) {
                      setSelectedPlatforms([...selectedPlatforms, platform].sort())
                    } else {
                      setSelectedPlatforms(selectedPlatforms.filter((item) => item !== platform))
                    }
                  }}
                />
                <span>{platform}</span>
              </label>
            ))}
          </div>
        </section>

        <section className="sidebar-section">
          <div className="section-label">相关性筛选</div>
          <select value={selectedRelevance} onChange={(event) => setSelectedRelevance(event.target.value)}>
            <option value="all">全部相关性</option>
            <option value="strong">strong</option>
            <option value="medium">medium</option>
            <option value="weak">weak</option>
            <option value="unknown">unknown</option>
          </select>
        </section>

        <section className="sidebar-section">
          <div className="section-label">时间范围</div>
          <input
            type="date"
            value={startDate}
            min={rawRecords[0]?.metric_date || ''}
            max={endDate || rawRecords[rawRecords.length - 1]?.metric_date || ''}
            onChange={(event) => setStartDate(event.target.value)}
          />
          <input
            type="date"
            value={endDate}
            min={startDate || rawRecords[0]?.metric_date || ''}
            max={rawRecords[rawRecords.length - 1]?.metric_date || ''}
            onChange={(event) => setEndDate(event.target.value)}
          />
        </section>

        {overview ? (
          <section className="db-status card">
            <div className="section-label">数据库状态</div>
            <div className="db-stat-value gold">{overview.overview.raw_post_count}</div>
            <div className="muted">原始评论</div>
            <div className="db-stat-value blue">{overview.overview.analysis_result_count}</div>
            <div className="muted">分析结果</div>
          </section>
        ) : null}

        <section className="sidebar-footnote">
          <div className="section-label">当前焦点</div>
          <div className="sidebar-footnote-title">{entityHint}</div>
          <p className="sidebar-footnote-text">
            主平台 {leadPlatform}，最热议题为 {dominantTopic}，当前正向反馈占比约 {positiveRatio}%。
          </p>
        </section>
      </aside>

      <main className="main">
        <section className="hero-shell">
          <div className="hero-grid">
            <div className="hero-copy">
              <div className="hero-kicker">Campaign Review / React Frontend</div>
              <h2 className="hero-title">
                {selectedCampaign === '全部数据' ? '星穹铁道社区舆情总览台' : `${entityHint} 宣传链路舆情复盘台`}
              </h2>
              <p className="hero-summary">{summary}</p>
              <div className="hero-pills">
                <span className="scope-pill">范围：{selectedCampaign}</span>
                <span className="scope-pill">
                  平台：{selectedPlatforms.length > 0 ? selectedPlatforms.join(' / ') : '全部'}
                </span>
                <span className="scope-pill">
                  日期：{startDate || '未设置'} 至 {endDate || '未设置'}
                </span>
                <span className="scope-pill">
                  相关性：{selectedRelevance === 'all' ? '全部相关性' : selectedRelevance}
                </span>
              </div>
            </div>

            <aside className="hero-aside">
              <div className="hero-sidecard">
                <div className="hero-side-label">案例速览</div>
                <div className="hero-side-item">
                  <span>主平台</span>
                  <strong>{leadPlatform}</strong>
                </div>
                <div className="hero-side-item">
                  <span>主议题</span>
                  <strong>{dominantTopic}</strong>
                </div>
                <div className="hero-side-item">
                  <span>正向占比</span>
                  <strong>{positiveRatio}%</strong>
                </div>
                <div className="hero-side-item">
                  <span>节点数量</span>
                  <strong>{events.length}</strong>
                </div>
              </div>
            </aside>
          </div>
        </section>

        {error ? <div className="inline-alert error">{error}</div> : null}
        {filteredRecords.length === 0 ? (
          <div className="inline-alert">筛选后没有可展示记录，建议放宽平台、日期或相关性条件。</div>
        ) : (
          <>
            <section className="metrics-grid">
              <MetricCard label="入库样本" value={`${metrics.totalRecords}`} caption="当前筛选范围内实际参与分析的评论数量。" />
              <MetricCard label="高风险样本" value={`${metrics.highRiskCount}`} caption="被判定为 high / critical 的样本数量。" />
              <MetricCard label="平台覆盖" value={`${metrics.platformCount}`} caption="当前页面命中的真实平台数量。" />
              <MetricCard label="时间跨度" value={`${metrics.dateSpan} 天`} caption={`强相关 / 中相关样本 ${metrics.relatedCount} 条。`} />
            </section>

            <section className="content-grid">
              <div className="panel tall-panel">
                <div className="panel-header">
                  <div>
                    <div className="panel-title">主趋势图</div>
                    <p className="panel-subtitle">把评论量、高风险样本和平均风险放在同一张图里，方便看节点前后的变化。</p>
                  </div>
                </div>
                <div className="event-rail">
                  {eventMarkers.length === 0 ? (
                    <div className="empty-text">当前没有可展示的事件节点。</div>
                  ) : (
                    eventMarkers.map((marker) => (
                      <div key={`${marker.date}-${marker.label}`} className="event-pill-card">
                        <span className="event-pill-date">{marker.date}</span>
                        <span className="event-pill-label">{marker.label}</span>
                      </div>
                    ))
                  )}
                </div>
                <ResponsiveContainer width="100%" height={360}>
                  <ComposedChart data={trend}>
                    <CartesianGrid stroke="rgba(200, 169, 110, 0.08)" vertical={false} />
                    <XAxis dataKey="metricDate" stroke="#8A9BB8" tickLine={false} axisLine={{ stroke: 'rgba(200, 169, 110, 0.12)' }} />
                    <YAxis yAxisId="left" stroke="#8A9BB8" tickLine={false} axisLine={false} />
                    <YAxis yAxisId="right" orientation="right" stroke="#8A9BB8" tickLine={false} axisLine={false} />
                    <Tooltip
                      contentStyle={{
                        background: 'rgba(10, 14, 35, 0.96)',
                        border: '1px solid rgba(200, 169, 110, 0.2)',
                        borderRadius: 12,
                        color: '#E8EAF0',
                      }}
                      formatter={(value, name, item) => {
                        const suffix =
                          item?.payload?.metricDate && eventMarkerMap.has(item.payload.metricDate)
                            ? ` · 节点：${eventMarkerMap.get(item.payload.metricDate)}`
                            : ''
                        return [`${value}${suffix}`, name]
                      }}
                    />
                    <Bar
                      yAxisId="left"
                      dataKey="commentCount"
                      name="入库样本"
                      fill="rgba(123, 159, 212, 0.35)"
                      stroke="rgba(123, 159, 212, 0.6)"
                    />
                    <Line
                      yAxisId="right"
                      type="monotone"
                      dataKey="avgRisk"
                      name="平均风险"
                      stroke={PRIMARY_COLOR}
                      strokeWidth={2.5}
                      dot={{ r: 4, fill: PRIMARY_COLOR }}
                    />
                    <Line
                      yAxisId="left"
                      type="monotone"
                      dataKey="highRiskCount"
                      name="高风险样本"
                      stroke={DANGER_COLOR}
                      strokeWidth={2}
                      strokeDasharray="4 4"
                      dot={{ r: 3, fill: DANGER_COLOR }}
                    />
                    {eventMarkers.map((marker) => (
                      <ReferenceLine
                        key={`${marker.date}-${marker.label}`}
                        x={marker.date}
                        yAxisId="left"
                        stroke={PRIMARY_COLOR}
                        strokeDasharray="3 3"
                      />
                    ))}
                  </ComposedChart>
                </ResponsiveContainer>
              </div>

              <div className="stack-column">
                <section className="panel">
                  <div className="panel-title">宣传节点</div>
                  <div className="timeline-list">
                    {events.length === 0 ? (
                      <div className="empty-text">当前范围没有事件节点。</div>
                    ) : (
                      events
                        .slice()
                        .sort((a, b) => a.event_date.localeCompare(b.event_date))
                        .map((event) => {
                          const fact = factMap.get(`event_date:${event.event_key}`)
                          return (
                            <article key={event.event_key} className="timeline-card">
                              <div className="timeline-date">{event.event_date || '待确认'}</div>
                              <div className="timeline-title">{event.title}</div>
                              <div className="timeline-note">
                                {[event.tags || '未标注标签', fact ? `置信度 ${fact.confidence.toFixed(2)}` : '待核验']
                                  .filter(Boolean)
                                  .join(' / ')}
                              </div>
                            </article>
                          )
                        })
                    )}
                  </div>
                </section>

                <section className="panel">
                  <div className="panel-title">平台来源</div>
                  {platformMetrics.length === 0 ? (
                    <div className="empty-text">没有可展示的平台来源。</div>
                  ) : (
                    <ResponsiveContainer width="100%" height={260}>
                      <PieChart>
                        <Pie
                          data={platformMetrics}
                          dataKey="value"
                          nameKey="name"
                          innerRadius={58}
                          outerRadius={92}
                          paddingAngle={3}
                        >
                          {platformMetrics.map((entry, index) => (
                            <Cell
                              key={entry.name}
                              fill={[PRIMARY_COLOR, ACCENT_COLOR, POSITIVE_COLOR, '#9B7FD4'][index % 4]}
                            />
                          ))}
                        </Pie>
                        <Tooltip
                          contentStyle={{
                            background: 'rgba(10, 14, 35, 0.96)',
                            border: '1px solid rgba(200, 169, 110, 0.2)',
                            borderRadius: 12,
                          }}
                        />
                      </PieChart>
                    </ResponsiveContainer>
                  )}
                </section>
              </div>
            </section>

            <section className="lower-grid">
              <section className="panel">
                <div className="panel-title">热点议题</div>
                <div className="topic-grid">
                  {topics.length === 0 ? (
                    <div className="empty-text">当前范围没有热点议题可展示。</div>
                  ) : (
                    topics.map((topic, index) => <TopicCard key={topic.key} topic={topic} rank={index + 1} />)
                  )}
                </div>
              </section>

              <section className="panel">
                <div className="panel-title">高风险样本</div>
                {riskSamples.length === 0 ? (
                  <div className="empty-text">当前范围内没有 high / critical 风险样本。</div>
                ) : (
                  riskSamples.map((record) => (
                    <SampleCard key={`${record.platform}-${record.publish_time}-${record.content}`} record={record} />
                  ))
                )}
              </section>

              <section className="panel">
                <div className="panel-title">正向亮点</div>
                {positiveSamples.length === 0 ? (
                  <div className="empty-text">当前范围内还没有明显的正向亮点样本。</div>
                ) : (
                  positiveSamples.map((record) => (
                    <SampleCard
                      key={`${record.platform}-${record.publish_time}-${record.content}`}
                      record={record}
                      positive
                    />
                  ))
                )}
              </section>
            </section>
          </>
        )}

        <section className="assistant-panel">
          <div className="panel-header">
            <div>
              <div className="panel-title">分析工作台</div>
              <p className="panel-subtitle">沿用原来的 AI 分析链路，但把结果升级成更像汇报稿的结构化展示。</p>
            </div>
          </div>
          <p className="assistant-note">
            React 前端延续了 Python 看板的逻辑：你可以先基于当前数据库生成分析报告，也可以直接触发完整工作流去重新规划、采集和分析。
          </p>
          <textarea
            value={analysisRequest}
            onChange={(event) => setAnalysisRequest(event.target.value)}
            className="assistant-textarea"
            placeholder="输入你的分析需求…"
          />
          <div className="assistant-actions">
            <button className="button primary" onClick={() => void handleRunAnalysis()} disabled={analysisLoading}>
              {analysisLoading ? '正在生成分析报告…' : '生成分析报告'}
            </button>
            <button className="button" onClick={() => void handleRunWorkflow()} disabled={workflowLoading}>
              {workflowLoading ? '正在执行完整工作流…' : '重新规划并采集'}
            </button>
          </div>
          {statusMessage ? <div className="inline-alert">{statusMessage}</div> : null}
          {analysisReport ? (
            <div className="report-shell">
              {parsedReport.length > 0 ? (
                <div className="report-grid">
                  {parsedReport.map((section, index) => (
                    <ReportSectionCard key={`${section.title}-${index}`} section={section} />
                  ))}
                </div>
              ) : (
                <pre className="markdown-output">{analysisReport}</pre>
              )}
            </div>
          ) : (
            <div className="assistant-placeholder">
              <div className="assistant-placeholder-title">等待生成分析报告</div>
              <p>
                你可以先用当前默认请求生成一版复盘结果，也可以改成更细的提问方式，例如：
              </p>
              <ul>
                <li>请分析火花上线前后舆情差异，重点看高风险点是否集中爆发</li>
                <li>请总结火花宣传节点中最值得运营放大的正向反馈</li>
                <li>请对比立绘公布和角色 PV 发布两个节点的讨论重心变化</li>
              </ul>
            </div>
          )}
        </section>
      </main>
    </div>
  )
}

export default App
