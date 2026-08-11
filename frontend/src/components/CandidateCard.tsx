import type { CandidateMatch } from '../types/assist'
import { candidateHighlight, riskClassName } from '../utils/assistDisplay'

type CandidateCardProps = {
  candidate: CandidateMatch
}

export function CandidateCard({ candidate }: CandidateCardProps) {
  const highlight = candidateHighlight(candidate)

  return (
    <article className="candidate">
      <div className="candidate-top">
        <div>
          <h3>{candidate.name}</h3>
          <p>
            {candidate.role} · {candidate.specialty} · score {candidate.score}
          </p>
        </div>
        <span className={riskClassName(candidate.risk)}>{candidate.risk}</span>
      </div>
      {highlight ? <p className={highlight.kind}>{highlight.text}</p> : null}
    </article>
  )
}
