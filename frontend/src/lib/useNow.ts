import { useEffect, useState } from "react";

const MINUTE_MS = 60_000;

/** The current time, renewed every minute, for text such as "còn 2 giờ" that must not go stale on a page left open. */
export function useNow(refreshMs = MINUTE_MS): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), refreshMs);
    return () => window.clearInterval(timer);
  }, [refreshMs]);
  return now;
}
