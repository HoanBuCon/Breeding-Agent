import { useEffect, useRef, useState } from "react";
import { openConversationStream, type StreamHandler } from "@/api/sse";

/** Keeps one event stream open for the conversation; `lost` is true when the server refused it. */
export function useConversationStream(publicId: string, onEvent: StreamHandler) {
  const handler = useRef(onEvent);
  useEffect(() => {
    handler.current = onEvent;
  });
  const [lostFor, setLostFor] = useState<string | null>(null);

  useEffect(() => {
    const stream = openConversationStream(publicId, {
      onEvent: (event) => handler.current(event),
      onFatal: () => setLostFor(publicId),
    });
    return stream.close;
  }, [publicId]);

  return { lost: lostFor === publicId };
}
