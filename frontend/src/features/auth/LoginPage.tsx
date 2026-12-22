import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import type { User } from "@/api/types";
import { InlineError, Loading } from "@/components/States";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { roleLabel } from "@/lib/format";
import { cn } from "@/lib/utils";
import { CHANGE_PASSWORD_PATH, ME_KEY, useMe } from "./session";
import { useValidatedForm } from "./useValidatedForm";

/** The first sentence says who the account is; the rest explains the test scenario. */
export function splitPurpose(purpose: string): { headline: string; detail: string } {
  const end = purpose.search(/\.\s/);
  if (end === -1) return { headline: purpose, detail: "" };
  return { headline: purpose.slice(0, end + 1), detail: purpose.slice(end + 1).trim() };
}

export function LoginPage() {
  const me = useMe();
  const location = useLocation();
  const target = (location.state as { from?: string } | null)?.from ?? "/";
  if (me.isPending) return <Loading />;
  // Also the redirect that runs right after logging in, so it has to honour a forced change.
  if (me.data) return <Navigate to={me.data.must_change_password ? CHANGE_PASSWORD_PATH : target} replace />;
  return <LoginForm target={target} />;
}

function LoginForm({ target }: { target: string }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  const onLoggedIn = (user: User) => {
    queryClient.setQueryData(ME_KEY, user);
    navigate(user.must_change_password ? CHANGE_PASSWORD_PATH : target, { replace: true });
  };

  const login = useMutation({
    mutationFn: () => api.login(username.trim(), password),
    onSuccess: onLoggedIn,
    onSettled: () => setPassword(""),
  });

  // 200 means demo mode; any other answer (404 outside demo) hides the quick login (FR-AUTH-04).
  const demo = useQuery({
    queryKey: ["demo-accounts"],
    queryFn: api.demoAccounts,
    retry: false,
    staleTime: Infinity,
  });
  const demoLogin = useMutation({
    mutationFn: (employeeCode: string) => api.demoLogin(employeeCode),
    onSuccess: onLoggedIn,
  });

  const form = useValidatedForm<{ username: string; password: string }>({
    username: (v) => (v.username.trim() === "" ? "Hãy nhập tên đăng nhập." : null),
    password: (v) => (v.password === "" ? "Hãy nhập mật khẩu." : null),
  });
  const values = { username, password };

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (form.validateAll(values, event.currentTarget) && !login.isPending) login.mutate();
  };

  return (
    <div className="flex min-h-(--page-height) flex-col lg:flex-row">
      <section className={cn("flex flex-col gap-3 px-4 py-4 lg:px-8", demo.isSuccess ? "lg:w-96 lg:shrink-0 lg:border-r lg:border-border" : "mx-auto w-full max-w-sm")}>
        <h1 className="text-lg font-semibold">Đăng nhập</h1>
        <form onSubmit={submit} noValidate className="flex flex-col gap-3">
          <InlineError error={login.error} />
          <FormField label="Tên đăng nhập" error={form.errors.username}>
            {(control) => (
              <Input
                {...control}
                name="username"
                value={username}
                onChange={(e) => {
                  setUsername(e.target.value);
                  form.recheck("username", { ...values, username: e.target.value });
                }}
                onBlur={(e) => form.checkOnBlur(e, "username", values)}
                autoComplete="username"
                maxLength={100}
                autoFocus
              />
            )}
          </FormField>
          <FormField label="Mật khẩu" error={form.errors.password}>
            {(control) => (
              <Input
                {...control}
                name="password"
                type="password"
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  form.recheck("password", { ...values, password: e.target.value });
                }}
                onBlur={(e) => form.checkOnBlur(e, "password", values)}
                autoComplete="current-password"
                maxLength={200}
              />
            )}
          </FormField>
          <Button type="submit" loading={login.isPending}>
            Đăng nhập
          </Button>
        </form>
        <p className="text-cell text-muted-foreground">
          Quên mật khẩu hoặc bị khóa?{" "}
          <Link to="/chat" className="text-primary underline">
            Chat với IT
          </Link>
        </p>
      </section>

      {demo.isSuccess && (
        <section aria-labelledby="demo-heading" className="min-w-0 flex-1 border-t border-border lg:border-t-0">
          <h2 id="demo-heading" className="px-4 py-4 text-sm font-semibold">Đăng nhập nhanh bằng tài khoản mẫu</h2>
          <InlineError error={demoLogin.error} />
          <ul className="border-t border-border">
            {demo.data.map((account) => {
              const { headline, detail } = splitPurpose(account.purpose);
              return (
                <li key={account.employee_code} className="flex items-start justify-between gap-3 border-b border-border px-4 py-2">
                  <div className="min-w-0 text-cell">
                    <p>
                      <span className="font-semibold tabular-nums">{account.employee_code}</span>{" "}
                      <span className="text-muted-foreground">{roleLabel(account.role)}</span>
                    </p>
                    <p>{headline}</p>
                    {detail && <p className="text-xs text-muted-foreground">{detail}</p>}
                    {account.phone_token && (
                      <Link to={`/phone/${account.phone_token}`} className="text-primary underline" target="_blank">
                        Điện thoại mô phỏng
                      </Link>
                    )}
                  </div>
                  <Button size="sm" variant="outline" disabled={demoLogin.isPending} onClick={() => demoLogin.mutate(account.employee_code)}>
                    Dùng <span className="max-sm:sr-only">tài khoản này</span>{" "}
                    <span className="sr-only">{account.employee_code}</span>
                  </Button>
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
}
