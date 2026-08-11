import type { ExampleItem } from '../types/examples'
import { ExampleSwitcher } from './ExampleSwitcher'
import { Panel } from './Panel'
import { QueryComposer } from './QueryComposer'
import { Transcript } from './Transcript'
import type { ChatMessage } from '../types/assist'

type RequestWorkspaceProps = {
  activeCategoryId: string
  activeExampleId: string
  query: string
  loading: boolean
  error: string | null
  messages: ChatMessage[]
  onCategoryChange: (categoryId: string) => void
  onExampleSelect: (example: ExampleItem) => void
  onQueryChange: (value: string) => void
  onSubmit: () => void
}

export function RequestWorkspace({
  activeCategoryId,
  activeExampleId,
  query,
  loading,
  error,
  messages,
  onCategoryChange,
  onExampleSelect,
  onQueryChange,
  onSubmit,
}: RequestWorkspaceProps) {
  return (
    <Panel
      className="chat-panel"
      title="Ops request"
      description="Switch an example category, pick a scenario, or type your own. The agent will call tools and return structured results."
    >
      <ExampleSwitcher
        activeCategoryId={activeCategoryId}
        activeExampleId={activeExampleId}
        disabled={loading}
        onCategoryChange={onCategoryChange}
        onExampleSelect={onExampleSelect}
      />
      <QueryComposer
        query={query}
        loading={loading}
        error={error}
        onQueryChange={onQueryChange}
        onSubmit={onSubmit}
      />
      <Transcript messages={messages} loading={loading} />
    </Panel>
  )
}
