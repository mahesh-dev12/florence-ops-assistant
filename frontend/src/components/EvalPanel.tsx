import { useState } from 'react'

import type { EvalSuiteResult } from '../types/assist'
import { Panel } from './Panel'

type EvalPanelProps = {
  result: EvalSuiteResult | null
  loading: boolean
  onRun: () => void
}

export function EvalPanel({ result, loading, onRun }: EvalPanelProps) {
  const [expanded, setExpanded] = useState(true)

  return (
    <Panel
      title="Agent evaluation"
      description="Automated checks for tools, intent, eligibility, and grounding."
    >
      <div className="eval-actions">
        <button type="button" className="secondary-btn" disabled={loading} onClick={onRun}>
          {loading ? 'Running eval suite…' : 'Run eval suite'}
        </button>
        {result ? (
          <button type="button" className="text-btn" onClick={() => setExpanded((v) => !v)}>
            {expanded ? 'Hide cases' : 'Show cases'}
          </button>
        ) : null}
      </div>

      {!result && !loading ? (
        <p className="muted">Run the suite to measure pass rate across eval cases.</p>
      ) : null}

      {result ? (
        <div className={`eval-summary${result.failed === 0 ? ' pass' : ' fail'}`}>
          <strong>
            {result.passed}/{result.total} passed · {result.pass_rate}%
          </strong>
          <span>{result.latency_ms}ms total</span>
        </div>
      ) : null}

      {result && expanded ? (
        <ul className="eval-cases">
          {result.cases.map((item) => (
            <li key={item.id} className={item.passed ? 'pass' : 'fail'}>
              <div className="eval-case-top">
                <strong>
                  {item.passed ? 'PASS' : 'FAIL'} · {item.name}
                </strong>
                <span>
                  {item.score}% · {item.latency_ms}ms
                </span>
              </div>
              <code>
                intent={item.intent} · tools={item.tools.join(' → ') || 'none'}
              </code>
              {item.notes.length > 0 ? <p>{item.notes.join('; ')}</p> : null}
            </li>
          ))}
        </ul>
      ) : null}
    </Panel>
  )
}
