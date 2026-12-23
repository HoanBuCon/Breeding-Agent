import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Citation } from "@/api/types";
import { keepOnlyAllowed, SafeMarkdown, sourceTitle } from "./SafeMarkdown";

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

  it("renders ordinary markdown", () => {
    const { container } = show("- một\n- hai\n\n**đậm**");
    expect(container.querySelectorAll("li")).toHaveLength(2);
    expect(container.querySelector("strong")?.textContent).toBe("đậm");
  });
});

describe("keepOnlyAllowed (urlTransform of react-markdown)", () => {
  it("keeps in-app paths and empties everything else", () => {
    expect(keepOnlyAllowed("/tickets/INC-000123")).toBe("/tickets/INC-000123");
    for (const url of [
      "javascript:alert(1)",
      "https://evil.example",
      "//evil.example",
      "data:text/html,x",
      "mailto:a@b.c",
      "",
    ]) {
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

describe("sourceTitle", () => {
  it("joins document and section, and drops the dash when the section has no title", () => {
    expect(sourceTitle({ ref: "KB-023#2" }, source())).toBe("Chính sách mật khẩu - Độ dài tối thiểu");
    expect(sourceTitle({ ref: "KB-023#2" }, source({ heading: "" }))).toBe("Chính sách mật khẩu");
  });

  it("is the code itself for a source the viewer does not know", () => {
    expect(sourceTitle({ ref: "CS-001#1" }, undefined)).toBe("CS-001#1");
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

  it("matches a source by its whole reference, not by the document code", () => {
    const { container } = show("[KB-023#3]", [source()]);
    expect(container.querySelector("[data-citation='KB-023#3']")).toHaveAttribute("title", "KB-023#3");
  });

  it("names the source inside a list item and a bold phrase too", () => {
    const { container } = show("- ý [KB-023#2]\n\n**đậm [KB-023#2]**", [source()]);
    for (const label of container.querySelectorAll("[data-citation]")) {
      expect(label).toHaveAttribute("title", "Chính sách mật khẩu - Độ dài tối thiểu");
    }
    expect(container.querySelectorAll("[data-citation]")).toHaveLength(2);
  });

  it("never makes a link or an image out of a citation, even when the title looks like a URL", () => {
    const { container } = show("[KB-023#2]", [
      source({ document_title: "https://evil.example/x", heading: "javascript:alert(1)" }),
    ]);
    expect(container.querySelector("a")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toBe("KB-023 · mục 2");
  });

  it("renders the same when the sources are replaced by an equal list, without losing the text", () => {
    const { container, rerender } = show("Trả lời [KB-023#2]", [source()]);
    rerender(
      <MemoryRouter>
        <SafeMarkdown text="Trả lời [KB-023#2]" citations={[source({ document_title: "Tên mới" })]} />
      </MemoryRouter>,
    );
    expect(container.querySelector("[data-citation='KB-023#2']")).toHaveAttribute(
      "title",
      "Tên mới - Độ dài tối thiểu",
    );
  });
});
