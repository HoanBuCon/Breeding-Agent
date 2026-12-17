import { Component, type ErrorInfo, type ReactNode } from "react";
import { Button } from "@/components/ui/button";

interface State {
  failed: boolean;
}

/** Last line of defence: a render error shows a block with a retry instead of a blank page (UI_DESIGN 7.6). */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Unhandled render error", error, info.componentStack);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" className="mx-auto mt-12 flex max-w-md flex-col items-center gap-3 rounded-md border border-destructive bg-card p-8 text-center">
        <h1 className="text-base font-semibold">Đã xảy ra lỗi</h1>
        <p className="text-muted-foreground">Trang không hiển thị được. Hãy thử lại; nếu vẫn lỗi, báo cho bộ phận IT.</p>
        <Button variant="outline" onClick={() => this.setState({ failed: false })}>
          Thử lại
        </Button>
      </div>
    );
  }
}
