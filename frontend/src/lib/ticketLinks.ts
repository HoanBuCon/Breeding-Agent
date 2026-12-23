import { ticketPath } from "@/lib/routes";
/** Ticket numbers in text the agent wrote become links to the ticket page. */

// Prefixes and width of the numbers the server draws (models/schema.py). A letter, digit, hyphen or
// underscore on either side means the match is part of a longer code, not a ticket number.
const TICKET_NUMBER = /(?<![\p{L}\p{N}_-])(?:INC|REQ|INQ)-\d{6}(?![\p{L}\p{N}_-])/gu;

// Code stays literal, and a link cannot hold another link.
const UNTOUCHED_TAGS: readonly string[] = ["a", "code", "pre"];

/** The part of a hast node this plugin reads and writes. */
interface HastNode {
  type: string;
  tagName?: string;
  value?: string;
  properties?: Record<string, unknown>;
  children?: HastNode[];
}

const textNode = (value: string): HastNode => ({ type: "text", value });

const linkNode = (number: string): HastNode => ({
  type: "element",
  tagName: "a",
  properties: { href: ticketPath(number) },
  children: [textNode(number)],
});

function linkText(value: string): HastNode[] {
  const nodes: HastNode[] = [];
  let last = 0;
  for (const match of value.matchAll(TICKET_NUMBER)) {
    if (match.index > last) nodes.push(textNode(value.slice(last, match.index)));
    nodes.push(linkNode(match[0]));
    last = match.index + match[0].length;
  }
  if (last < value.length) nodes.push(textNode(value.slice(last)));
  return nodes;
}

function visit(node: HastNode): void {
  if (!node.children || UNTOUCHED_TAGS.includes(node.tagName ?? "")) return;
  node.children = node.children.flatMap((child) => {
    if (child.type === "text") return linkText(child.value ?? "");
    visit(child);
    return [child];
  });
}

/** A rehype plugin: it builds elements from parsed markdown, so no HTML string is ever involved. */
export function rehypeTicketLinks() {
  return (tree: HastNode) => visit(tree);
}
