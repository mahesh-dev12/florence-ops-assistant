import type {
  AssistRequest,
  AssistResponse,
  EvalSuiteResult,
  OutreachDecisionAction,
  OutreachRecord,
  StreamEvent,
} from '../types/assist'

const API_BASE = import.meta.env.VITE_API_BASE ?? ''

export class AssistApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'AssistApiError'
    this.status = status
  }
}

export async function postAssist(request: AssistRequest): Promise<AssistResponse> {
  const response = await fetch(`${API_BASE}/api/assist`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  })

  if (!response.ok) {
    const detail = await response.text()
    throw new AssistApiError(detail || `Request failed (${response.status})`, response.status)
  }

  return (await response.json()) as AssistResponse
}

export async function streamAssist(
  request: AssistRequest,
  onEvent: (event: StreamEvent) => void,
): Promise<AssistResponse> {
  const response = await fetch(`${API_BASE}/api/assist/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify(request),
  })

  if (!response.ok || !response.body) {
    const detail = await response.text()
    throw new AssistApiError(detail || `Stream failed (${response.status})`, response.status)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let finalResult: AssistResponse | null = null

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const chunks = buffer.split('\n\n')
    buffer = chunks.pop() ?? ''

    for (const chunk of chunks) {
      const line = chunk
        .split('\n')
        .map((part) => part.trim())
        .find((part) => part.startsWith('data:'))
      if (!line) continue
      const payload = JSON.parse(line.slice(5).trim()) as StreamEvent
      onEvent(payload)
      if (payload.type === 'final') {
        finalResult = payload.result
      }
      if (payload.type === 'error') {
        throw new AssistApiError(payload.message, 500)
      }
    }
  }

  if (!finalResult) {
    throw new AssistApiError('Stream ended without a final result', 500)
  }
  return finalResult
}

export async function runEvalSuite(): Promise<EvalSuiteResult> {
  const response = await fetch(`${API_BASE}/api/eval/run`, { method: 'POST' })
  if (!response.ok) {
    const detail = await response.text()
    throw new AssistApiError(detail || `Eval failed (${response.status})`, response.status)
  }
  return (await response.json()) as EvalSuiteResult
}

export async function decideOutreach(
  draftId: string,
  action: OutreachDecisionAction,
  body?: string,
): Promise<OutreachRecord> {
  const response = await fetch(`${API_BASE}/api/outreach/${draftId}/decide`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, body, reviewer: 'ops_coordinator' }),
  })
  if (!response.ok) {
    const detail = await response.text()
    throw new AssistApiError(detail || `Outreach decision failed (${response.status})`, response.status)
  }
  return (await response.json()) as OutreachRecord
}
