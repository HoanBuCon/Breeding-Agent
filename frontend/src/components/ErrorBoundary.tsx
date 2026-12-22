import { Component, type ErrorInfo, type ReactNode } from "react";
import { Button } from "@/components/ui/button";

// What Chrome, Firefox, Safari and Vite say when the file of a lazy page cannot be loaded, which
// happens to an open tab after the app is rebuilt: the old file names are gone from the server.
const PAGE_LOAD_ERROR =
  /dynamically imported module|Importing a module script failed|not a valid JavaScript MIME type|Unable to preload CSS/i;

interface State {
  failed: boolean;
  /** React.lazy keeps the failed import, so only a reload of the document can fetch the page again. */
  needsReload: boolean;
}

/** Last line of defence: a render error shows a block with a retry instead of a blank page (UI_DESIGN 7.6). */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { failed: false, needsReload: false };

  static getDerivedStateFromError(error: unknown): State {
    return { failed: true, needsReload: error instanceof Error && PAGE_LOAD_ERROR.test(error.message) };
  }

  // One reload per press: nothing reloads on its own, so a page that still fails cannot loop.
  retry = () => {
    if (this.state.needsReload) window.location.reload();
    else this.setState({ failed: false });
  };

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Unhandled render error", error, info.componentStack);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" className="mx-auto mt-12 flex max-w-md flex-col items-center gap-3 rounded-md border border-destructive bg-card p-8 text-center">
        <h1 className="text-base font-semibold">Đã xảy ra lỗi</h1>
        <p className="text-muted-foreground">
          {this.state.needsReload
            ? "Không tải được trang, có thể do ứng dụng vừa được cập nhật. Bấm Thử lại để tải lại; nếu vẫn lỗi, báo cho bộ phận IT."
            : "Trang không hiển thị được. Hãy thử lại; nếu vẫn lỗi, báo cho bộ phận IT."}
        </p>
        <Button variant="outline" onClick={this.retry}>
          Thử lại
        </Button>
      </div>
    );
  }
}
