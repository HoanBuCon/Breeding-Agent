import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { TooltipProvider } from "@/components/ui/tooltip";
import { Pager } from "./Pager";

const show = (page: number, total: number, pageSize = 25, loading = false) => {
  const onPageChange = vi.fn();
  render(<Pager page={page} pageSize={pageSize} total={total} onPageChange={onPageChange} loading={loading} />, {
    wrapper: TooltipProvider,
  });
  return onPageChange;
};

describe("Pager", () => {
  it("shows the range of the first page and cannot go back", () => {
    show(0, 60);
    expect(screen.getByText("1–25 trong tổng 60")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Trang trước" })).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByRole("button", { name: "Trang sau" })).toHaveAttribute("aria-disabled", "false");
  });

  it("ends the range at the total on the last page and cannot go on", () => {
    show(2, 60);
    expect(screen.getByText("51–60 trong tổng 60")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Trang sau" })).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByRole("button", { name: "Trang trước" })).toHaveAttribute("aria-disabled", "false");
  });

  it("treats a total that fills the last page exactly as the end", () => {
    show(1, 50);
    expect(screen.getByText("26–50 trong tổng 50")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Trang sau" })).toHaveAttribute("aria-disabled", "true");
  });

  it("has no next page when everything fits on one", () => {
    show(0, 3);
    expect(screen.getByText("1–3 trong tổng 3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Trang trước" })).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByRole("button", { name: "Trang sau" })).toHaveAttribute("aria-disabled", "true");
  });

  it("shows nothing for an empty list", () => {
    show(0, 0);
    expect(screen.queryByRole("navigation")).toBeNull();
  });

  it("asks for the neighbouring page from the keyboard", async () => {
    const user = userEvent.setup();
    const onPageChange = show(1, 100);
    await user.tab();
    await user.keyboard("{Enter}");
    expect(onPageChange).toHaveBeenLastCalledWith(0);
    await user.tab();
    await user.keyboard("{Enter}");
    expect(onPageChange).toHaveBeenLastCalledWith(2);
  });

  it("offers the last page that has data when the page is past the end", async () => {
    const user = userEvent.setup();
    const onPageChange = show(7, 60);
    expect(screen.getByRole("status")).toHaveTextContent("Trang này không có dữ liệu (tổng 60).");
    expect(screen.queryByRole("button", { name: "Trang sau" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Về trang cuối" }));
    expect(onPageChange).toHaveBeenCalledWith(2);
  });

  it("does not ask for a page beyond either end, even when the button is pressed", async () => {
    const user = userEvent.setup();
    const first = show(0, 60);
    await user.click(screen.getByRole("button", { name: "Trang trước" }));
    expect(first).not.toHaveBeenCalled();
    const last = show(2, 60);
    const next = screen.getAllByRole("button", { name: "Trang sau" })[1]!;
    await user.click(next);
    expect(last).not.toHaveBeenCalled();
  });

  it("keeps focus on the button just pressed when it turns out to be the last page", async () => {
    const user = userEvent.setup();
    const view = render(<Pager page={0} pageSize={25} total={50} onPageChange={() => undefined} />, {
      wrapper: TooltipProvider,
    });
    const next = screen.getByRole("button", { name: "Trang sau" });
    await user.click(next);
    expect(next).toHaveFocus();
    view.rerender(<Pager page={1} pageSize={25} total={50} onPageChange={() => undefined} />);
    expect(screen.getByRole("button", { name: "Trang sau" })).toBe(next);
    expect(next).toHaveFocus();
    expect(next).toHaveAttribute("aria-disabled", "true");
  });

  it("says it is loading instead of showing a range that does not match the rows", () => {
    show(1, 60, 25, true);
    expect(screen.getByText("Đang tải...")).toBeInTheDocument();
    expect(screen.queryByText(/trong tổng/)).toBeNull();
    expect(screen.getByRole("button", { name: "Trang sau" })).toBeInTheDocument();
  });

  it("does not offer the way back from a page past the end while that page is loading", () => {
    show(7, 60, 25, true);
    expect(screen.queryByRole("button", { name: "Về trang cuối" })).toBeNull();
  });
});
