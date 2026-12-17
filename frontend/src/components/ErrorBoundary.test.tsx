import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErrorBoundary } from "./ErrorBoundary";

afterEach(() => vi.restoreAllMocks());

function Fragile({ fail }: { fail: boolean }) {
  if (fail) throw new Error("boom");
  return <p>Nội dung bình thường</p>;
}

describe("ErrorBoundary", () => {
  it("shows the children while nothing fails", () => {
    render(
      <ErrorBoundary>
        <Fragile fail={false} />
      </ErrorBoundary>,
    );
    expect(screen.getByText("Nội dung bình thường")).toBeInTheDocument();
  });

  it("replaces a crashed page with an error block and recovers on retry", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    function Harness() {
      const [fail, setFail] = useState(true);
      return (
        <>
          <button onClick={() => setFail(false)}>Sửa lỗi</button>
          <ErrorBoundary>
            <Fragile fail={fail} />
          </ErrorBoundary>
        </>
      );
    }
    const user = userEvent.setup();
    render(<Harness />);
    expect(screen.getByRole("alert")).toHaveTextContent("Đã xảy ra lỗi");
    await user.click(screen.getByRole("button", { name: "Sửa lỗi" }));
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(screen.getByText("Nội dung bình thường")).toBeInTheDocument();
  });
});
