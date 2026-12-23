import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  APPROVAL_STATUS_APPEARANCE,
  ApprovalStatusBadge,
  PriorityBadge,
  STATUS_APPEARANCE,
  StatusBadge,
} from "./TicketBadges";
import { APPROVAL_STATUS_LABEL, APPROVAL_STATUSES, STATUS_LABEL, STATUSES } from "@/lib/labels";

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
    ["new", "text-info"],
    ["pending_approval", "text-warning"],
    ["pending_user", "text-warning"],
    ["resolved", "text-success"],
    ["rejected", "text-destructive"],
    ["closed", "text-muted-foreground"],
    ["cancelled", "text-muted-foreground"],
  ])("puts the colour of %s on its icon and leaves the words unfilled", (status, colour) => {
    render(<StatusBadge status={status} />);
    const mark = screen.getByText(STATUS_LABEL[status as keyof typeof STATUS_LABEL]);
    expect(mark.querySelector("svg")).toHaveClass(colour);
    expect(mark.className).not.toMatch(/\bbg-/);
  });

  it("shows a neutral label, not the raw key, for an unknown status", () => {
    render(<StatusBadge status="archived" />);
    expect(screen.getByText("Không rõ")).toBeInTheDocument();
    expect(screen.queryByText("archived")).toBeNull();
  });
});

describe("PriorityBadge", () => {
  it.each([
    ["P1", "Khẩn cấp"],
    ["P2", "Cao"],
    ["P3", "Trung bình"],
    ["P4", "Thấp"],
  ])("%s shows its code, an icon and the level name for screen readers", (priority, name) => {
    const { container } = render(<PriorityBadge priority={priority} />);
    expect(screen.getByText(priority).closest("span")).toHaveTextContent(name);
    expect(container.querySelector("svg[aria-hidden='true']")).not.toBeNull();
  });

  it("makes only P1 loud", () => {
    render(
      <>
        <PriorityBadge priority="P1" />
        <PriorityBadge priority="P2" />
      </>,
    );
    expect(screen.getByText("P1").closest("span")).toHaveClass("text-destructive");
    expect(screen.getByText("P2").closest("span")).not.toHaveClass("text-destructive");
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
    ["pending", "text-warning"],
    ["approved", "text-info"],
    ["executed", "text-success"],
    ["rejected", "text-destructive"],
    ["execution_failed", "text-destructive"],
    ["expired", "text-muted-foreground"],
  ])("puts the colour of %s on its icon", (status, colour) => {
    render(<ApprovalStatusBadge status={status} />);
    expect(
      screen.getByText(APPROVAL_STATUS_LABEL[status as keyof typeof APPROVAL_STATUS_LABEL]).querySelector("svg"),
    ).toHaveClass(colour);
  });

  it("shows a neutral label, not the raw key, for an unknown status", () => {
    render(<ApprovalStatusBadge status="archived" />);
    expect(screen.getByText("Không rõ")).toBeInTheDocument();
    expect(screen.queryByText("archived")).toBeNull();
  });
});
