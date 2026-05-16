import { FormEvent, useEffect, useRef, useState } from "react";
import { CornerDownLeft, Loader2 } from "lucide-react";
import type { Citation, ChatMessage } from "../api/insightslm";

interface ChatInterfaceProps {
  messages: ChatMessage[];
  busy: boolean;
  onSend: (message: string) => Promise<void>;
  onCitationSelect: (citation: Citation) => void;
}

function labelToNumber(label: string): string {
  const match = label.match(/(\d+)$/);
  return match ? match[1] : label;
}

function CitationChip({ citation, onSelect }: { citation: Citation; onSelect: (c: Citation) => void }) {
  return (
    <button className="citation-chip" type="button" onClick={() => onSelect(citation)} title={citation.chunk_text}>
      {labelToNumber(citation.label)}
    </button>
  );
}

function MessageContent({
  content,
  citations,
  onCitationSelect,
}: {
  content: string;
  citations: Citation[];
  onCitationSelect: (c: Citation) => void;
}) {
  const byLabel = Object.fromEntries(citations.map((c) => [c.label, c]));
  const parts = content.split(/(\[SOURCE_\d+\])/g);

  return (
    <div className="message-text">
      {parts.map((part, i) => {
        const match = part.match(/^\[SOURCE_(\d+)\]$/);
        if (match) {
          const label = `SOURCE_${match[1]}`;
          const citation = byLabel[label];
          if (citation) {
            return (
              <button
                key={i}
                className="inline-citation"
                type="button"
                onClick={() => onCitationSelect(citation)}
                title={citation.chunk_text}
              >
                {match[1]}
              </button>
            );
          }
        }
        return <span key={i}>{part}</span>;
      })}
    </div>
  );
}

export function ChatInterface({ messages, busy, onSend, onCitationSelect }: ChatInterfaceProps) {
  const [draft, setDraft] = useState("");
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const value = draft.trim();
    if (!value || busy) return;
    setDraft("");
    void onSend(value);
  };

  return (
    <main className="chat-shell">
      <div className="chat-thread" role="feed" aria-label="Conversation">
        {messages.length === 0 && (
          <div className="thread-empty">
            <h1>InsightsLM</h1>
            <p>Ask a grounded question once your sources are ready.</p>
          </div>
        )}
        {messages.map((message, index) => (
          <article className={`message ${message.role}`} key={message.message_id ?? index}>
            <div className="message-body">
              {message.role === "assistant" && message.citations && message.citations.length > 0 ? (
                <MessageContent
                  content={message.content}
                  citations={message.citations}
                  onCitationSelect={onCitationSelect}
                />
              ) : (
                <div className="message-text">{message.content}</div>
              )}
              {message.citations && message.citations.length > 0 && (
                <div className="citation-row">
                  {message.citations.map((citation) => (
                    <CitationChip
                      key={`${citation.label}-${citation.chunk_id}`}
                      citation={citation}
                      onSelect={onCitationSelect}
                    />
                  ))}
                </div>
              )}
            </div>
          </article>
        ))}
        {busy && (
          <article className="message assistant">
            <div className="typing">
              <span />
              <span />
              <span />
            </div>
          </article>
        )}
        <div ref={endRef} />
      </div>
      <form className="composer" onSubmit={submit}>
        <textarea
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          placeholder="Ask about your sources"
          rows={2}
        />
        <button className="send-button" type="submit" disabled={busy || !draft.trim()} aria-label="Send message">
          {busy ? <Loader2 className="spin" size={18} /> : <CornerDownLeft size={18} />}
        </button>
      </form>
    </main>
  );
}
