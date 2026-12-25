import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import { conversation, conversationItem, messagePage } from "./fixtures";
import { employee, mockBackend, NEVER_ENDING, renderApp } from "./harness";

it("renames and pins a conversation from its menu, in the list and in the chat header", async () => {
  let item = conversationItem;
  mockBackend({
    "GET /api/auth/me": () => employee,
    "GET /api/conversations": () => [item],
    "GET /api/conversations/c1": () => conversation(),
    "GET /api/conversations/c1/messages": () => messagePage([]),
    "GET /api/conversations/c1/events": NEVER_ENDING,
    "POST /api/conversations/c1/title": ({ body }) => ((item = { ...item, ...(body as object) }), {}),
    "POST /api/conversations/c1/pin": ({ body }) => ((item = { ...item, ...(body as object) }), {}),
  });
  const user = userEvent.setup();
  renderApp("/chat/c1");

  await user.click(await screen.findByRole("button", { name: "Quy định mật khẩu?" }));
  await user.click(await screen.findByRole("menuitem", { name: "Đặt lại tên" }));
  await user.type(await screen.findByRole("textbox", { name: "Tên hội thoại" }), "Mật khẩu mới{Enter}");
  expect(await screen.findByRole("button", { name: "Mật khẩu mới" })).toBeInTheDocument();
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

  const list = screen.getByRole("navigation", { name: "Hội thoại của tôi" });
  await user.click(within(list).getByRole("button", { name: "Thao tác cho Mật khẩu mới" }));
  await user.click(await screen.findByRole("menuitem", { name: "Ghim" }));
  expect(await within(list).findByText("Đã ghim")).toBeInTheDocument();
});
