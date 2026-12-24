import { useEffect } from "react";

// One entry per form that holds unsent input. A registry, because the router accepts only one
// blocker at a time: forms register here and `UnsavedChangesGuard` alone does the blocking.
const dirtyForms = new Set<symbol>();

export function hasUnsavedInput(): boolean {
  return dirtyForms.size > 0;
}

/**
 * While `dirty`, leaving asks first (UI_DESIGN 5.4): the browser does for closing or reloading the
 * tab, `UnsavedChangesGuard` for navigation inside the app.
 */
export function useUnsavedWarning(dirty: boolean): void {
  useEffect(() => {
    if (!dirty) return;
    const form = Symbol();
    dirtyForms.add(form);
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = true; // older browsers ignore preventDefault here
    };
    window.addEventListener("beforeunload", warn);
    return () => {
      dirtyForms.delete(form);
      window.removeEventListener("beforeunload", warn);
    };
  }, [dirty]);
}
