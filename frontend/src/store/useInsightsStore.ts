import { create } from "zustand";
import type { Citation, ChatMessage, Podcast, Source } from "../api/insightslm";

interface InsightsState {
  sources: Source[];
  messages: ChatMessage[];
  selectedCitation: Citation | null;
  podcast: Podcast | null;
  busy: boolean;
  error: string | null;
  setSources: (sources: Source[]) => void;
  addSource: (source: Source) => void;
  updateSource: (source: Source) => void;
  removeSource: (sourceId: string) => void;
  setMessages: (messages: ChatMessage[]) => void;
  addMessage: (message: ChatMessage) => void;
  setSelectedCitation: (citation: Citation | null) => void;
  setPodcast: (podcast: Podcast | null) => void;
  setBusy: (busy: boolean) => void;
  setError: (error: string | null) => void;
}

export const useInsightsStore = create<InsightsState>((set) => ({
  sources: [],
  messages: [],
  selectedCitation: null,
  podcast: null,
  busy: false,
  error: null,
  setSources: (sources) => set({ sources }),
  addSource: (source) =>
    set((state) => ({
      sources: [source, ...state.sources.filter((item) => item.source_id !== source.source_id)]
    })),
  updateSource: (source) =>
    set((state) => ({
      sources: state.sources.map((item) => (item.source_id === source.source_id ? source : item))
    })),
  removeSource: (sourceId) =>
    set((state) => ({ sources: state.sources.filter((source) => source.source_id !== sourceId) })),
  setMessages: (messages) => set({ messages }),
  addMessage: (message) => set((state) => ({ messages: [...state.messages, message] })),
  setSelectedCitation: (selectedCitation) => set({ selectedCitation }),
  setPodcast: (podcast) => set({ podcast }),
  setBusy: (busy) => set({ busy }),
  setError: (error) => set({ error })
}));

