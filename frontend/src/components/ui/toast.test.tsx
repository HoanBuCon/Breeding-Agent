import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { TOAST_DURATION_MS, ToastProvider, useToast, type ToastInput } from "./toast";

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
  it("closes by itself after the duration, and not a moment earlier", () => {
    setup();
    open();
    advance(TOAST_DURATION_MS - 1);
    expect(screen.getByText("Đã lưu.")).toBeInTheDocument();
    advance(1);
    expect(screen.queryByText("Đã lưu.")).toBeNull();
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
});
