import { create } from "zustand";

/**
 * Zustand UI store (Frontend stack: "UI state only").
 *
 * Server state belongs to TanStack Query; this store holds ephemeral
 * client-side UI state. F1 uses the topic draft (sample-topic chips set it,
 * the F2 research shell binds its textarea to it). No persistence middleware:
 * a page reload intentionally starts clean.
 */
interface UiState {
  topicDraft: string;
  setTopicDraft: (topic: string) => void;
  clearTopicDraft: () => void;
}

export const useUiStore = create<UiState>()((set) => ({
  topicDraft: "",
  setTopicDraft: (topic) => set({ topicDraft: topic }),
  clearTopicDraft: () => set({ topicDraft: "" }),
}));
