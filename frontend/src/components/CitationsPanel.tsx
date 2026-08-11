import type { PolicyCitation } from '../types/assist'
import { Panel } from './Panel'

type CitationsPanelProps = {
  citations: PolicyCitation[]
}

export function CitationsPanel({ citations }: CitationsPanelProps) {
  return (
    <Panel title="Policy citations" description="RAG snippets used as context.">
      <ul className="citations">
        {citations.map((citation) => (
          <li key={citation.doc_id}>
            <strong>{citation.title}</strong>
            <span>
              {citation.facility_name ?? 'Network'} · score {citation.score}
            </span>
            <p>{citation.snippet}</p>
          </li>
        ))}
        {citations.length === 0 ? <li className="muted">No citations yet.</li> : null}
      </ul>
    </Panel>
  )
}
