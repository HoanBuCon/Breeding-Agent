import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import { ApiError } from "@/api/client";
import { queryKeys } from "@/api/queryKeys";
import { PageHeader, PageShell } from "@/components/PageShell";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { PASSWORD_FIELD_MAX_CHARS } from "@/lib/limits";
import { ROUTES } from "@/lib/routes";
import { WEAK_PASSWORD_CODE, WRONG_CURRENT_PASSWORD_CODE, confirmProblem, newPasswordProblem } from "./passwordRules";
import { useMe, useSignInMethod } from "./session";
import { focusField, useValidatedForm } from "./useValidatedForm";

interface Values {
  current: string;
  next: string;
  confirm: string;
}

/** The server refusals that belong to one field; the rest show at the top of the form. */
function serverFieldOf(error: unknown): "current" | "next" | null {
  if (!(error instanceof ApiError)) return null;
  if (error.code === WRONG_CURRENT_PASSWORD_CODE) return "current";
  return error.code === WEAK_PASSWORD_CODE ? "next" : null;
}

export function ChangePasswordPage() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const toast = useToast();
  const me = useMe();
  const { external } = useSignInMethod();
  const formRef = useRef<HTMLFormElement>(null);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const values: Values = { current, next, confirm };

  const form = useValidatedForm<Values>({
    current: (v) => (v.current === "" ? "Hãy nhập mật khẩu hiện tại." : null),
    next: (v) => newPasswordProblem(v.next, v.current),
    confirm: (v) => confirmProblem(v.next, v.confirm),
  });

  const change = useMutation({
    mutationFn: () => api.changePassword(current, next),
    onSuccess: (user) => {
      queryClient.setQueryData(queryKeys.me, user);
      toast.show({ message: "Đã đổi mật khẩu." });
      navigate("/", { replace: true });
    },
    onError: (error) => {
      const field = serverFieldOf(error);
      if (field === "current") setCurrent("");
      if (field && formRef.current) focusField(formRef.current, field);
    },
  });
  const serverField = serverFieldOf(change.error);
  const serverMessage = change.error instanceof ApiError ? change.error.message : null;
  const fieldError = (field: "current" | "next") =>
    form.errors[field] ?? (serverField === field ? serverMessage : null);

  const edit = (field: keyof Values, value: string, set: (value: string) => void) => {
    set(value);
    if (change.error) change.reset();
    const updated = { ...values, [field]: value };
    form.recheck(field, updated);
    if (field === "next") form.recheck("confirm", updated);
  };

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (form.validateAll(values, event.currentTarget) && !change.isPending) change.mutate();
  };

  if (external) return <Navigate to={ROUTES.home} replace />;

  return (
    <PageShell>
      <PageHeader title="Đổi mật khẩu" />
      <div className="max-w-sm px-(--page-gutter) pb-4">
        {me.data?.must_change_password && (
          <p role="status" className="mb-3 rounded-md bg-warning-subtle px-3 py-2 text-warning">
            Bạn đang dùng mật khẩu tạm. Hãy đặt mật khẩu mới trước khi tiếp tục.
          </p>
        )}
        <form ref={formRef} onSubmit={submit} noValidate className="flex flex-col gap-3">
          {!serverField && <InlineError error={change.error} />}
          <FormField label="Mật khẩu hiện tại" error={fieldError("current")}>
            {(control) => (
              <Input
                {...control}
                name="current"
                type="password"
                value={current}
                onChange={(e) => edit("current", e.target.value, setCurrent)}
                onBlur={(e) => form.checkOnBlur(e, "current", values)}
                autoComplete="current-password"
                maxLength={PASSWORD_FIELD_MAX_CHARS}
              />
            )}
          </FormField>
          <FormField label="Mật khẩu mới" error={fieldError("next")}>
            {(control) => (
              <Input
                {...control}
                name="next"
                type="password"
                value={next}
                onChange={(e) => edit("next", e.target.value, setNext)}
                onBlur={(e) => form.checkOnBlur(e, "next", values)}
                autoComplete="new-password"
                maxLength={PASSWORD_FIELD_MAX_CHARS}
              />
            )}
          </FormField>
          <FormField label="Nhập lại mật khẩu mới" error={form.errors.confirm}>
            {(control) => (
              <Input
                {...control}
                name="confirm"
                type="password"
                value={confirm}
                onChange={(e) => edit("confirm", e.target.value, setConfirm)}
                onBlur={(e) => form.checkOnBlur(e, "confirm", values)}
                autoComplete="new-password"
                maxLength={PASSWORD_FIELD_MAX_CHARS}
              />
            )}
          </FormField>
          <Button type="submit" className="self-start" loading={change.isPending}>
            Đổi mật khẩu
          </Button>
        </form>
      </div>
    </PageShell>
  );
}
