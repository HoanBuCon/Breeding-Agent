import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Pager } from "./Pager";

const show = (page: number, total: number, pageSize = 25) => {
  const onPageChange = vi.fn();
  render(<Pager page={page} pageSize={pageSize} total={total} onPageChange={onPageChange} />);
  return onPageChange;
};

describe("Pager", () => {
  it("shows the range of the first page and cannot go back", () => {
    show(0, 60);
    expect(screen.getByText("1–25 trong tổng 60")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Trang trước" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Trang sau" })).toBeEnabled();
  });

  it("ends the range at the total on the last page and cannot go on", () => {
    show(2, 60);
    expect(screen.getByText("51–60 trong tổng 60")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Trang sau" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Trang trước" })).toBeEnabled();
  });

  it("treats a total that fills the last page exactly as the end", () => {
    show(1, 50);
    expect(screen.getByText("26–50 trong tổng 50")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Trang sau" })).toBeDisabled();
  });

  it("has no next page when everything fits on one", () => {
    show(0, 3);
    expect(screen.getByText("1–3 trong tổng 3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Trang trước" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Trang sau" })).toBeDisabled();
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
});
