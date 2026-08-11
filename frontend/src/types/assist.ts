export type Risk = 'none' | 'low' | 'medium' | 'high' | 'blocked'

export type CandidateMatch = {
  clinician_id: string
  name: string
  role: string
  specialty: string
  score: number
  risk: Risk
  blockers: string[]
  warnings: string[]
  strengths: string[]
  eligible: boolean
  credential_risks: string[]
}

export type ApprovalStatus = 'pending' | 'approved' | 'rejected' | 'edited'
export type OutreachDecisionAction = 'approve' | 'reject' | 'edit'

export type OutreachDraft = {
  draft_id?: string | null
  clinician_id: string
  clinician_name: string
  channel: 'sms' | 'email'
  subject?: string | null
  body: string
  grounded_facts: string[]
  approval_status?: ApprovalStatus
}

export type OutreachRecord = OutreachDraft & {
  draft_id: string
  approval_status: ApprovalStatus
  session_id?: string | null
  facility_id?: string | null
  shift_id?: string | null
  source_query?: string | null
  reviewed_by?: string | null
  audit_note?: string | null
  created_at: string
  updated_at: string
}

export type PolicyCitation = {
  doc_id: string
  title: string
  facility_name?: string | null
  score: number
  snippet: string
}

export type ToolCallTrace = {
  step: number
  tool: string
  arguments: Record<string, unknown>
  result_summary: string
  ok: boolean
  latency_ms: number
}

export type AssistResponse = {
  answer: string
  intent: string
  facility_id?: string | null
  shift_id?: string | null
  candidates: CandidateMatch[]
  outreach: OutreachDraft[]
  citations: PolicyCitation[]
  tool_trace: ToolCallTrace[]
  reliability: Record<string, unknown>
  mode: 'llm' | 'deterministic'
}

export type ChatMessage = {
  id: string
  role: 'user' | 'assistant'
  text: string
  payload?: AssistResponse
}

export type AssistRequest = {
  query: string
  session_id?: string
  facility_id?: string
  shift_id?: string
}

export type EvalCaseResult = {
  id: string
  name: string
  passed: boolean
  score: number
  latency_ms: number
  intent: string
  tools: string[]
  checks: Record<string, boolean>
  notes: string[]
}

export type EvalSuiteResult = {
  total: number
  passed: number
  failed: number
  pass_rate: number
  latency_ms: number
  cases: EvalCaseResult[]
}

export type StreamEvent =
  | { type: 'started'; query?: string; intent_hint?: string }
  | { type: 'tool'; trace: ToolCallTrace }
  | { type: 'final'; result: AssistResponse }
  | { type: 'error'; message: string }
  | { type: 'done' }
