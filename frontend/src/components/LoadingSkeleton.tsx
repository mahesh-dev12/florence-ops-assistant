type ShimmerBlockProps = {
  width?: string
  height?: string
  className?: string
}

export function ShimmerBlock({
  width = '100%',
  height = '12px',
  className = '',
}: ShimmerBlockProps) {
  return (
    <span
      className={`shimmer-block ${className}`.trim()}
      style={{ width, height }}
      aria-hidden="true"
    />
  )
}

export function TranscriptLoadingBubble() {
  return (
    <article className="bubble assistant loading-bubble" aria-live="polite" aria-busy="true">
      <header>Assistant</header>
      <div className="loading-status">
        <span className="loading-spinner" aria-hidden="true" />
        Running agent workflow…
      </div>
      <div className="shimmer-stack">
        <ShimmerBlock width="92%" height="10px" />
        <ShimmerBlock width="78%" height="10px" />
        <ShimmerBlock width="86%" height="10px" />
      </div>
    </article>
  )
}

export function ResultsLoadingSkeleton() {
  return (
    <aside className="side" aria-busy="true" aria-label="Loading workflow results">
      <section className="panel">
        <div className="panel-head">
          <h2>Tool trace</h2>
          <p>Waiting for agent steps…</p>
        </div>
        <div className="shimmer-stack">
          <div className="shimmer-row">
            <ShimmerBlock width="42%" height="14px" />
            <ShimmerBlock width="18%" height="12px" />
          </div>
          <ShimmerBlock width="88%" height="10px" />
          <div className="shimmer-row">
            <ShimmerBlock width="48%" height="14px" />
            <ShimmerBlock width="16%" height="12px" />
          </div>
          <ShimmerBlock width="74%" height="10px" />
          <div className="shimmer-row">
            <ShimmerBlock width="54%" height="14px" />
            <ShimmerBlock width="14%" height="12px" />
          </div>
          <ShimmerBlock width="80%" height="10px" />
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>Candidate fit</h2>
          <p>Scoring clinicians…</p>
        </div>
        <div className="cards">
          {[0, 1, 2].map((index) => (
            <article key={index} className="candidate shimmer-card">
              <div className="shimmer-row">
                <div className="shimmer-stack compact">
                  <ShimmerBlock width="58%" height="14px" />
                  <ShimmerBlock width="72%" height="10px" />
                </div>
                <ShimmerBlock width="64px" height="22px" className="shimmer-pill" />
              </div>
              <ShimmerBlock width="90%" height="10px" />
            </article>
          ))}
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>Policy citations</h2>
          <p>Retrieving context…</p>
        </div>
        <div className="shimmer-stack">
          <ShimmerBlock width="70%" height="12px" />
          <ShimmerBlock width="44%" height="10px" />
          <ShimmerBlock width="95%" height="10px" />
          <ShimmerBlock width="88%" height="10px" />
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>Outreach drafts</h2>
          <p>Preparing grounded messages…</p>
        </div>
        <div className="shimmer-stack">
          <ShimmerBlock width="40%" height="12px" />
          <ShimmerBlock width="96%" height="10px" />
          <ShimmerBlock width="84%" height="10px" />
        </div>
      </section>
    </aside>
  )
}
