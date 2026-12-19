import { useQuery } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useMemo, useRef, useState } from "react";
import { Outlet } from "react-router-dom";
import { api } from "@/api/endpoints";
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

export type BannerKind = "stream_lost" | "demo";

/** At most one system banner at a time (UI_DESIGN 7.5): a lost connection outranks demo mode. */
export function pickBanner({ streamLost, demoMode }: { streamLost: boolean; demoMode: boolean }): BannerKind | null {
  if (streamLost) return "stream_lost";
  return demoMode ? "demo" : null;
}

/** Route layout between the shell and the pages: puts the banner at the top of the content area. */
export function BannerLayout() {
  const [reload, setReload] = useState<{ run: () => void } | null>(null);
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, retry: false, staleTime: Infinity });
  const bannerApi = useMemo(
    () => ({ setStreamLost: (run: (() => void) | null) => setReload(run ? { run } : null) }),
    [],
  );
  const kind = pickBanner({ streamLost: reload !== null, demoMode: health.data?.demo_mode === true });

  return (
    <BannerContext.Provider value={bannerApi}>
      {kind === "stream_lost" && (
        <div role="alert" className="flex flex-wrap items-center gap-3 border-b border-border-strong bg-warning-subtle px-4 py-2 text-warning">
          <span className="flex-1">Mất kết nối cập nhật trực tiếp. Câu trả lời mới có thể không tự hiện.</span>
          <Button size="sm" variant="outline" onClick={() => reload?.run()}>
            Tải lại tin nhắn
          </Button>
        </div>
      )}
      {kind === "demo" && (
        <div role="status" className="border-b border-border-strong bg-info-subtle px-4 py-2 text-info">
          Chế độ demo: dữ liệu và tài khoản đều là giả để thử nghiệm.
        </div>
      )}
      <Outlet />
    </BannerContext.Provider>
  );
}
