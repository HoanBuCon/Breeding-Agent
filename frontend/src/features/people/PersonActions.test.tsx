import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Person, PersonActionName } from "@/api/types";
import { TooltipProvider } from "@/components/ui/tooltip";
import { PersonActions } from "./PeoplePage";

function show(actions: PersonActionName[]) {
  const person: Person = {
    employee_code: "NV0007",
    full_name: "Người Thử",
    title: "Chuyên viên",
    department_code: "KD",
    department_name: "Kinh doanh",
    employment_status: "active",
    account_status: "active",
    has_device: true,
    actions,
  };
  const onChoose = vi.fn();
  render(<PersonActions person={person} onChoose={onChoose} />, { wrapper: TooltipProvider });
  return { person, onChoose };
}

describe("actions of a person in a row", () => {
  it("gathers three or more into a menu", async () => {
    const user = userEvent.setup();
    const { person, onChoose } = show(["onboard", "transfer", "offboard"]);
    expect(screen.getAllByRole("button")).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "Thao tác cho NV0007" }));
    const entries = await screen.findAllByRole("menuitem");
    expect(entries).toHaveLength(3);
    await user.click(entries[2]!);
    expect(onChoose).toHaveBeenCalledWith({ action: "offboard", person });
  });
});
