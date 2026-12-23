/** Brings a section into view from its heading. Focus alone scrolls just far enough to show the heading, which leaves what follows below the fold. */
export function focusSection(headingId: string): void {
  const heading = document.getElementById(headingId);
  heading?.focus({ preventScroll: true });
  // Not there in jsdom.
  heading?.scrollIntoView?.({ block: "start" });
}
