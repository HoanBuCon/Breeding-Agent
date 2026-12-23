import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { deskTicket, myTicket } from "./fixtures";
import { employee, mockBackend, renderApp, staff } from "./harness";

beforeEach(() => window.localStorage.clear());

const NUMBER = deskTicket().number;
const desk = (ticket: object) => ({
  "GET /api/auth/me": () => staff,
  [`GET /api/desk/tickets/${NUMBER}`]: () => ticket,
  "GET /api/desk/staff": () => [],
});

describe("handing a ticket to another group", () => {
  it("needs a reason and then sends the group with it", async () => {
    const path = `POST /api/desk/tickets/${NUMBER}/group`;
    const { calls } = mockBackend({
      ...desk(deskTicket()),
      [path]: () => ({ ticket_number: NUMBER, status: "triaged", priority: "P3", assigned_group: "L2_NETWORK" }),
    });
    const user = userEvent.setup();
    renderApp(`/desk/${NUMBER}`);
    await user.selectOptions(await screen.findByRole("combobox", { name: "Nhóm mới" }), "L2_NETWORK");
    await user.click(screen.getByRole("button", { name: "Chuyển nhóm" }));
    expect(screen.getByRole("textbox", { name: "Lý do chuyển nhóm" })).toHaveFocus();
    expect(calls.filter((call) => call.method === "POST")).toHaveLength(0);

    await user.type(screen.getByRole("textbox", { name: "Lý do chuyển nhóm" }), "Lỗi mạng");
    await user.click(screen.getByRole("button", { name: "Chuyển nhóm" }));

    await waitFor(() =>
      expect(calls.find((call) => call.method === "POST")).toMatchObject({
        body: { group: "L2_NETWORK", reason: "Lỗi mạng" },
      }),
    );
  });
});

describe("duplicate tickets", () => {
  it("sends the parent number only after IT confirms", async () => {
    const link = `POST /api/desk/tickets/${NUMBER}/duplicate`;
    const { calls } = mockBackend({
      ...desk(deskTicket()),
      [link]: () => ({ ticket_number: NUMBER, status: "cancelled", priority: "P3", assigned_group: "L1" }),
    });
    const user = userEvent.setup();
    renderApp(`/desk/${NUMBER}`);
    await user.type(await screen.findByRole("textbox", { name: "Số ticket gốc" }), " tk-000009 ");
    await user.click(screen.getByRole("button", { name: "Đánh dấu trùng" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("không mở lại được");
    expect(calls.filter((call) => call.method === "POST")).toHaveLength(0);

    await user.click(within(dialog).getByRole("button", { name: "Đóng vì trùng" }));

    await waitFor(() =>
      expect(calls.find((call) => call.method === "POST")).toMatchObject({ body: { parent_number: "TK-000009" } }),
    );
  });

  it("shows the parent its duplicates and offers no way to make it one", async () => {
    mockBackend(desk(deskTicket({ duplicate_numbers: ["TK-000008"] })));
    renderApp(`/desk/${NUMBER}`);
    expect(await screen.findByRole("link", { name: "TK-000008" })).toHaveAttribute("href", "/desk/TK-000008");
    expect(screen.queryByRole("textbox", { name: "Số ticket gốc" })).toBeNull();
  });

  it("links a duplicate to its parent on the desk and for the owner of both", async () => {
    mockBackend(desk(deskTicket({ status: "cancelled", next_statuses: [], parent_number: "TK-000009" })));
    const first = renderApp(`/desk/${NUMBER}`);
    expect(await screen.findByRole("link", { name: "TK-000009" })).toHaveAttribute("href", "/desk/TK-000009");
    first.unmount();

    mockBackend({
      "GET /api/auth/me": () => employee,
      [`GET /api/tickets/${NUMBER}`]: () => myTicket({ status: "cancelled", duplicate_of: "TK-000009" }),
    });
    renderApp(`/tickets/${NUMBER}`);
    expect(await screen.findByRole("link", { name: "TK-000009" })).toHaveAttribute("href", "/tickets/TK-000009");
  });
});
