import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FormField } from "./form-field";
import { Input } from "./input";

const field = (props: { help?: string; error?: string | null }) =>
  render(
    <FormField label="Ghi chú" {...props}>
      {(control) => <Input {...control} />}
    </FormField>,
  );

describe("FormField", () => {
  it("joins nothing to a field that has neither help nor error", () => {
    field({});
    const input = screen.getByLabelText("Ghi chú");
    expect(input).not.toHaveAttribute("aria-describedby");
    expect(input).not.toHaveAttribute("aria-invalid");
  });

  it("describes the field by its help, which is not an alert", () => {
    field({ help: "Người yêu cầu sẽ đọc được." });
    expect(screen.getByLabelText("Ghi chú")).toHaveAccessibleDescription("Người yêu cầu sẽ đọc được.");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("describes the field by its error and marks it invalid", () => {
    field({ error: "Hãy nhập ghi chú." });
    const input = screen.getByLabelText("Ghi chú");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAccessibleDescription("Hãy nhập ghi chú.");
  });

  it("reads the help first and the error after it, and announces only the error", () => {
    field({ help: "Người yêu cầu sẽ đọc được.", error: "Hãy nhập ghi chú." });
    expect(screen.getByLabelText("Ghi chú")).toHaveAccessibleDescription(
      "Người yêu cầu sẽ đọc được. Hãy nhập ghi chú.",
    );
    expect(screen.getAllByRole("alert")).toHaveLength(1);
    expect(screen.getByRole("alert")).toHaveTextContent("Hãy nhập ghi chú.");
  });

  it("puts the help under the label and above the control", () => {
    field({ help: "Trợ giúp." });
    const label = screen.getByText("Ghi chú");
    const help = screen.getByText("Trợ giúp.");
    const input = screen.getByLabelText("Ghi chú");
    expect(label.compareDocumentPosition(help) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(help.compareDocumentPosition(input) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});
