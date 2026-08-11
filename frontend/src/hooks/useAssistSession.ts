import { useCallback, useMemo, useState } from 'react'

import { decideOutreach, runEvalSuite, streamAssist } from '../api/assistClient'
import type {
  AssistResponse,
  ChatMessage,
  EvalSuiteResult,
  OutreachDecisionAction,
  OutreachDraft,
  ToolCallTrace,
} from '../types/assist'

function createId(): string {
  return crypto.randomUUID()
}

export function useAssistSession() {
  const [sessionId] = useState(() => createId())
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [latest, setLatest] = useState<AssistResponse | null>(null)
  const [liveTrace, setLiveTrace] = useState<ToolCallTrace[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [updatedAt, setUpdatedAt] = useState<number | null>(null)
  const [resultVersion, setResultVersion] = useState(0)
  const [evalResult, setEvalResult] = useState<EvalSuiteResult | null>(null)
  const [evalLoading, setEvalLoading] = useState(false)
  const [streamStatus, setStreamStatus] = useState<string | null>(null)

  const eligibleCount = useMemo(
    () => latest?.candidates.filter((candidate) => candidate.eligible).length ?? 0,
    [latest],
  )
  const blockedCount = useMemo(
    () => latest?.candidates.filter((candidate) => !candidate.eligible).length ?? 0,
    [latest],
  )

  // While a new run is in progress, only show the live stream — never stale previous results.
  const displayedTrace = loading ? liveTrace : (latest?.tool_trace ?? [])

  const runAssist = useCallback(
    async (nextQuery: string) => {
      const trimmed = nextQuery.trim()
      if (!trimmed || loading) return

      setLoading(true)
      setError(null)
      // Clear previous run so every section refreshes instead of showing stale data.
      setLatest(null)
      setLiveTrace([])
      setStreamStatus('Planning workflow…')
      setResultVersion((version) => version + 1)
      setMessages((prev) => [
        ...prev,
        { id: createId(), role: 'user', text: trimmed },
      ])

      try {
        const data = await streamAssist(
          { query: trimmed, session_id: sessionId },
          (event) => {
            if (event.type === 'started') {
              setStreamStatus('Agent started — calling tools…')
            }
            if (event.type === 'tool') {
              setLiveTrace((prev) => [...prev, event.trace])
              setStreamStatus(`Tool: ${event.trace.tool}`)
            }
            if (event.type === 'final') {
              setStreamStatus('Finalizing structured response…')
              // Apply final payload immediately so result sections update as soon as the stream completes.
              setLatest(event.result)
              setLiveTrace(event.result.tool_trace)
              setUpdatedAt(Date.now())
              setResultVersion((version) => version + 1)
            }
          },
        )

        setLatest(data)
        setLiveTrace(data.tool_trace)
        setUpdatedAt(Date.now())
        setResultVersion((version) => version + 1)
        setMessages((prev) => [
          ...prev,
          {
            id: createId(),
            role: 'assistant',
            text: data.answer,
            payload: data,
          },
        ])
        setStreamStatus(null)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Request failed')
        setStreamStatus(null)
      } finally {
        setLoading(false)
      }
    },
    [loading, sessionId],
  )

  const runEval = useCallback(async () => {
    if (evalLoading) return
    setEvalLoading(true)
    setError(null)
    try {
      const result = await runEvalSuite()
      setEvalResult(result)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Eval failed')
    } finally {
      setEvalLoading(false)
    }
  }, [evalLoading])

  const handleOutreachDecision = useCallback(
    async (draftId: string, action: OutreachDecisionAction, body?: string) => {
      const updated = await decideOutreach(draftId, action, body)
      setLatest((prev) => {
        if (!prev) return prev
        const outreach = prev.outreach.map((draft) =>
          draft.draft_id === draftId
            ? ({
                ...draft,
                body: updated.body,
                approval_status: updated.approval_status,
              } satisfies OutreachDraft)
            : draft,
        )
        return { ...prev, outreach }
      })
      setResultVersion((version) => version + 1)
      return updated
    },
    [],
  )

  return {
    sessionId,
    messages,
    latest,
    liveTrace,
    displayedTrace,
    loading,
    error,
    updatedAt,
    resultVersion,
    eligibleCount,
    blockedCount,
    evalResult,
    evalLoading,
    streamStatus,
    runAssist,
    runEval,
    handleOutreachDecision,
  }
}
