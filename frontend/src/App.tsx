import { lazy, Suspense, useState } from 'react'

import { ALL_EXAMPLES, EXAMPLE_CATEGORIES } from './data/examples'
import { useAssistSession } from './hooks/useAssistSession'
import { AppHeader } from './components/AppHeader'
import { ResultsLoadingSkeleton } from './components/LoadingSkeleton'
import { RequestWorkspace } from './components/RequestWorkspace'
import type { ExampleItem } from './types/examples'
import './styles/app.css'

const ResultsSidebar = lazy(async () => {
  const module = await import('./components/ResultsSidebar')
  return { default: module.ResultsSidebar }
})

export default function App() {
  const [activeCategory, setActiveCategory] = useState(EXAMPLE_CATEGORIES[0].id)
  const [activeExampleId, setActiveExampleId] = useState(ALL_EXAMPLES[0].id)
  const [query, setQuery] = useState(ALL_EXAMPLES[0].query)

  const {
    messages,
    latest,
    loading,
    error,
    updatedAt,
    resultVersion,
    eligibleCount,
    blockedCount,
    displayedTrace,
    streamStatus,
    evalResult,
    evalLoading,
    runAssist,
    runEval,
    handleOutreachDecision,
  } = useAssistSession()

  function handleExampleSelect(example: ExampleItem) {
    setActiveExampleId(example.id)
    setQuery(example.query)
    void runAssist(example.query)
  }

  return (
    <div className="page">
      <AppHeader mode={latest?.mode} loading={loading} />

      <main className="layout">
        <RequestWorkspace
          activeCategoryId={activeCategory}
          activeExampleId={activeExampleId}
          query={query}
          loading={loading}
          error={error}
          messages={messages}
          onCategoryChange={setActiveCategory}
          onExampleSelect={handleExampleSelect}
          onQueryChange={setQuery}
          onSubmit={() => {
            void runAssist(query)
          }}
        />

        <Suspense fallback={<ResultsLoadingSkeleton />}>
          <ResultsSidebar
            latest={latest}
            eligibleCount={eligibleCount}
            blockedCount={blockedCount}
            loading={loading}
            updatedAt={updatedAt}
            resultVersion={resultVersion}
            displayedTrace={displayedTrace}
            streamStatus={streamStatus}
            evalResult={evalResult}
            evalLoading={evalLoading}
            onRunEval={() => {
              void runEval()
            }}
            onOutreachDecide={handleOutreachDecision}
          />
        </Suspense>
      </main>
    </div>
  )
}
