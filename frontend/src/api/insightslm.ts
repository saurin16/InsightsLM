export type SourceStatus = "processing" | "ready" | "error";

export interface Source {
  source_id: string;
  source_name: string;
  source_type: "document" | "audio" | "youtube" | "webpage";
  status: SourceStatus;
  chunk_count?: number;
  error?: string;
  url?: string;
}

export interface Citation {
  label: string;
  source_name: string;
  source_id?: string;
  chunk_id?: string;
  chunk_text: string;
  page_hint?: number;
  confidence?: number;
  grounded?: boolean;
  verification_reason?: string;
}

export interface ChatMessage {
  message_id?: string;
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
}

export interface ChatResponse {
  answer: string;
  citations: Citation[];
  grounded: boolean;
}

export interface Podcast {
  podcast_id: string;
  status: "processing" | "ready" | "error";
  script?: string;
  audio_url?: string;
}

type TokenProvider = () => Promise<string>;

let tokenProvider: TokenProvider = async () => {
  if (import.meta.env.VITE_ALLOW_DEV_AUTH === "true") {
    return "dev";
  }
  throw new Error("No auth token provider configured.");
};

export function configureTokenProvider(provider: TokenProvider) {
  tokenProvider = provider;
}

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = await tokenProvider();
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  if (!(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed: ${response.status}`);
  }
  return response.json();
}

export const insightsApi = {
  listSources: () => request<Source[]>("/api/sources"),
  getSource: (sourceId: string) => request<Source>(`/api/sources/${sourceId}`),
  uploadSource: (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<Source>("/api/sources/upload", { method: "POST", body });
  },
  addYouTube: (url: string, title?: string) =>
    request<Source>("/api/sources/youtube", {
      method: "POST",
      body: JSON.stringify({ url, title })
    }),
  addWebpage: (url: string, title?: string) =>
    request<Source>("/api/sources/webpage", {
      method: "POST",
      body: JSON.stringify({ url, title })
    }),
  deleteSource: (sourceId: string) =>
    request<{ deleted: boolean; source_id: string }>(`/api/sources/${sourceId}`, { method: "DELETE" }),
  sendMessage: (message: string) =>
    request<ChatResponse>("/api/chat", {
      method: "POST",
      body: JSON.stringify({ message })
    }),
  history: () => request<ChatMessage[]>("/api/chat/history"),
  generatePodcast: () =>
    request<Podcast>("/api/podcast/generate", {
      method: "POST",
      body: JSON.stringify({})
    }),
  getLatestPodcast: () => request<Podcast>("/api/podcast/latest").catch(() => null),
  getPodcast: (podcastId: string) => request<Podcast>(`/api/podcast/${podcastId}`),
  getPodcastAudioUrl: async (podcastId: string): Promise<string> => {
    const token = await tokenProvider();
    const response = await fetch(`${API_BASE}/api/podcast/${podcastId}/audio`, {
      headers: { Authorization: `Bearer ${token}` }
    });
    if (!response.ok) throw new Error(`Audio fetch failed: ${response.status}`);
    const blob = await response.blob();
    return URL.createObjectURL(blob);
  }
};

