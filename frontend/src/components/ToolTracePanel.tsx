import type { ToolCallTrace } from '../types/assist'
import { Panel } from './Panel'

type ToolTracePanelProps = {
  steps: ToolCallTrace[]
  loading?: boolean
  streamStatus?: string | null
}

export function ToolTracePanel({
  steps,
  loading = false,
  streamStatus = null,
}: ToolTracePanelProps) {
  return (
    <Panel
      title="Live tool trace"
      description={
        loading
          ? streamStatus || 'Streaming agent steps…'
          : 'Planner / executor steps with latency.'
      }
    >
      <ol className="trace">
        {steps.length === 0 ? (
          <li className="muted">{loading ? 'Waiting for first tool call…' : 'No tools run yet.'}</li>
        ) : null}
        {steps.map((step, index) => (
          <li
            key={`${step.step}-${step.tool}-${index}-${step.result_summary}`}
            className={loading && index === steps.length - 1 ? 'trace-live' : undefined}
          >
            <div className="trace-top">
              <strong>
                {step.step}. {step.tool}
              </strong>
              <span className={step.ok ? 'ok' : 'bad'}>
                {step.ok ? 'ok' : 'error'} · {step.latency_ms}ms
              </span>
            </div>
            <code>{step.result_summary}</code>
          </li>
        ))}
      </ol>
    </Panel>
  )
}
