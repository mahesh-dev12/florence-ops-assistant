import { useState } from 'react'

import type { OutreachDecisionAction, OutreachDraft } from '../types/assist'
import { Panel } from './Panel'

type OutreachPanelProps = {
  drafts: OutreachDraft[]
  onDecide?: (draftId: string, action: OutreachDecisionAction, body?: string) => Promise<unknown>
}

export function OutreachPanel({ drafts, onDecide }: OutreachPanelProps) {
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editBody, setEditBody] = useState('')
  const [busyId, setBusyId] = useState<string | null>(null)

  async function decide(draftId: string, action: OutreachDecisionAction, body?: string) {
    if (!onDecide) return
    setBusyId(draftId)
    try {
      await onDecide(draftId, action, body)
      setEditingId(null)
    } finally {
      setBusyId(null)
    }
  }

  return (
    <Panel
      title="Outreach drafts"
      description="Human-in-the-loop: approve, edit, or reject before send."
    >
      <div className="outreach">
        {drafts.map((draft) => {
          const draftId = draft.draft_id
          const status = draft.approval_status ?? 'pending'
          return (
            <article key={draftId ?? draft.clinician_id} className={`outreach-card status-${status}`}>
              <header>
                <span>
                  {draft.clinician_name} · {draft.channel}
                </span>
                <span className={`approval-pill ${status}`}>{status}</span>
              </header>
              {editingId === draftId ? (
                <textarea
                  className="outreach-edit"
                  rows={4}
                  value={editBody}
                  onChange={(event) => setEditBody(event.target.value)}
                />
              ) : (
                <p>{draft.body}</p>
              )}
              {draftId && onDecide ? (
                <div className="outreach-actions">
                  {status === 'pending' || status === 'edited' ? (
                    <>
                      <button
                        type="button"
                        className="secondary-btn"
                        disabled={busyId === draftId}
                        onClick={() => void decide(draftId, 'approve')}
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        className="text-btn"
                        disabled={busyId === draftId}
                        onClick={() => {
                          setEditingId(draftId)
                          setEditBody(draft.body)
                        }}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="danger-btn"
                        disabled={busyId === draftId}
                        onClick={() => void decide(draftId, 'reject')}
                      >
                        Reject
                      </button>
                    </>
                  ) : null}
                  {editingId === draftId ? (
                    <button
                      type="button"
                      className="secondary-btn"
                      disabled={busyId === draftId}
                      onClick={() => void decide(draftId, 'edit', editBody)}
                    >
                      Save edit
                    </button>
                  ) : null}
                </div>
              ) : null}
            </article>
          )
        })}
        {drafts.length === 0 ? <p className="muted">No drafts yet.</p> : null}
      </div>
    </Panel>
  )
}
