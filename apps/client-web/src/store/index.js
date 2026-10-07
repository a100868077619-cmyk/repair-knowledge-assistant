/* Lightweight in-memory + localStorage stores.
 * P2 will move the recent list to tenant-scoped storage; keep the
 * interface small so the swap is local to this module. */

const state = {
  searchContext: null, // { question, evidence, verification, materialUnits }
};

export function saveSearchContext(context) {
  state.searchContext = context;
}

export function getSearchContext() {
  return state.searchContext;
}

export function findEvidence(chunkId) {
  const context = state.searchContext;
  if (!context || !Array.isArray(context.evidence)) return null;
  return context.evidence.find((item) => item.chunk_id === chunkId) || null;
}

export function evidenceNeighbors(chunkId) {
  const context = state.searchContext;
  if (!context || !Array.isArray(context.evidence)) {
    return { prev: null, next: null, index: -1, total: 0 };
  }
  const index = context.evidence.findIndex((item) => item.chunk_id === chunkId);
  return {
    prev: index > 0 ? context.evidence[index - 1] : null,
    next: index >= 0 && index < context.evidence.length - 1 ? context.evidence[index + 1] : null,
    index,
    total: context.evidence.length,
  };
}

const RECENT_KEY = "client-web-recent-queries-v1";
const RECENT_LIMIT = 8;

export function listRecentQueries() {
  try {
    const raw = window.localStorage.getItem(RECENT_KEY);
    const parsed = JSON.parse(raw || "[]");
    return Array.isArray(parsed) ? parsed.filter((q) => typeof q === "string") : [];
  } catch {
    return [];
  }
}

export function addRecentQuery(question) {
  const text = String(question || "").trim();
  if (!text) return;
  const list = [text, ...listRecentQueries().filter((q) => q !== text)].slice(0, RECENT_LIMIT);
  try {
    window.localStorage.setItem(RECENT_KEY, JSON.stringify(list));
  } catch {
    /* storage unavailable (private mode) - recent list is optional */
  }
}

export function clearRecentQueries() {
  try {
    window.localStorage.removeItem(RECENT_KEY);
  } catch {
    /* ignore */
  }
}
