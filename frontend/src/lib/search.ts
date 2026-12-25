import { SEARCH_MAX_CHARS } from "./limits";

/** Text the server accepts as `q`: control characters (which it answers with 422) become spaces, runs of spaces collapse, the rest is cut at the limit. */
export function cleanSearchText(raw: string): string {
  const spaced = raw
    .replace(/\p{Cc}/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
  return Array.from(spaced).slice(0, SEARCH_MAX_CHARS).join("").trim();
}

/** As the server compares text: case and Vietnamese marks do not count. */
export const foldText = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/đ/g, "d");
