import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { APPROVAL_STATUS_APPEARANCE, ApprovalStatusBadge, PriorityBadge, STATUS_APPEARANCE, StatusBadge } from "./TicketBadges";
import { APPROVAL_STATUS_LABEL, APPROVAL_STATUSES, STATUS_LABEL, STATUSES } from "@/lib/format";

describe("StatusBadge", () => {
  it("covers every ticket status", () => {
    expect(Object.keys(STATUS_APPEARANCE).sort()).toEqual([...STATUSES].sort());
  });

  it("gives every status its own icon so color is not the only signal", () => {
    const icons = Object.values(STATUS_APPEARANCE).map((appearance) => appearance.icon);
    expect(new Set(icons).size).toBe(STATUSES.length);
  });

  it.each(STATUSES)("shows the Vietnamese label and a decorative icon for %s", (status) => {
    const { container } = render(<StatusBadge status={status} />);
    expect(screen.getByText(STATUS_LABEL[status])).toBeInTheDocument();
    expect(container.querySelector("svg[aria-hidden='true']")).not.toBeNull();
  });

  it.each([
    ["new", "bg-info-subtle"],
    ["pending_approval", "bg-warning-subtle"],
    ["pending_user", "bg-warning-subtle"],
    ["resolved", "bg-success-subtle"],
    ["rejected", "bg-destructive-subtle"],
    ["closed", "bg-muted"],
    ["cancelled", "bg-muted"],
  ])("colors %s with %s", (status, background) => {
    render(<StatusBadge status={status} />);
    expect(screen.getByText(STATUS_LABEL[status as keyof typeof STATUS_LABEL]).closest("span")).toHaveClass(background);
  });

  it("marks in-progress with a stronger outline than the other info states", () => {
    render(
      <>
        <StatusBadge status="in_progress" />
        <StatusBadge status="new" />
      </>,
    );
    expect(screen.getByText("Đang xử lý").closest("span")).toHaveClass("border-info");
    expect(screen.getByText("Mới").closest("span")).not.toHaveClass("border-info");
  });

  it("shows a neutral label, not the raw key, for an unknown status", () => {
    render(<StatusBadge status="archived" />);
    expect(screen.getByText("Không rõ")).toBeInTheDocument();
    expect(screen.queryByText("archived")).toBeNull();
  });
});

describe("PriorityBadge", () => {
  it.each([
    ["P1", "Khẩn cấp", "bg-destructive-subtle"],
    ["P2", "Cao", "bg-warning-subtle"],
    ["P3", "Trung bình", "bg-muted"],
    ["P4", "Thấp", "bg-muted"],
  ])("%s shows its code, an icon and the level name for screen readers", (priority, name, background) => {
    const { container } = render(<PriorityBadge priority={priority} />);
    const badge = screen.getByText(priority).closest("span")!;
    expect(badge).toHaveClass(background);
    expect(badge).toHaveTextContent(name);
    expect(container.querySelector("svg[aria-hidden='true']")).not.toBeNull();
  });

  it("gives each level its own icon so color is not the only signal", () => {
    const icons = ["P1", "P2", "P3", "P4"].map((priority) => {
      const { container, unmount } = render(<PriorityBadge priority={priority} />);
      const markup = container.querySelector("svg")!.getAttribute("class");
      unmount();
      return markup;
    });
    expect(new Set(icons).size).toBe(4);
  });
});

describe("ApprovalStatusBadge", () => {
  it("covers every approval status, each with its own icon", () => {
    expect(Object.keys(APPROVAL_STATUS_APPEARANCE).sort()).toEqual([...APPROVAL_STATUSES].sort());
    const icons = Object.values(APPROVAL_STATUS_APPEARANCE).map((appearance) => appearance.icon);
    expect(new Set(icons).size).toBe(APPROVAL_STATUSES.length);
  });

  it.each(APPROVAL_STATUSES)("shows the Vietnamese label and a decorative icon for %s", (status) => {
    const { container } = render(<ApprovalStatusBadge status={status} />);
    expect(screen.getByText(APPROVAL_STATUS_LABEL[status])).toBeInTheDocument();
    expect(container.querySelector("svg[aria-hidden='true']")).not.toBeNull();
  });

  it.each([
    ["pending", "bg-warning-subtle"],
    ["approved", "bg-info-subtle"],
    ["executed", "bg-success-subtle"],
    ["rejected", "bg-destructive-subtle"],
    ["execution_failed", "bg-destructive-subtle"],
    ["expired", "bg-muted"],
  ])("colors %s with %s", (status, background) => {
    render(<ApprovalStatusBadge status={status} />);
    expect(screen.getByText(APPROVAL_STATUS_LABEL[status as keyof typeof APPROVAL_STATUS_LABEL]).closest("span")).toHaveClass(background);
  });

  it("shows a neutral label, not the raw key, for an unknown status", () => {
    render(<ApprovalStatusBadge status="archived" />);
    expect(screen.getByText("Không rõ")).toBeInTheDocument();
    expect(screen.queryByText("archived")).toBeNull();
  });
});
