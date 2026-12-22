import { useQuery } from "@tanstack/react-query";
import { createContext, Suspense, useContext, useEffect, useMemo, useRef, useState } from "react";
import { Outlet } from "react-router-dom";
import { api } from "@/api/endpoints";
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

const healthQuery = { queryKey: ["health"], queryFn: api.health, retry: false, staleTime: Infinity } as const;

const DEMO_TEXT = "Chế độ demo: dữ liệu giả";

/** Says in the shell bar that everything on screen is made up; it takes no row of its own. */
export function DemoTag() {
  const health = useQuery(healthQuery);
  if (health.data?.demo_mode !== true) return null;
  return (
    <span role="status" title="Dữ liệu và tài khoản đều là giả để thử nghiệm." className="shrink-0 rounded-sm border border-shell-muted px-1.5 text-xs text-shell-muted">
      <span aria-hidden className="lg:hidden">Demo</span>
      <span className="max-lg:sr-only">{DEMO_TEXT}</span>
    </span>
  );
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
        <div ref={publishHeight} role="alert" className="flex flex-wrap items-center gap-3 border-b border-border bg-warning-subtle px-4 py-1.5 text-warning">
          <span className="flex-1">Mất kết nối cập nhật trực tiếp. Câu trả lời mới có thể không tự hiện.</span>
          <Button size="sm" variant="outline" onClick={() => reload.run()}>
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
