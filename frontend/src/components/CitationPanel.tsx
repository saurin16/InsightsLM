import { BadgeCheck, FileText } from "lucide-react";
import type { Citation } from "../api/insightslm";

interface CitationPanelProps {
  citation: Citation | null;
}

function confidenceClass(confidence?: number) {
  if (confidence === undefined) return "confidence neutral";
  if (confidence > 0.8) return "confidence high";
  if (confidence >= 0.5) return "confidence medium";
  return "confidence low";
}

export function CitationPanel({ citation }: CitationPanelProps) {
  return (
    <aside className="citation-panel" aria-label="Citation detail">
      <div className="section-heading">
        <h2>Citation</h2>
        <BadgeCheck size={18} />
      </div>
      {!citation ? (
        <div className="citation-empty">
          <FileText size={30} />
          <p>Select a citation</p>
        </div>
      ) : (
        <div className="citation-detail">
          <div>
            <strong>{citation.source_name}</strong>
            <span>Page hint {citation.page_hint ?? "n/a"}</span>
          </div>
          <span className={confidenceClass(citation.confidence)}>
            {Math.round((citation.confidence ?? 0) * 100)}%
          </span>
          <p>{citation.chunk_text}</p>
          {citation.verification_reason && <small>{citation.verification_reason}</small>}
        </div>
      )}
    </aside>
  );
}

