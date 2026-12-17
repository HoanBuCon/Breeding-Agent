/** Citations in agent answers: `[CODE#n]`, several in one bracket separated by `,` or `;`.
 * Same shape as backend `agent/nodes/citations.py` (BR-20); anything else stays as written. */

export type CitationPart =
  | { kind: "text"; value: string }
  | { kind: "citation"; refs: Citation[] };

export interface Citation {
  ref: string;
  documentCode: string;
  passage: number;
}

const BRACKET = /\[([^[\]\n]{1,200})\]/g;
const REF = /^([A-Za-z0-9][\w.-]*)#(\d+)$/;
const SEPARATOR = /\s*[,;]\s*/;

function parseBracket(inner: string): Citation[] | null {
  const parts = inner.trim().split(SEPARATOR).filter(Boolean);
  if (parts.length === 0) return null;
  const refs: Citation[] = [];
  for (const part of parts) {
    const match = REF.exec(part);
    if (!match) return null;
    refs.push({ ref: part, documentCode: match[1]!, passage: Number(match[2]) });
  }
  return refs;
}

export function splitCitations(text: string): CitationPart[] {
  const parts: CitationPart[] = [];
  let last = 0;
  for (const match of text.matchAll(BRACKET)) {
    const refs = parseBracket(match[1]!);
    if (!refs) continue;
    if (match.index > last) parts.push({ kind: "text", value: text.slice(last, match.index) });
    parts.push({ kind: "citation", refs });
    last = match.index + match[0].length;
  }
  if (last < text.length) parts.push({ kind: "text", value: text.slice(last) });
  return parts;
}
