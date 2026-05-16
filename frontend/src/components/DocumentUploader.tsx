import { ChangeEvent, DragEvent, useRef, useState } from "react";
import { FileUp, UploadCloud } from "lucide-react";

interface DocumentUploaderProps {
  onUpload: (file: File) => Promise<void>;
}

export function DocumentUploader({ onUpload }: DocumentUploaderProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);

  const upload = async (file?: File) => {
    if (!file) return;
    setUploading(true);
    try {
      await onUpload(file);
    } finally {
      setUploading(false);
    }
  };

  const onDrop = (event: DragEvent<HTMLButtonElement>) => {
    event.preventDefault();
    setDragging(false);
    void upload(event.dataTransfer.files[0]);
  };

  const onChange = (event: ChangeEvent<HTMLInputElement>) => {
    void upload(event.target.files?.[0]);
    event.target.value = "";
  };

  return (
    <div className="uploader-wrap">
      <button
        className={`uploader ${dragging ? "is-dragging" : ""}`}
        type="button"
        onClick={() => inputRef.current?.click()}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        aria-label="Upload source"
      >
        <UploadCloud size={22} />
        <span>Upload source</span>
        <small>PDF, DOCX, TXT, MP3, WAV</small>
        {uploading && <span className="progress" />}
      </button>
      <input
        ref={inputRef}
        className="hidden-input"
        type="file"
        accept=".pdf,.docx,.txt,.mp3,.wav,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain,audio/mpeg,audio/wav"
        onChange={onChange}
      />
      <button className="compact-action" type="button" onClick={() => inputRef.current?.click()}>
        <FileUp size={16} />
        <span>Choose file</span>
      </button>
    </div>
  );
}

