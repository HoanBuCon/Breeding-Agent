import { useEffect, useRef, useState } from "react";
import { openConversationStream, type StreamHandler } from "@/api/sse";

/**
 * Keeps one event stream open for the conversation; `lost` is true when the server refused it.
 * The stream waits until `afterId` is known, and reopens only for another conversation, so a
 * refetch that changes `afterId` does not replay events.
 */
export function useConversationStream(publicId: string, onEvent: StreamHandler, afterId: number | undefined) {
  const handler = useRef(onEvent);
  const startAfter = useRef(afterId);
  useEffect(() => {
    handler.current = onEvent;
    startAfter.current = afterId;
  });
  const [lostFor, setLostFor] = useState<string | null>(null);
  const ready = afterId !== undefined;

  useEffect(() => {
    if (!ready) return;
    const stream = openConversationStream(publicId, {
      afterId: startAfter.current,
      onEvent: (event) => handler.current(event),
      onFatal: () => setLostFor(publicId),
    });
    return stream.close;
  }, [publicId, ready]);

  return { lost: lostFor === publicId };
}
