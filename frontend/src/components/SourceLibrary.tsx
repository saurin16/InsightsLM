import { FileAudio, FileText, Globe2, Trash2, Youtube } from "lucide-react";
import type { Source } from "../api/insightslm";

interface SourceLibraryProps {
  sources: Source[];
  onDelete: (sourceId: string) => Promise<void>;
}

const iconByType = {
  document: FileText,
  audio: FileAudio,
  youtube: Youtube,
  webpage: Globe2
};

export function SourceLibrary({ sources, onDelete }: SourceLibraryProps) {
  return (
    <section className="source-library" aria-label="Source library">
      <div className="section-heading">
        <h2>Sources</h2>
        <span>{sources.length}</span>
      </div>
      {sources.length === 0 ? (
        <div className="source-empty">
          <FileText size={32} />
          <p>No sources yet</p>
        </div>
      ) : (
        <div className="source-list">
          {sources.map((source) => {
            const Icon = iconByType[source.source_type] ?? FileText;
            return (
              <article className="source-item" key={source.source_id}>
                <Icon size={18} />
                <div>
                  <strong title={source.source_name}>{source.source_name}</strong>
                  <span className={`status status-${source.status}`}>{source.status}</span>
                </div>
                <button
                  className="icon-button"
                  type="button"
                  onClick={() => void onDelete(source.source_id)}
                  aria-label={`Delete ${source.source_name}`}
                  title="Delete source"
                >
                  <Trash2 size={16} />
                </button>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}

