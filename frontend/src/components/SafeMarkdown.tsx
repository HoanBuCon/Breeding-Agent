import { Link } from "react-router-dom";
import ReactMarkdown, { type Components } from "react-markdown";
import { Children, Fragment, type ReactNode } from "react";
import { splitCitations } from "@/lib/citations";
import { isAllowedLink } from "@/lib/safeLinks";

/**
 * Renders what the agent wrote (NFR-SEC-07). Raw HTML is not parsed (react-markdown shows it
 * as text and no rehype-raw plugin is installed), images are never loaded, and a link survives
 * only when it points at a route of this app; any other link shows as its text.
 */
/** A document label next to the text, never a link: the passage code only names a source. */
function CitationLabel({
  refs,
  known,
}: {
  refs: { ref: string; documentCode: string; passage: number }[];
  known: ReadonlyMap<string, Citation>;
}) {
  return (
    <>
      {refs.map((item) => (
        <span
          key={item.ref}
          title={sourceTitle(item, known.get(item.ref))}
          data-citation={item.ref}
          className="mx-0.5 inline-block rounded-sm border border-border bg-muted px-1 py-px align-baseline text-xs text-muted-foreground"
        >
          {item.documentCode} · mục {item.passage}
        </span>
      ))}
    </>
  );
}

function withCitations(children: ReactNode, known: ReadonlyMap<string, Citation>): ReactNode {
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

const components: Components = {
  a({ href, children }) {
    return isAllowedLink(href) ? <Link to={href} className="text-primary underline">{children}</Link> : <span>{children}</span>;
  },
  img({ alt }) {
    return <span className="italic text-muted-foreground">{alt ? `[Hình: ${alt}]` : "[Hình]"}</span>;
  },
  h1: ({ children }) => <p className="font-semibold">{withCitations(children)}</p>,
  h2: ({ children }) => <p className="font-semibold">{withCitations(children)}</p>,
  h3: ({ children }) => <p className="font-semibold">{withCitations(children)}</p>,
  li: ({ children }) => <li>{withCitations(children)}</li>,
  strong: ({ children }) => <strong>{withCitations(children)}</strong>,
  em: ({ children }) => <em>{withCitations(children)}</em>,
  p: ({ children }) => <p className="my-1 whitespace-pre-wrap">{withCitations(children)}</p>,
  ul: ({ children }) => <ul className="my-1 list-disc pl-5">{children}</ul>,
  ol: ({ children }) => <ol className="my-1 list-decimal pl-5">{children}</ol>,
  code: ({ children }) => <code className="rounded-sm bg-muted px-1 py-0.5 text-[0.85em]">{children}</code>,
  pre: ({ children }) => <pre className="my-1 overflow-x-auto rounded-sm bg-muted p-2 text-xs">{children}</pre>,
};

// Not a pass-through: even a link that slipped past the component never reaches the DOM as a
// URL, because the component above renders only allowlisted paths.
export const keepOnlyAllowed = (url: string): string => (isAllowedLink(url) ? url : "");

export function SafeMarkdown({ text }: { text: string }) {
  return (
    <div className="break-words">
      <ReactMarkdown components={components} urlTransform={keepOnlyAllowed}>
        {text}
      </ReactMarkdown>
    </div>
  );
}
