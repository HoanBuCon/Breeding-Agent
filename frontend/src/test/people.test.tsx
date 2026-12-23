import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { apiError, employee, mockBackend, renderApp } from "./harness";

const hr = {
  ...employee,
  employee_code: "NV0301",
  full_name: "Chuyên viên Nhân sự",
  role: "hr",
  can_manage_people: true,
};
const alice = {
  employee_code: "NV0001",
  full_name: "Nguyễn Văn A",
  title: "Kế toán viên",
  department_code: "KT",
  department_name: "Kế toán",
  employment_status: "active",
  account_status: "active",
  has_device: true,
  actions: ["transfer", "offboard"],
};
const departments = [
  { code: "KT", name: "Kế toán" },
  { code: "NS", name: "Nhân sự" },
];
const access = {
  group_code: "GRP-RES-KD-BAOGIA",
  group_name: "Quyền Báo giá",
  resource_code: "KD-BAOGIA",
  resource_name: "Thư mục Báo giá",
  resource_type: "file_share",
  sensitivity: "normal",
  granted_via: "approval",
  granted_at: "2026-01-05T08:00:00Z",
  removable: true,
};
const defaultGroup = {
  ...access,
  group_code: "GRP-KT-ALL",
  group_name: "Toàn bộ Kế toán",
  resource_code: null,
  resource_name: null,
  resource_type: null,
  sensitivity: null,
  granted_via: "seed",
  removable: false,
};

beforeEach(() => window.localStorage.clear());

const posts = (calls: { method: string; path: string; body: unknown }[]) =>
  calls.filter((call) => call.method === "POST");

describe("navigation", () => {
  it("offers the people page only to HR and department heads", async () => {
    mockBackend({ "GET /api/auth/me": () => hr, "GET /api/people": () => ({ items: [], total: 0 }) });
    renderApp("/people");
    const nav = await screen.findByRole("navigation", { name: "Chính" });
    expect(await within(nav).findByRole("link", { name: "Nhân sự" })).toHaveAttribute("aria-current", "page");
  });

  it("does not offer it to anybody else, and the page says it is off limits", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/people": () => apiError(403, "people_managers_only", "Chỉ phòng Nhân sự."),
    });
    renderApp("/people");
    expect(await screen.findByText("Không có quyền truy cập")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Nhân sự" })).toBeNull();
  });
});

