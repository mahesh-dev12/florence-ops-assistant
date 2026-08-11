type QueryComposerProps = {
  query: string
  loading: boolean
  error: string | null
  onQueryChange: (value: string) => void
  onSubmit: () => void
}

export function QueryComposer({
  query,
  loading,
  error,
  onQueryChange,
  onSubmit,
}: QueryComposerProps) {
  return (
    <>
      <form
        className="composer"
        onSubmit={(event) => {
          event.preventDefault()
          onSubmit()
        }}
      >
        <textarea
          value={query}
          onChange={(event) => onQueryChange(event.target.value)}
          rows={3}
          placeholder="e.g. Fill Bayview ICU night shift Aug 14"
          disabled={loading}
        />
        <button type="submit" disabled={loading}>
          {loading ? (
            <span className="button-loading">
              <span className="loading-spinner light" aria-hidden="true" />
              Running agent…
            </span>
          ) : (
            'Run workflow'
          )}
        </button>
      </form>
      {error ? <div className="error">{error}</div> : null}
    </>
  )
}
