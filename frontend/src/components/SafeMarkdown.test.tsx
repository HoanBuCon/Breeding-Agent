import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { keepOnlyAllowed, SafeMarkdown } from "./SafeMarkdown";

function show(text: string) {
  return render(
    <MemoryRouter>
      <SafeMarkdown text={text} />
    </MemoryRouter>,
  );
}

describe("SafeMarkdown", () => {
  it("does not turn raw HTML into elements", () => {
    const { container } = show('Xin chào <script>window.pwned=1</script><img src="https://evil.example/x.png" onerror="x()"><b>đậm</b>');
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

  it("renders ordinary markdown", () => {
    const { container } = show("- một\n- hai\n\n**đậm**");
    expect(container.querySelectorAll("li")).toHaveLength(2);
    expect(container.querySelector("strong")?.textContent).toBe("đậm");
  });
});

describe("keepOnlyAllowed (urlTransform of react-markdown)", () => {
  it("keeps in-app paths and empties everything else", () => {
    expect(keepOnlyAllowed("/tickets/INC-000123")).toBe("/tickets/INC-000123");
    for (const url of ["javascript:alert(1)", "https://evil.example", "//evil.example", "data:text/html,x", "mailto:a@b.c", ""]) {
      expect(keepOnlyAllowed(url)).toBe("");
    }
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

  it("works inside list items and keeps invalid brackets as written", () => {
    const { container } = show("- ý một [KB-1#1]\n- ý hai [không phải nguồn]");
    expect(container.querySelectorAll("li [data-citation]")).toHaveLength(1);
    expect(container.textContent).toContain("[không phải nguồn]");
  });
});
