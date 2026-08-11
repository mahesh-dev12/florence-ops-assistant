import { modeLabel } from '../utils/assistDisplay'

type AppHeaderProps = {
  mode?: 'llm' | 'deterministic'
  loading?: boolean
}

export function AppHeader({ mode, loading = false }: AppHeaderProps) {
  return (
    <header className="topbar">
      <div>
        <p className="eyebrow">Florence Healthcare · Ops</p>
        <h1>Credential-Aware Shift Staffing Assistant</h1>
        <p className="lede">
          Multi-step agent that retrieves facility policies, screens credential risk,
          ranks eligible clinicians, and drafts grounded outreach.
        </p>
      </div>
      <div className={`mode-pill${loading ? ' is-loading' : ''}`}>
        {loading ? (
          <>
            <span className="dot pulse" />
            Running workflow…
          </>
        ) : mode ? (
          <>
            <span className="dot" />
            {modeLabel(mode)}
          </>
        ) : (
          modeLabel(undefined)
        )}
      </div>
    </header>
  )
}
