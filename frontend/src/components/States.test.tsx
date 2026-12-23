import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/api/client";
import { DetailSkeleton, EmptyState, ErrorState, RestrictedState, NoMatchState, TableSkeleton } from "./States";

describe("loading states", () => {
  it("draws the requested number of skeleton rows without text", () => {
    const { container } = render(<TableSkeleton rows={4} columns={3} />);
    expect(screen.getByRole("status", { name: "Đang tải danh sách" })).toBeInTheDocument();
    expect(container.querySelectorAll("[role='status'] > div")).toHaveLength(4);
  });

  it("offers a detail skeleton", () => {
    render(<DetailSkeleton />);
    expect(screen.getByRole("status", { name: "Đang tải chi tiết" })).toBeInTheDocument();
  });
});

describe("empty states", () => {
  it("says what is missing and what to do next", () => {
    render(<EmptyState title="Bạn chưa có yêu cầu nào." hint="Hãy mô tả vấn đề trong khung chat." />);
    expect(screen.getByRole("status")).toHaveTextContent("Bạn chưa có yêu cầu nào.");
    expect(screen.getByText("Hãy mô tả vấn đề trong khung chat.")).toBeInTheDocument();
  });

  it("tells a filter that matches nothing apart from no data, and clears the filter", async () => {
    const onClear = vi.fn();
    render(<NoMatchState subject="ticket" onClear={onClear} />);
    expect(screen.getByText("Không có ticket khớp bộ lọc.")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Xóa bộ lọc" }));
    expect(onClear).toHaveBeenCalledOnce();
  });
});

describe("error and forbidden states", () => {
  it("names the failure in plain words and retries", async () => {
    const onRetry = vi.fn();
    render(<ErrorState error={new ApiError(500, "internal", "Máy chủ đang bận")} onRetry={onRetry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Không tải được dữ liệu");
    await userEvent.setup().click(screen.getByRole("button", { name: "Thử lại" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it.each([
    [404, "not_found", "Không tìm thấy"],
    [403, "forbidden", "Không có quyền truy cập"],
  ])("a %i answer gets its own block with a way back and no retry button", (status, code, title) => {
    render(
      <MemoryRouter>
        <ErrorState
          error={new ApiError(status, code, "x")}
          onRetry={vi.fn()}
          backTo={{ to: "/desk", label: "Về hàng đợi" }}
        />
      </MemoryRouter>,
    );
    expect(screen.getByRole("heading", { name: title })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Về hàng đợi" })).toHaveAttribute("href", "/desk");
    expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull();
  });

  it("keeps the retry for a server failure", () => {
    render(<ErrorState error={new ApiError(500, "internal", "x")} onRetry={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Thử lại" })).toBeInTheDocument();
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("shows no retry button when retrying makes no sense", () => {
    render(<ErrorState error={new Error("x")} />);
    expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull();
  });

  it("gives a way back from a page the user may not see", () => {
    render(
      <MemoryRouter>
        <RestrictedState
          title="Khu vực này chỉ dành cho nhân viên IT."
          backTo={{ to: "/chat", label: "Quay lại chat" }}
        />
      </MemoryRouter>,
    );
    expect(screen.getByRole("link", { name: "Quay lại chat" })).toHaveAttribute("href", "/chat");
  });
});
