import { Check, X } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipProvider } from "@/components/ui/tooltip";

export const MAX_TOASTS = 3;
export const TOAST_DURATION_MS = 6000;

export interface ToastInput {
  message: string;
  action?: { label: string; onClick: () => void };
}

interface ToastItem extends ToastInput {
  id: number;
}

interface ToastApi {
  show: (toast: ToastInput) => void;
}

const ToastContext = createContext<ToastApi>({ show: () => undefined });

export const useToast = () => useContext(ToastContext);

/** Keeps the newest toasts only, so a burst never covers the screen. */
export function appendToast(current: readonly ToastItem[], next: ToastItem): ToastItem[] {
  return [...current, next].slice(-MAX_TOASTS);
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const nextId = useRef(1);
  const show = useCallback((toast: ToastInput) => {
    const item = { ...toast, id: nextId.current++ };
    setToasts((current) => appendToast(current, item));
  }, []);
  const dismiss = useCallback((id: number) => setToasts((current) => current.filter((t) => t.id !== id)), []);
  const api = useMemo(() => ({ show }), [show]);

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div
        role="region"
        aria-label="Thông báo"
        aria-live="polite"
        className="pointer-events-none fixed right-4 bottom-4 z-50 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2 max-md:bottom-[calc(var(--bottom-nav-height)+1rem)]"
      >
        {/* The toasts live outside the frame, so they cannot use the tooltip provider of the frame. */}
        <TooltipProvider>
          {toasts.map((toast) => (
            <ToastCard key={toast.id} toast={toast} onDismiss={() => dismiss(toast.id)} />
          ))}
        </TooltipProvider>
      </div>
    </ToastContext.Provider>
  );
}

function ToastCard({ toast, onDismiss }: { toast: ToastItem; onDismiss: () => void }) {
  const [paused, setPaused] = useState(false);
  const sticky = toast.action !== undefined;
  const dismiss = useRef(onDismiss);
  useEffect(() => {
    dismiss.current = onDismiss;
  });

  useEffect(() => {
    if (sticky || paused) return;
    const timer = setTimeout(() => dismiss.current(), TOAST_DURATION_MS);
    return () => clearTimeout(timer);
  }, [sticky, paused]);

  return (
    <div
      data-toast
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
      className="pointer-events-auto flex items-start gap-2 overflow-hidden rounded-md border border-border bg-popover pr-2 text-popover-foreground shadow-md"
    >
      {/* Every toast reports something that was done; errors stay next to what failed. */}
      <span className="flex w-10 shrink-0 items-center justify-center self-stretch bg-success text-background">
        <Check className="size-5" aria-hidden />
      </span>
      <p className="min-w-0 flex-1 self-center py-3 pl-1">{toast.message}</p>
      {toast.action && (
        <Button
          size="sm"
          variant="secondary"
          className="mt-2"
          onClick={() => {
            toast.action?.onClick();
            onDismiss();
          }}
        >
          {toast.action.label}
        </Button>
      )}
      <Tooltip content="Đóng thông báo">
        <Button size="icon-sm" variant="ghost" className="mt-2" aria-label="Đóng thông báo" onClick={onDismiss}>
          <X className="size-4" aria-hidden />
        </Button>
      </Tooltip>
    </div>
  );
}
