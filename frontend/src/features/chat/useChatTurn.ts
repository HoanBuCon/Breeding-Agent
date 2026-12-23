import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/api/endpoints";
import type { Message, Turn } from "@/api/types";
import { attemptAnswered, chatErrorView, isAbort, newestSeq, serverHasAttempt, type ChatErrorView } from "./chatErrors";

interface Attempt {
  text: string;
  /** The newest `seq` known before this attempt, to tell later whether the server stored it. */
  seqBeforeAttempt: number;
}

type DetachedKind = "stopped" | "received";

interface UseChatTurnOptions {
  publicId: string;
  messages: readonly Message[];
  loadMessages: () => Promise<readonly Message[]>;
  refreshMessages: () => Promise<unknown>;
  onTurn: (turn: Turn) => void;
  /** Gives the typed text back to the box when the turn did not go through. */
  restoreText: (text: string) => void;
  /** Empties the box when an attempt starts, unless the person has typed something else since. */
  consumeText: (text: string) => void;
}

/**
 * One chat turn at a time. The server does not cancel a turn when the client stops waiting, so
 * "stopped" and "received" mean the agent may still be working: the answer arrives by the event
 * stream (`onReply`) or by reloading the messages.
 */
export function useChatTurn({
  publicId,
  messages,
  loadMessages,
  refreshMessages,
  onTurn,
  restoreText,
  consumeText,
}: UseChatTurnOptions) {
  const [pending, setPending] = useState<Attempt | null>(null);
  const [failure, setFailure] = useState<{ attempt: Attempt; view: ChatErrorView } | null>(null);
  const [detached, setDetached] = useState<{ attempt: Attempt; kind: DetachedKind } | null>(null);
  const [retrying, setRetrying] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const latestMessages = useRef(messages);
  useEffect(() => {
    latestMessages.current = messages;
  });

  const run = useCallback(
    async (attempt: Attempt) => {
      const abort = new AbortController();
      controller.current = abort;
      consumeText(attempt.text);
      setPending(attempt);
      setFailure(null);
      setDetached(null);
      try {
        const turn = await api.sendMessage(publicId, attempt.text, abort.signal);
        onTurn(turn);
        // The bubble stays until the stored message is on screen, so it does not blink out.
        await refreshMessages();
        setPending(null);
        return;
      } catch (error) {
        if (abort.signal.aborted || isAbort(error)) return;
        setPending(null);
        setFailure({ attempt, view: chatErrorView(error) });
        restoreText(attempt.text);
      }
      await refreshMessages();
    },
    [publicId, onTurn, refreshMessages, restoreText, consumeText],
  );

  const send = useCallback((text: string) => run({ text, seqBeforeAttempt: newestSeq(latestMessages.current) }), [run]);

  const stop = useCallback(() => {
    if (!pending) return;
    controller.current?.abort();
    setPending(null);
    setDetached({ attempt: pending, kind: "stopped" });
    void refreshMessages();
  }, [pending, refreshMessages]);

  /** Resends after a network failure, unless the server already holds the message. */
  const retry = useCallback(async () => {
    if (!failure) return;
    setRetrying(true);
    try {
      const fresh = await loadMessages();
      if (serverHasAttempt(fresh, failure.attempt.seqBeforeAttempt)) {
        setFailure(null);
        setDetached({ attempt: failure.attempt, kind: "received" });
      } else {
        await run(failure.attempt);
      }
    } catch (error) {
      setFailure({ attempt: failure.attempt, view: chatErrorView(error) });
    } finally {
      setRetrying(false);
    }
  }, [failure, loadMessages, run]);

  const onReply = useCallback(() => setDetached(null), []);

  const answered = detached !== null && attemptAnswered(messages, detached.attempt.seqBeforeAttempt);
  const activeDetached = detached !== null && !answered ? detached : null;
  // The stream can bring the stored message before the request answers: never show it twice.
  const unstored = pending ?? activeDetached?.attempt ?? null;
  const optimistic = unstored && !serverHasAttempt(messages, unstored.seqBeforeAttempt) ? unstored : null;

  return {
    sending: pending !== null,
    optimisticText: optimistic?.text ?? null,
    failure: failure?.view ?? null,
    retrying,
    detached: activeDetached?.kind ?? null,
    send,
    stop,
    retry,
    onReply,
    dismissFailure: () => setFailure(null),
  };
}
