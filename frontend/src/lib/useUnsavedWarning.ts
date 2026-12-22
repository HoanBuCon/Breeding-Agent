import { useEffect } from "react";

/**
 * While `dirty`, the browser asks before the tab is closed or reloaded (UI_DESIGN 7.3). It does not
 * cover navigation inside the app: blocking that needs a data router, and the app uses BrowserRouter.
 */
export function useUnsavedWarning(dirty: boolean): void {
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = true; // older browsers ignore preventDefault here
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
}
