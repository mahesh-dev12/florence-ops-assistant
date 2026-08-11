import { useEffect, useState } from 'react'

import type { AssistResponse } from '../types/assist'

type ResultStatusBarProps = {
  latest: AssistResponse | null
  loading: boolean
  updatedAt: number | null
  resultVersion: number
}

function formatUpdatedAt(updatedAt: number | null): string {
  if (!updatedAt) return 'Waiting for first run'
  return new Intl.DateTimeFormat(undefined, {
    hour: 'numeric',
    minute: '2-digit',
    second: '2-digit',
  }).format(updatedAt)
}

export function ResultStatusBar({
  latest,
  loading,
  updatedAt,
  resultVersion,
}: ResultStatusBarProps) {
  const [flash, setFlash] = useState(false)

  useEffect(() => {
    if (!resultVersion) return
    setFlash(true)
    const timer = window.setTimeout(() => setFlash(false), 1200)
    return () => window.clearTimeout(timer)
  }, [resultVersion])

  if (!latest && !loading) {
    return (
      <div className="result-status muted">
        Results will appear here after you run a workflow.
      </div>
    )
  }

  const toolCount = latest?.tool_trace.length ?? 0
  const eligible = latest?.candidates.filter((c) => c.eligible).length ?? 0
  const blocked = latest?.candidates.filter((c) => !c.eligible).length ?? 0

  return (
    <div className={`result-status${flash ? ' flash' : ''}${loading ? ' loading' : ''}`}>
      <div className="result-status-main">
        <strong>{loading ? 'Running…' : 'Results updated'}</strong>
        <span>{formatUpdatedAt(updatedAt)}</span>
      </div>
      {latest ? (
        <div className="result-status-meta">
          <span>{latest.intent}</span>
          <span>{toolCount} tools</span>
          <span>
            {eligible} eligible / {blocked} blocked
          </span>
          {latest.facility_id ? <span>{latest.facility_id}</span> : null}
        </div>
      ) : null}
    </div>
  )
}
