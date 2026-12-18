/** Same limit as `q` of GET /desk/tickets; counted in characters, not UTF-16 units. */
export const MAX_SEARCH_CHARS = 100;

/** Text the server accepts as `q`: control characters (which it answers with 422) become spaces, runs of spaces collapse, the rest is cut at the limit. */
export function cleanSearchText(raw: string): string {
  const spaced = raw.replace(/\p{Cc}/gu, " ").replace(/\s+/g, " ").trim();
  return Array.from(spaced).slice(0, MAX_SEARCH_CHARS).join("").trim();
}
