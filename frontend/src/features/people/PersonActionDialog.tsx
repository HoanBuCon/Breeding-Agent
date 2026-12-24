import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { Offboarded, Onboarded, Person, PersonActionName, Transferred } from "@/api/types";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { InlineError } from "@/components/States";
import { FormField } from "@/components/ui/form-field";
import { Input, Select } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { PHONE_MAX_CHARS } from "@/lib/limits";

export const ACTION_LABEL: Record<PersonActionName, string> = {
  onboard: "Tiếp nhận",
  transfer: "Chuyển phòng",
  offboard: "Cho nghỉ việc",
};

const DEPARTMENT_REQUIRED = "Hãy chọn phòng chuyển đến.";
const PHONE_REQUIRED = "Hãy nhập số điện thoại.";
const PHONE_INVALID = "Số di động chưa đúng, ví dụ 0912 345 678.";
// The server checks the same pattern; 000 is the unassigned range the demo data uses.
const MOBILE = /^(?:\+84|0)(?:[35789]\d{8}|000\d{7})$/;

function phoneProblem(value: string): string | null {
  const typed = value.replaceAll(" ", "");
  if (typed === "") return PHONE_REQUIRED;
  return MOBILE.test(typed) ? null : PHONE_INVALID;
}

function consequence(action: PersonActionName, person: Person): string {
  if (action === "onboard") {
    const send =
      "Tài khoản được kích hoạt, vào nhóm mặc định của phòng, và mật khẩu tạm được gửi tới thiết bị đã đăng ký.";
    return person.has_device
      ? send
      : "Tài khoản được kích hoạt và vào nhóm mặc định của phòng. Hồ sơ chưa có thiết bị: số bạn nhập được đăng ký làm thiết bị nhận mật khẩu tạm.";
  }
  if (action === "transfer") {
    return `Gỡ mọi quyền thuộc ${person.department_name} (kể cả thư mục của phòng) và thêm nhóm mặc định của phòng mới. Quyền toàn công ty được giữ.`;
  }
  return "Tài khoản bị vô hiệu hóa, mọi quyền bị gỡ và các phiên đăng nhập đang mở bị đóng. Không hoàn tác được trên cổng.";
}

type Outcome = Onboarded | Transferred | Offboarded;

/** Only a confirmed change may say it is done. */
function unfinishedMessage(action: PersonActionName, done: Outcome): string | null {
  const what = `${ACTION_LABEL[action].toLowerCase()} ${done.employee_code}`;
  switch (done.status) {
    case "pending":
      return `Đã ghi nhận yêu cầu ${what}, chưa làm xong. Hệ thống sẽ tự làm tiếp.`;
    case "failed":
      return `Chưa ${what} được. Bộ phận IT đã nhận ticket ${done.ticket_number}.`;
    case "manual":
      return `Chưa ${what}: tài khoản đặc quyền, bộ phận IT phải làm tay theo ticket ${done.ticket_number}.`;
    default:
      return null;
  }
}

interface PersonActionDialogProps {
  action: PersonActionName;
  person: Person;
  onClose: () => void;
}

export function PersonActionDialog({ action, person, onClose }: PersonActionDialogProps) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [department, setDepartment] = useState("");
  const [departmentError, setDepartmentError] = useState<string | null>(null);
  const field = useRef<HTMLSelectElement>(null);
  const [phone, setPhone] = useState("");
  const [phoneError, setPhoneError] = useState<string | null>(null);
  const phoneField = useRef<HTMLInputElement>(null);
  const needsPhone = action === "onboard" && !person.has_device;
  const departments = useQuery({
    queryKey: queryKeys.departments,
    queryFn: api.peopleDepartments,
    enabled: action === "transfer",
  });
  const operation = useMutation({
    mutationFn: async () => {
      const code = person.employee_code;
      if (action === "onboard") {
        const done = await api.onboard(code, needsPhone ? phone.trim() : undefined);
        return (
          unfinishedMessage(action, done) ??
          `Đã tiếp nhận ${code}, mật khẩu tạm đã gửi tới thiết bị đã đăng ký. Ticket ${done.ticket_number}.`
        );
      }
      if (action === "transfer") {
        const done = await api.transfer(code, department);
        return unfinishedMessage(action, done) ?? `Đã chuyển ${code} sang phòng mới. Ticket ${done.ticket_number}.`;
      }
      const done = await api.offboard(code);
      return (
        unfinishedMessage(action, done) ?? `Đã cho ${code} nghỉ việc và gỡ mọi quyền. Ticket ${done.ticket_number}.`
      );
    },
    onSuccess: (message) => {
      toast.show({ message });
      onClose();
    },
    // Also after a refusal: someone else may have acted first, and the list must say so.
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.people }),
  });

  const confirm = () => {
    if (action === "transfer" && department === "") {
      setDepartmentError(DEPARTMENT_REQUIRED);
      field.current?.focus();
      return;
    }
    const problem = needsPhone ? phoneProblem(phone) : null;
    if (problem) {
      setPhoneError(problem);
      phoneField.current?.focus();
      return;
    }
    operation.mutate();
  };

  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`${ACTION_LABEL[action]} ${person.employee_code}?`}
      description={`${person.full_name}, ${person.department_name}. ${consequence(action, person)}`}
      confirmLabel={ACTION_LABEL[action]}
      tone={action === "offboard" ? "destructive" : "primary"}
      pending={operation.isPending}
      onConfirm={confirm}
    >
      <InlineError error={operation.error ?? departments.error} />
      {needsPhone && (
        <FormField label="Số điện thoại nhận mật khẩu tạm" error={phoneError}>
          {(control) => (
            <Input
              {...control}
              ref={phoneField}
              type="tel"
              inputMode="tel"
              autoComplete="off"
              maxLength={PHONE_MAX_CHARS}
              value={phone}
              onChange={(event) => {
                setPhone(event.target.value);
                setPhoneError(null);
              }}
            />
          )}
        </FormField>
      )}
      {action === "transfer" && (
        <FormField label="Phòng chuyển đến" error={departmentError}>
          {(control) => (
            <Select
              {...control}
              ref={field}
              value={department}
              onChange={(event) => {
                setDepartment(event.target.value);
                setDepartmentError(null);
              }}
            >
              <option value="">Chọn phòng</option>
              {departments.data
                ?.filter((item) => item.code !== person.department_code)
                .map((item) => (
                  <option key={item.code} value={item.code}>
                    {item.name}
                  </option>
                ))}
            </Select>
          )}
        </FormField>
      )}
    </ConfirmDialog>
  );
}
