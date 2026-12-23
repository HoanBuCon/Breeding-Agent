import { Link } from "react-router-dom";
import ReactMarkdown, { type Components } from "react-markdown";
import { Children, Fragment, useMemo, type ReactNode } from "react";
import type { Citation as CitedSource } from "@/api/types";
import { ScrollArea } from "@/components/ui/scroll-area";
import { splitCitations } from "@/lib/citations";
import { isAllowedLink } from "@/lib/safeLinks";
import { rehypeTicketLinks } from "@/lib/ticketLinks";

const NO_CITATIONS: readonly CitedSource[] = [];
const TICKET_PLUGINS = [rehypeTicketLinks];

/** Tooltip of a citation label: the document and section when the viewer may see them, else only the code. */
export function sourceTitle(item: { ref: string }, source: CitedSource | undefined): string {
  if (!source) return item.ref;
  return source.heading ? `${source.document_title} - ${source.heading}` : source.document_title;
}

/** A document label next to the text, never a link: the passage code only names a source. */
function CitationLabel({
  refs,
  known,
}: {
  refs: { ref: string; documentCode: string; passage: number }[];
  known: ReadonlyMap<string, CitedSource>;
}) {
  return (
    <>
      {refs.map((item) => (
        <span
          key={item.ref}
          title={sourceTitle(item, known.get(item.ref))}
          data-citation={item.ref}
          className="mx-0.5 inline-block rounded-sm bg-muted px-1 align-baseline text-xs text-muted-foreground"
        >
          {item.documentCode} · mục {item.passage}
        </span>
      ))}
    </>
  );
}

function withCitations(children: ReactNode, known: ReadonlyMap<string, CitedSource>): ReactNode {
  return Children.map(children, (child, index) =>
    typeof child === "string"
      ? splitCitations(child).map((part, i) =>
          part.kind === "text" ? (
            <Fragment key={`${index}-${i}`}>{part.value}</Fragment>
          ) : (
            <CitationLabel key={`${index}-${i}`} refs={part.refs} known={known} />
          ),
        )
      : child,
  );
}

function buildComponents(known: ReadonlyMap<string, CitedSource>): Components {
  const cited = (children: ReactNode) => withCitations(children, known);
  return {
    a({ href, children }) {
      return isAllowedLink(href) ? (
        <Link to={href} className="link">
          {children}
        </Link>
      ) : (
        <span>{children}</span>
      );
    },
    img({ alt }) {
      return <span className="italic text-muted-foreground">{alt ? `[Hình: ${alt}]` : "[Hình]"}</span>;
    },
    h1: ({ children }) => <p className="font-semibold">{cited(children)}</p>,
    h2: ({ children }) => <p className="font-semibold">{cited(children)}</p>,
    h3: ({ children }) => <p className="font-semibold">{cited(children)}</p>,
    li: ({ children }) => <li>{cited(children)}</li>,
    strong: ({ children }) => <strong>{cited(children)}</strong>,
    em: ({ children }) => <em>{cited(children)}</em>,
    p: ({ children }) => <p className="my-1 whitespace-pre-wrap">{cited(children)}</p>,
    ul: ({ children }) => <ul className="my-1 list-disc pl-6">{children}</ul>,
    ol: ({ children }) => <ol className="my-1 list-decimal pl-6">{children}</ol>,
    code: ({ children }) => <code className="rounded-sm bg-muted px-1 py-0.5 text-[0.85em]">{children}</code>,
    pre: ({ children }) => (
      <ScrollArea as="pre" orientation="horizontal" size="sm" className="my-1 rounded-sm bg-muted p-2 text-xs">
        {children}
      </ScrollArea>
    ),
  };
}

// Not a pass-through: even a link that slipped past the component never reaches the DOM as a
// URL, because the component above renders only allowlisted paths.
export const keepOnlyAllowed = (url: string): string => (isAllowedLink(url) ? url : "");

interface SafeMarkdownProps {
  text: string;
  citations?: readonly CitedSource[];
  linkTickets?: boolean;
}

/**
 * Renders what the agent wrote (NFR-SEC-07). Raw HTML is not parsed (react-markdown shows it
 * as text and no rehype-raw plugin is installed), images are never loaded, and a link survives
 * only when it points at a route of this app; any other link shows as its text. `citations` only
 * names sources the viewer may see; it never creates a link. `linkTickets` turns ticket numbers
 * into links to the ticket page, for a reader who is signed in.
 */
export function SafeMarkdown({ text, citations = NO_CITATIONS, linkTickets = false }: SafeMarkdownProps) {
  const components = useMemo(
    () => buildComponents(new Map(citations.map((source) => [source.ref, source]))),
    [citations],
  );
  return (
    <div className="break-words">
      <ReactMarkdown
        components={components}
        urlTransform={keepOnlyAllowed}
        rehypePlugins={linkTickets ? TICKET_PLUGINS : undefined}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}
