import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { axe } from "vitest-axe";
import { describe, expect, it, vi } from "vitest";
import { ConfirmDialog } from "./ConfirmDialog";

function Harness({ pending = false, onConfirm = () => undefined }: { pending?: boolean; onConfirm?: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button onClick={() => setOpen(true)}>Mở hộp thoại</button>
      <ConfirmDialog
        open={open}
        onOpenChange={setOpen}
        title="Từ chối yêu cầu APR-1?"
        description="Không thể hoàn tác."
        confirmLabel="Từ chối yêu cầu"
        tone="destructive"
        pending={pending}
        onConfirm={onConfirm}
      >
        <p>Lý do của bạn</p>
      </ConfirmDialog>
    </>
  );
}

describe("ConfirmDialog", () => {
  it("names the action in title and button, and puts cancel on the left", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "Mở hộp thoại" }));
    const dialog = screen.getByRole("dialog", { name: "Từ chối yêu cầu APR-1?" });
    expect(dialog).toHaveAccessibleDescription("Không thể hoàn tác.");
    const cancel = within(dialog).getByRole("button", { name: "Hủy" });
    const confirm = within(dialog).getByRole("button", { name: "Từ chối yêu cầu" });
    expect(cancel.compareDocumentPosition(confirm) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(confirm).toHaveClass("bg-destructive");
  });

  it("closes on Escape and gives focus back to the button that opened it", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const opener = screen.getByRole("button", { name: "Mở hộp thoại" });
    await user.click(opener);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(opener).toHaveFocus();
  });

  it("keeps focus inside while open", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "Mở hộp thoại" }));
    const dialog = screen.getByRole("dialog");
    for (let i = 0; i < 6; i += 1) {
      await user.tab();
      expect(dialog.contains(document.activeElement)).toBe(true);
    }
  });

  it("cannot be dismissed or confirmed twice while the action is running", async () => {
    const onConfirm = vi.fn();
    const user = userEvent.setup();
    const { rerender } = render(<Harness onConfirm={onConfirm} />);
    await user.click(screen.getByRole("button", { name: "Mở hộp thoại" }));
    const confirm = screen.getByRole("button", { name: "Từ chối yêu cầu" });
    await user.click(confirm);
    expect(onConfirm).toHaveBeenCalledTimes(1);

    rerender(<Harness pending onConfirm={onConfirm} />);
    await user.keyboard("{Escape}");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(within(screen.getByRole("dialog")).getByRole("button", { name: "Hủy" })).toBeDisabled();
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Từ chối yêu cầu" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it("has no serious accessibility violation", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "Mở hộp thoại" }));
    const results = await axe(document.body, { rules: { "color-contrast": { enabled: false } } });
    expect(results.violations).toEqual([]);
  });
});