describe("people operations", () => {
  it("offboards only after the consequence was confirmed", async () => {
    let items = [alice];
    const { calls } = mockBackend({
      "GET /api/auth/me": () => hr,
      "GET /api/people": () => ({ items, total: items.length }),
      "POST /api/people/NV0001/offboard": () => {
        items = [];
        return { employee_code: "NV0001", ticket_number: "REQ-000007", removed_groups: [] };
      },
    });
    const user = userEvent.setup();
    renderApp("/people");

    await user.click(await screen.findByRole("button", { name: "Cho nghỉ việc NV0001" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("mọi quyền bị gỡ");
    expect(posts(calls)).toHaveLength(0);
    await user.click(within(dialog).getByRole("button", { name: "Cho nghỉ việc" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByRole("region", { name: "Thông báo" })).toHaveTextContent("REQ-000007");
    expect(await screen.findByText("Không có nhân viên nào bạn thao tác được.")).toBeInTheDocument();
  });

  it("asks for the department to move to, without offering the current one", async () => {
    const { calls } = mockBackend({
      "GET /api/auth/me": () => hr,
      "GET /api/people": () => ({ items: [alice], total: 1 }),
      "GET /api/people/departments": () => departments,
      "POST /api/people/NV0001/transfer": () => ({
        employee_code: "NV0001",
        ticket_number: "REQ-000008",
        from_department: "KT",
        to_department: "NS",
        removed_groups: [],
        added_groups: [],
      }),
    });
    const user = userEvent.setup();
    renderApp("/people");

    await user.click(await screen.findByRole("button", { name: "Chuyển phòng NV0001" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Chuyển phòng" }));
    const select = within(dialog).getByRole("combobox", { name: "Phòng chuyển đến" });
    expect(select).toHaveAttribute("aria-invalid", "true");
    expect(posts(calls)).toHaveLength(0);
    await waitFor(() => expect(within(select).queryByRole("option", { name: "Nhân sự" })).not.toBeNull());
    expect(within(select).queryByRole("option", { name: "Kế toán" })).toBeNull();
    await user.selectOptions(select, "NS");
    await user.click(within(dialog).getByRole("button", { name: "Chuyển phòng" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(posts(calls)[0]).toMatchObject({ path: "/api/people/NV0001/transfer", body: { department_code: "NS" } });
  });

  it("keeps the dialog open with the reason when the server refuses", async () => {
    mockBackend({
      "GET /api/auth/me": () => hr,
      "GET /api/people": () => ({
        items: [{ ...alice, actions: ["onboard"], employment_status: "pre_hire", has_device: false }],
        total: 1,
      }),
      "POST /api/people/NV0001/onboard": () => apiError(409, "no_registered_device", "Hồ sơ chưa có thiết bị."),
    });
    const user = userEvent.setup();
    renderApp("/people");

    await user.click(await screen.findByRole("button", { name: "Tiếp nhận NV0001" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("textbox", { name: "Số điện thoại nhận mật khẩu tạm" }), "0912345678");
    await user.click(within(dialog).getByRole("button", { name: "Tiếp nhận" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Hồ sơ chưa có thiết bị.");
  });
});

describe("onboarding", () => {
  const newHire = { ...alice, actions: ["onboard"], employment_status: "pre_hire", account_status: null };
  const done = { employee_code: "NV0001", ticket_number: "REQ-000010", added_groups: [], delivered_to: "phone" };

  async function openDialog(person: object) {
    const backend = mockBackend({
      "GET /api/auth/me": () => hr,
      "GET /api/people": () => ({ items: [person], total: 1 }),
      "POST /api/people/NV0001/onboard": () => done,
    });
    const user = userEvent.setup();
    renderApp("/people");
    await user.click(await screen.findByRole("button", { name: "Tiếp nhận NV0001" }));
    return { ...backend, user, dialog: await screen.findByRole("dialog") };
  }

  it("asks for a valid phone number when the profile has no device", async () => {
    const { calls, user, dialog } = await openDialog({ ...newHire, has_device: false });
    const confirm = within(dialog).getByRole("button", { name: "Tiếp nhận" });
    const phone = within(dialog).getByRole("textbox", { name: "Số điện thoại nhận mật khẩu tạm" });

    await user.click(confirm);
    expect(phone).toHaveAttribute("aria-invalid", "true");
    expect(phone).toHaveFocus();
    expect(dialog).toHaveTextContent("Hãy nhập số điện thoại.");
    await user.type(phone, "12345");
    await user.click(confirm);
    expect(dialog).toHaveTextContent("Số di động chưa đúng");
    expect(phone).toHaveFocus();
    expect(posts(calls)).toHaveLength(0);
    await user.clear(phone);
    await user.type(phone, "0912 345 678");
    await user.click(confirm);

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(posts(calls)[0]).toMatchObject({ body: { phone_number: "0912 345 678" } });
  });

  it("asks nothing when a device is already registered", async () => {
    const { calls, user, dialog } = await openDialog({ ...newHire, has_device: true });

    expect(within(dialog).queryByRole("textbox")).toBeNull();
    await user.click(within(dialog).getByRole("button", { name: "Tiếp nhận" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(posts(calls)[0]?.body).toBeUndefined();
  });
});

describe("my access", () => {
  it("is reached from the account menu", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/access/mine": () => [],
      "GET /api/tickets": () => ({ items: [], total: 0 }),
    });
    const user = userEvent.setup();
    renderApp("/tickets");

    await user.click(await screen.findByRole("button", { name: `Tài khoản ${employee.full_name}` }));
    await user.click(await screen.findByRole("menuitem", { name: "Quyền của tôi" }));

    expect(await screen.findByRole("heading", { name: "Quyền của tôi" })).toBeInTheDocument();
  });

  it("gives up one resource after confirmation and leaves default groups alone", async () => {
    let mine = [access, defaultGroup];
    const { calls } = mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/access/mine": () => mine,
      "POST /api/access/KD-BAOGIA/revoke": () => {
        mine = [defaultGroup];
        return { resource_code: "KD-BAOGIA", ticket_number: "REQ-000009" };
      },
    });
    const user = userEvent.setup();
    renderApp("/access");

    const revoke = await screen.findByRole("button", { name: "Gỡ quyền KD-BAOGIA" });
    expect(screen.getAllByRole("button", { name: /Gỡ quyền/ })).toHaveLength(1);
    await user.click(revoke);
    const dialog = await screen.findByRole("dialog");
    expect(posts(calls)).toHaveLength(0);
    await user.click(within(dialog).getByRole("button", { name: "Gỡ quyền" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() => expect(screen.queryByRole("button", { name: "Gỡ quyền KD-BAOGIA" })).toBeNull());
    expect(screen.getByRole("region", { name: "Thông báo" })).toHaveTextContent("REQ-000009");
    expect(screen.getByText("Mặc định")).toBeInTheDocument();
  });

  it.each([
    ["pending", null, "chưa gỡ xong"],
    ["failed", "REQ-000010", "Chưa gỡ được quyền Thư mục Báo giá. Bộ phận IT đã nhận ticket REQ-000010."],
  ])("does not say a %s removal is done", async (status, ticket, message) => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/access/mine": () => [access],
      "POST /api/access/KD-BAOGIA/revoke": () => ({ status, resource_code: "KD-BAOGIA", ticket_number: ticket }),
    });
    const user = userEvent.setup();
    renderApp("/access");

    await user.click(await screen.findByRole("button", { name: "Gỡ quyền KD-BAOGIA" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Gỡ quyền" }));

    await waitFor(() => expect(screen.getByRole("region", { name: "Thông báo" })).toHaveTextContent(message));
    expect(screen.getByRole("region", { name: "Thông báo" })).not.toHaveTextContent("Đã gỡ quyền");
  });

  it("offers no second removal while one is waiting", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/access/mine": () => [{ ...access, removal_pending: true }],
    });
    renderApp("/access");

    expect(await screen.findByText("Đang gỡ")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Gỡ quyền/ })).toBeNull();
  });
});
