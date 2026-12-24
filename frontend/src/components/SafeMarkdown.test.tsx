import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Citation } from "@/api/types";
import { SafeMarkdown } from "./SafeMarkdown";

const source = (overrides: Partial<Citation> = {}): Citation => ({
  ref: "KB-023#2",
  document_code: "KB-023",
  ord: 2,
  document_title: "Chính sách mật khẩu",
  heading: "Độ dài tối thiểu",
  ...overrides,
});

function show(text: string, citations?: readonly Citation[]) {
  return render(
    <MemoryRouter>
      <SafeMarkdown text={text} citations={citations} />
    </MemoryRouter>,
  );
}

describe("SafeMarkdown", () => {
  it("does not turn raw HTML into elements", () => {
    const { container } = show(
      'Xin chào <script>window.pwned=1</script><img src="https://evil.example/x.png" onerror="x()"><b>đậm</b>',
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container.textContent).toContain("<script>");
  });

  it("never loads an external image, and keeps the alt text", () => {
    const { container } = show("![mã QR](https://evil.example/track.png)");
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain("mã QR");
  });

  it("shows a javascript: link as plain text", () => {
    const { container } = show("[bấm vào đây](javascript:alert(1))");
    expect(container.querySelector("a")).toBeNull();
    expect(container.textContent).toBe("bấm vào đây");
  });

  it("shows an external link as plain text", () => {
    const { container } = show("[trang ngoài](https://evil.example/login) và <https://evil.example>");
    expect(container.querySelector("a")).toBeNull();
    expect(container.textContent).toContain("trang ngoài");
  });

  it("keeps a link to a route of the app, without leaving the page", () => {
    show("Xem [ticket](/tickets/INC-000123).");
    const link = screen.getByRole("link", { name: "ticket" });
    expect(link).toHaveAttribute("href", "/tickets/INC-000123");
    expect(link).not.toHaveAttribute("target");
  });
});

describe("SafeMarkdown citations", () => {
  it("shows a valid citation as a label, not as a link and not as bracket text", () => {
    const { container } = show("Tối thiểu 12 ký tự [KB-023#2][CS-001#2].");
    const labels = container.querySelectorAll("[data-citation]");
    expect([...labels].map((l) => l.textContent)).toEqual(["KB-023 · mục 2", "CS-001 · mục 2"]);
    expect(container.textContent).not.toContain("[KB-023#2]");
    expect(container.querySelector("a")).toBeNull();
  });
});

describe("SafeMarkdown citations the viewer may see", () => {
  it("names the document and section on the label of a known source, and only the code on an unknown one", () => {
    const { container } = show("Đủ 12 ký tự [KB-023#2] và đổi định kỳ [CS-001#1].", [source()]);
    expect(container.querySelector("[data-citation='KB-023#2']")).toHaveAttribute(
      "title",
      "Chính sách mật khẩu - Độ dài tối thiểu",
    );
    const unknown = container.querySelector("[data-citation='CS-001#1']");
    expect(unknown).toHaveAttribute("title", "CS-001#1");
    expect(unknown).toHaveTextContent("CS-001 · mục 1");
    expect(container.textContent).not.toContain("Chính sách mật khẩu");
  });
});
