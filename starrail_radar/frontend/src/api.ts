import type {
  AnalyzeResponse,
  EventsResponse,
  FactsResponse,
  OverviewResponse,
  RecordsResponse,
  WorkflowResponse,
} from './types'

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '/api'

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {}),
    },
    ...init,
  })

  if (!response.ok) {
    const text = await response.text()
    throw new Error(text || `Request failed with status ${response.status}`)
  }

  return (await response.json()) as T
}

export function fetchOverview() {
  return requestJson<OverviewResponse>('/overview')
}

export function fetchRecords(campaignName?: string) {
  const query = new URLSearchParams()
  query.set('limit', '5000')
  if (campaignName) {
    query.set('campaign_name', campaignName)
  }
  return requestJson<RecordsResponse>(`/records?${query.toString()}`)
}

export function fetchEvents(campaignName: string) {
  const query = new URLSearchParams({ campaign_name: campaignName })
  return requestJson<EventsResponse>(`/events?${query.toString()}`)
}

export function fetchFacts(campaignName: string, entityName?: string) {
  const query = new URLSearchParams({ campaign_name: campaignName })
  if (entityName) {
    query.set('entity_name', entityName)
  }
  return requestJson<FactsResponse>(`/facts?${query.toString()}`)
}

export function requestAnalysis(userRequest: string) {
  return requestJson<AnalyzeResponse>('/analyze/request', {
    method: 'POST',
    body: JSON.stringify({ user_request: userRequest }),
  })
}

export function runFullWorkflow(userRequest: string) {
  return requestJson<WorkflowResponse>('/workflow/full', {
    method: 'POST',
    body: JSON.stringify({
      user_request: userRequest,
      reset_db: false,
      save_generated_config: true,
      resolve_event_dates: true,
    }),
  })
}
