import { create } from "zustand";

/**
 * Zustand store for ephemeral client-side UI state only. Server state
 * belongs to TanStack Query. The topic draft is set by the hero
 * sample-topic chips and bound to the research panel textarea; it is not
 * persisted, so a page reload starts clean.
 */
interface UiState {
  topicDraft: string;
  setTopicDraft: (topic: string) => void;
}

export const useUiStore = create<UiState>()((set) => ({
  topicDraft: "",
  setTopicDraft: (topic) => set({ topicDraft: topic }),
}));
