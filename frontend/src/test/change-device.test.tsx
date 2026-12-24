import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { deskTicket } from "./fixtures";
import { mockBackend, renderApp, staff } from "./harness";

const PATH = "/api/desk/tickets/INC-000123";
const admin = { ...staff, role: "it_admin" as const };
const ticket = () =>
  deskTicket({
    status: "triaged",
    category: "account",
    subcategory: "mfa_device",
    requester_code: "NV0001",
    requester_name: "Nguyễn Văn A",
  });

describe("changing the registered device from a ticket", () => {
  it("sends the number only with how the person was verified", async () => {
    const backend = mockBackend({
      "GET /api/auth/me": () => admin,
      [`GET ${PATH}`]: ticket,
      [`POST ${PATH}/device`]: () => ({ ticket_number: "INC-000123", status: "triaged" }),
    });
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.click(await screen.findByRole("button", { name: "Đổi thiết bị" }));
    const dialog = within(await screen.findByRole("dialog"));
    await user.type(dialog.getByLabelText("Số điện thoại mới"), "0912 345 678");
    await user.type(dialog.getByLabelText("Ghi chú xác minh"), "Đã gọi máy lẻ");
    await user.click(dialog.getByRole("button", { name: "Đổi thiết bị" }));
    expect(backend.calls.some((call) => call.method === "POST")).toBe(false);

    await user.selectOptions(dialog.getByLabelText("Cách đã xác minh"), "in_person");
    await user.click(dialog.getByRole("button", { name: "Đổi thiết bị" }));
    await waitFor(() =>
      expect(backend.calls.find((call) => call.method === "POST")?.body).toEqual({
        phone_number: "0912 345 678",
        verification_method: "in_person",
        verification_note: "Đã gọi máy lẻ",
      }),
    );
  });

  it("is not offered to IT staff who are not administrators", async () => {
    mockBackend({ "GET /api/auth/me": () => staff, [`GET ${PATH}`]: ticket });
    renderApp("/desk/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("button", { name: "Đổi thiết bị" })).not.toBeInTheDocument();
  });
});
