import { useEffect, useRef } from 'react'

import type { ChatMessage } from '../types/assist'
import { TranscriptLoadingBubble } from './LoadingSkeleton'

type TranscriptProps = {
  messages: ChatMessage[]
  loading?: boolean
}

export function Transcript({ messages, loading = false }: TranscriptProps) {
  const endRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, loading])

  return (
    <div className="transcript">
      {messages.length === 0 && !loading ? (
        <div className="empty">
          Start with an example above. You’ll see tool traces, ranked candidates,
          policy citations, and outreach drafts.
        </div>
      ) : null}
      {messages.map((message) => (
        <article key={message.id} className={`bubble ${message.role} enter`}>
          <header>{message.role === 'user' ? 'Coordinator' : 'Assistant'}</header>
          <pre>{message.text}</pre>
        </article>
      ))}
      {loading ? <TranscriptLoadingBubble /> : null}
      <div ref={endRef} />
    </div>
  )
}
