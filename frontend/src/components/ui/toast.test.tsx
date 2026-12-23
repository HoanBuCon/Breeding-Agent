import { act, fireEvent, render, screen } from "@testing-library/react";
import { axe } from "vitest-axe";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MAX_TOASTS, TOAST_DURATION_MS, ToastProvider, appendToast, useToast, type ToastInput } from "./toast";

function Trigger({ toast }: { toast: ToastInput }) {
  const { show } = useToast();
  return <button onClick={() => show(toast)}>mở</button>;
}

function setup(toast: ToastInput = { message: "Đã lưu." }) {
  vi.useFakeTimers();
  return render(
    <ToastProvider>
      <Trigger toast={toast} />
    </ToastProvider>,
  );
}

const open = () => fireEvent.click(screen.getByText("mở"));
const advance = (ms: number) => act(() => void vi.advanceTimersByTime(ms));

beforeEach(() => vi.useRealTimers());

describe("toast", () => {
  it("keeps a polite live region in the page before any toast exists", () => {
    setup();
    expect(screen.getByRole("region", { name: "Thông báo" })).toHaveAttribute("aria-live", "polite");
  });

  it("closes by itself after the duration, and not a moment earlier", () => {
    setup();
    open();
    advance(TOAST_DURATION_MS - 1);
    expect(screen.getByText("Đã lưu.")).toBeInTheDocument();
    advance(1);
    expect(screen.queryByText("Đã lưu.")).toBeNull();
  });

  it("stops counting while the pointer is over it and resumes after", () => {
    setup();
    open();
    const card = screen.getByText("Đã lưu.").closest("[data-toast]") as HTMLElement;
    fireEvent.mouseEnter(card);
    advance(TOAST_DURATION_MS * 3);
    expect(screen.getByText("Đã lưu.")).toBeInTheDocument();
    fireEvent.mouseLeave(card);
    advance(TOAST_DURATION_MS);
    expect(screen.queryByText("Đã lưu.")).toBeNull();
  });

  it("stops counting while focus is inside it", () => {
    setup();
    open();
    fireEvent.focus(screen.getByRole("button", { name: "Đóng thông báo" }));
    advance(TOAST_DURATION_MS * 2);
    expect(screen.getByText("Đã lưu.")).toBeInTheDocument();
  });

  it("does not close a toast that carries an action, and runs the action once", () => {
    const onClick = vi.fn();
    setup({ message: "Đã gửi.", action: { label: "Hoàn tác", onClick } });
    open();
    advance(TOAST_DURATION_MS * 5);
    fireEvent.click(screen.getByRole("button", { name: "Hoàn tác" }));
    expect(onClick).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Đã gửi.")).toBeNull();
  });

  it("closes with its own button", () => {
    setup();
    open();
    fireEvent.click(screen.getByRole("button", { name: "Đóng thông báo" }));
    expect(screen.queryByText("Đã lưu.")).toBeNull();
  });

  it("shows at most three, dropping the oldest", () => {
    setup();
    for (let i = 0; i < MAX_TOASTS + 2; i += 1) open();
    expect(document.querySelectorAll("[data-toast]")).toHaveLength(MAX_TOASTS);
    const items = Array.from({ length: 5 }, (_, id) => ({ id, message: "m" }));
    expect(
      items.reduce((list: { id: number; message: string }[], item) => appendToast(list, item), []).map((t) => t.id),
    ).toEqual([2, 3, 4]);
  });

  it("has no serious accessibility violation while a toast is shown", async () => {
    vi.useRealTimers();
    const view = render(
      <ToastProvider>
        <Trigger toast={{ message: "Đã lưu.", action: { label: "Hoàn tác", onClick: () => undefined } }} />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByText("mở"));
    const results = await axe(view.container.ownerDocument.body, { rules: { "color-contrast": { enabled: false } } });
    expect(results.violations).toEqual([]);
  });
});
