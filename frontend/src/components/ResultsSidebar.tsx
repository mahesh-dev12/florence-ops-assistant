import type { AssistResponse, EvalSuiteResult, OutreachDecisionAction, ToolCallTrace } from '../types/assist'
import { CandidateFitPanel } from './CandidateFitPanel'
import { CitationsPanel } from './CitationsPanel'
import { EvalPanel } from './EvalPanel'
import { ShimmerBlock } from './LoadingSkeleton'
import { OutreachPanel } from './OutreachPanel'
import { Panel } from './Panel'
import { ResultStatusBar } from './ResultStatusBar'
import { ToolTracePanel } from './ToolTracePanel'

type ResultsSidebarProps = {
  latest: AssistResponse | null
  eligibleCount: number
  blockedCount: number
  loading?: boolean
  updatedAt?: number | null
  resultVersion?: number
  displayedTrace?: ToolCallTrace[]
  streamStatus?: string | null
  evalResult?: EvalSuiteResult | null
  evalLoading?: boolean
  onRunEval?: () => void
  onOutreachDecide?: (
    draftId: string,
    action: OutreachDecisionAction,
    body?: string,
  ) => Promise<unknown>
}

function PanelSkeleton({
  title,
  description,
}: {
  title: string
  description: string
}) {
  return (
    <Panel title={title} description={description}>
      <div className="shimmer-stack">
        <ShimmerBlock width="70%" height="12px" />
        <ShimmerBlock width="92%" height="10px" />
        <ShimmerBlock width="84%" height="10px" />
        <ShimmerBlock width="60%" height="10px" />
      </div>
    </Panel>
  )
}

export function ResultsSidebar({
  latest,
  eligibleCount,
  blockedCount,
  loading = false,
  updatedAt = null,
  resultVersion = 0,
  displayedTrace = [],
  streamStatus = null,
  evalResult = null,
  evalLoading = false,
  onRunEval,
  onOutreachDecide,
}: ResultsSidebarProps) {
  const showResultSkeletons = loading && !latest

  return (
    <aside className={`side${loading ? ' is-loading' : ''}`}>
      {loading ? (
        <div className="results-overlay" aria-live="polite">
          <span className="loading-spinner" aria-hidden="true" />
          {streamStatus || 'Streaming workflow…'}
        </div>
      ) : null}

      {onRunEval ? (
        <EvalPanel result={evalResult} loading={evalLoading} onRun={onRunEval} />
      ) : null}

      <ResultStatusBar
        latest={latest}
        loading={loading}
        updatedAt={updatedAt}
        resultVersion={resultVersion}
      />

      <div key={resultVersion} className="results-animate">
        <ToolTracePanel
          steps={displayedTrace}
          loading={loading}
          streamStatus={streamStatus}
        />

        {showResultSkeletons ? (
          <>
            <PanelSkeleton title="Candidate fit" description="Scoring clinicians…" />
            <PanelSkeleton title="Policy citations" description="Retrieving context…" />
            <PanelSkeleton title="Outreach drafts" description="Preparing grounded messages…" />
          </>
        ) : (
          <>
            <CandidateFitPanel
              latest={latest}
              eligibleCount={eligibleCount}
              blockedCount={blockedCount}
            />
            <CitationsPanel citations={latest?.citations ?? []} />
            <OutreachPanel drafts={latest?.outreach ?? []} onDecide={onOutreachDecide} />
          </>
        )}
      </div>
    </aside>
  )
}
