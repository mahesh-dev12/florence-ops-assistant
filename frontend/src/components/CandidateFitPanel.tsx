import type { AssistResponse } from '../types/assist'
import { CandidateCard } from './CandidateCard'
import { Panel } from './Panel'

type CandidateFitPanelProps = {
  latest: AssistResponse | null
  eligibleCount: number
  blockedCount: number
}

export function CandidateFitPanel({
  latest,
  eligibleCount,
  blockedCount,
}: CandidateFitPanelProps) {
  const description = [
    `${eligibleCount} eligible`,
    `${blockedCount} blocked`,
    latest?.facility_id,
    latest?.shift_id ? `/ ${latest.shift_id}` : null,
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <Panel title="Candidate fit" description={description}>
      <div className="cards">
        {(latest?.candidates ?? []).slice(0, 6).map((candidate) => (
          <CandidateCard key={candidate.clinician_id} candidate={candidate} />
        ))}
        {!latest ? <p className="muted">Results appear after a workflow run.</p> : null}
      </div>
    </Panel>
  )
}
