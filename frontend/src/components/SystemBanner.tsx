import { createContext, Suspense, useContext, useEffect, useMemo, useRef, useState } from "react";
import { Outlet } from "react-router-dom";
import { PageLoading } from "@/components/States";
import { Button } from "@/components/ui/button";

interface BannerApi {
  /** Set by the chat while its live update stream is down; null clears it. */
  setStreamLost: (reload: (() => void) | null) => void;
}

const BannerContext = createContext<BannerApi>({ setStreamLost: () => undefined });

/** Reports a lost live stream for as long as `reload` is non-null. */
export function useStreamLostBanner(reload: (() => void) | null) {
  const { setStreamLost } = useContext(BannerContext);
  const latest = useRef(reload);
  useEffect(() => {
    latest.current = reload;
  });
  const lost = reload !== null;
  useEffect(() => {
    if (!lost) return;
    setStreamLost(() => latest.current?.());
    return () => setStreamLost(null);
  }, [lost, setStreamLost]);
}

const BANNER_HEIGHT_VAR = "--banner-height";

/** Publishes the height of the banner, which wraps on narrow screens, so that the pages that fill
 * the window leave room for it. */
function publishHeight(element: HTMLElement | null) {
  if (!element) return;
  const root = document.documentElement;
  const apply = () => root.style.setProperty(BANNER_HEIGHT_VAR, `${element.offsetHeight}px`);
  const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(apply);
  observer?.observe(element);
  apply();
  return () => {
    observer?.disconnect();
    root.style.removeProperty(BANNER_HEIGHT_VAR);
  };
}

/** Route layout between the shell and the pages: a lost live stream is said at the top of the content area. */
export function BannerLayout() {
  const [reload, setReload] = useState<{ run: () => void } | null>(null);
  const bannerApi = useMemo(
    () => ({ setStreamLost: (run: (() => void) | null) => setReload(run ? { run } : null) }),
    [],
  );

  return (
    <BannerContext.Provider value={bannerApi}>
      {reload && (
        <div
          ref={publishHeight}
          role="alert"
          className="flex flex-wrap items-center gap-3 border-b border-border bg-warning-subtle px-(--page-gutter) py-1 text-warning"
        >
          <span className="flex-1">Mất kết nối cập nhật trực tiếp. Câu trả lời mới có thể không tự hiện.</span>
          <Button size="sm" variant="secondary" onClick={() => reload.run()}>
            Tải lại tin nhắn
          </Button>
        </div>
      )}
      <Suspense fallback={<PageLoading />}>
        <Outlet />
      </Suspense>
    </BannerContext.Provider>
  );
}
