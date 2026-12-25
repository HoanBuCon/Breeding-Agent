import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { DemoCompany, DemoDocument, DemoPerson, DemoResource } from "@/api/types";
import { labelFrom, roleLabel, type LabelTable } from "@/lib/labels";
import { foldText } from "@/lib/search";

export const DEMO_ONLY_HINT = "Trang này chỉ có ở chế độ demo, hoặc mã trong địa chỉ không đúng.";

export function useCompany<Selected = DemoCompany>(select?: (company: DemoCompany) => Selected) {
  return useQuery({ queryKey: queryKeys.demoCompany, queryFn: api.demoCompany, retry: false, select });
}

export function useDocuments<Selected = DemoDocument[]>(select?: (documents: DemoDocument[]) => Selected) {
  return useQuery({ queryKey: queryKeys.demoDocuments, queryFn: api.demoDocuments, retry: false, select });
}

/** Both lists come whole, so their pages are cut here. */
export function pageOf<Item>(items: Item[], { offset, pageSize }: { offset: number; pageSize: number }) {
  return { items: items.slice(offset, offset + pageSize), total: items.length };
}

export const matches = (q: string, ...texts: string[]) => foldText(texts.join(" ")).includes(foldText(q.trim()));

export const matchesPerson = (q: string, person: DemoPerson) => matches(q, person.employee_code, person.full_name);

export const departmentName = (company: DemoCompany, code: string | null) =>
  company.departments.find((department) => department.code === code)?.name ?? "Toàn công ty";

export const personName = (company: DemoCompany, code: string | null) =>
  company.people.find((person) => person.employee_code === code)?.full_name ?? "Không có";

export const resourceOf = (company: DemoCompany, code: string | null) =>
  company.resources.find((resource) => resource.code === code);

const ACCOUNT_LABEL: LabelTable = {
  not_provisioned: "Chưa cấp",
  active: "Hoạt động",
  locked: "Bị khóa",
  disabled: "Đã vô hiệu",
};

export function accountText(person: DemoPerson): string {
  if (person.lock_reason === "security_hold") return "Bị giữ vì bảo mật";
  if (person.lock_reason === "failed_logins") return "Bị khóa do nhập sai mật khẩu";
  return labelFrom(ACCOUNT_LABEL, person.account_status, "Chưa cấp");
}

export const SENSITIVITY_LABEL: LabelTable = { normal: "Thường", sensitive: "Nhạy cảm" };

/** BR-07. */
export function grantRule(resource: DemoResource): string {
  if (resource.type === "shared_mailbox" || resource.sensitivity === "sensitive") return "Luôn cần chủ sở hữu duyệt";
  return resource.department_code ? "Cùng phòng cấp ngay, khác phòng cần duyệt" : "Cấp ngay cho mọi nhân viên";
}

export const KIND_LABEL: LabelTable = {
  troubleshooting: "Khắc phục sự cố",
  howto: "Hướng dẫn",
  policy: "Chính sách",
  regulation: "Quy chế",
  procedure: "Quy trình",
  handbook: "Sổ tay",
};

export const VISIBILITY_LABEL: Record<DemoDocument["visibility"], string> = {
  public: "Mọi người",
  internal: "Đã đăng nhập",
  restricted: "Hạn chế",
};

export function readersText(document: DemoDocument, company: DemoCompany | undefined): string {
  if (document.visibility !== "restricted") return VISIBILITY_LABEL[document.visibility];
  return document.audience
    .map(({ type, value }) =>
      type === "role" ? roleLabel(value) : company ? departmentName(company, value) : `Phòng ${value}`,
    )
    .join(", ");
}

/** BR-19, for someone who is signed in. */
export const canRead = (person: DemoPerson, document: DemoDocument) =>
  document.visibility !== "restricted" ||
  document.audience.some(({ type, value }) => value === (type === "role" ? person.role : person.department_code));
