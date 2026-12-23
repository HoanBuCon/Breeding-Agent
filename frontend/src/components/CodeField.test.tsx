import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef } from "react";
import { describe, expect, it, vi } from "vitest";
import { CodeField } from "./CodeField";
import { PersonSearch } from "./PersonSearch";

describe("CodeField", () => {
  function setup(value = "") {
    const onCommit = vi.fn();
    const inputRef = createRef<HTMLInputElement>();
    render(
      <CodeField label="Mã ticket" value={value} placeholder="INC-000123" inputRef={inputRef} onCommit={onCommit} />,
    );
    return { onCommit, inputRef, field: screen.getByLabelText("Mã ticket"), user: userEvent.setup() };
  }

  it("applies the trimmed code on Enter, not on every key", async () => {
    const { onCommit, inputRef, field, user } = setup();
    expect(inputRef.current).toBe(field);
    await user.type(field, " INC-000123 ");
    expect(onCommit).not.toHaveBeenCalled();
    await user.keyboard("{Enter}");
    expect(onCommit.mock.calls).toEqual([["INC-000123"]]);
  });

  it("does not apply a text the server would refuse, and says which characters it takes", async () => {
    const { onCommit, field, user } = setup();
    await user.type(field, "INC 123{Enter}");
    await user.tab();
    expect(onCommit).not.toHaveBeenCalled();
    expect(field).toHaveAccessibleDescription(/Chỉ gồm chữ, số/);
  });

  it("does nothing when the code did not change", async () => {
    const { onCommit, field, user } = setup("NV0001");
    await user.click(field);
    await user.tab();
    expect(onCommit).not.toHaveBeenCalled();
  });
});

describe("PersonSearch", () => {
  it("takes no more characters than the server accepts", () => {
    render(<PersonSearch inputRef={createRef()} value="" onChange={vi.fn()} />);
    expect(screen.getByRole("searchbox", { name: "Tìm" })).toHaveAttribute("maxlength", "100");
  });
});
