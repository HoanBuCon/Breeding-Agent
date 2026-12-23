import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { decideScroll, isNearBottom } from "./scroll";

interface LogContent {
  /** Grows with new content at the end only: older messages added above must neither follow nor flag it. */
  size: number;
  progress: string | null;
  awaitingOtp: boolean;
  detached: unknown;
  hasFailure: boolean;
  /** A message of the reader is on its way. */
  sending: boolean;
  oldestSeq: number | undefined;
  loadingOlder: boolean;
}

/** Moves the message log as its content changes: to the end for a reader who is there, or who just wrote; otherwise it only flags what is new. */
export function useLogScroll({
  size,
  progress,
  awaitingOtp,
  detached,
  hasFailure,
  sending,
  oldestSeq,
  loadingOlder,
}: LogContent) {
  const logRef = useRef<HTMLDivElement>(null);
  const nearBottom = useRef(true);
  const olderAnchor = useRef<{ height: number; top: number } | null>(null);
  const [unseen, setUnseen] = useState(false);
  const scrollToEnd = useCallback(() => {
    const log = logRef.current;
    if (!log) return;
    log.scrollTop = log.scrollHeight;
    nearBottom.current = true;
    setUnseen(false);
  }, []);
  const onScroll = () => {
    const log = logRef.current;
    if (!log) return;
    nearBottom.current = isNearBottom(log);
    if (nearBottom.current) setUnseen(false);
  };
  /** Call it when an older page is about to go in above: the reader then stays at the same message. */
  const holdPosition = () => {
    // Measured when the page arrives, not on the click: the person may have scrolled meanwhile.
    const log = logRef.current;
    if (!log) return;
    olderAnchor.current = { height: log.scrollHeight, top: log.scrollTop };
    // The button is disabled meanwhile and goes away with the last page; focus stays in the history, not on the body.
    if (log.contains(document.activeElement)) log.focus({ preventScroll: true });
  };

  const previousSize = useRef(size);
  useEffect(() => {
    const grew = size > previousSize.current;
    previousSize.current = size;
    if (decideScroll({ ownMessage: false, nearBottom: nearBottom.current }) === "follow") scrollToEnd();
    else if (grew) setUnseen(true);
  }, [size, progress, awaitingOtp, detached, hasFailure, scrollToEnd]);
  useLayoutEffect(() => {
    const log = logRef.current;
    const anchor = olderAnchor.current;
    if (!log || !anchor || loadingOlder) return;
    olderAnchor.current = null;
    log.scrollTop = anchor.top + (log.scrollHeight - anchor.height);
  }, [oldestSeq, loadingOlder]);
  useEffect(() => {
    if (sending && decideScroll({ ownMessage: true, nearBottom: nearBottom.current }) === "follow") scrollToEnd();
  }, [sending, scrollToEnd]);

  return { logRef, unseen, scrollToEnd, onScroll, holdPosition };
}
