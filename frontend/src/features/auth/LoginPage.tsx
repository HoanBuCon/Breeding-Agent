import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import type { User } from "@/api/types";
import { InlineError, Loading } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
  const target = (location.state as { from?: string } | null)?.from ?? "/chat";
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
    <div
      className={cn(
        "mx-auto grid grid-cols-1 items-start gap-6 p-4",
        demo.isSuccess ? "max-w-5xl lg:grid-cols-[minmax(0,24rem)_minmax(0,1fr)]" : "max-w-md",
      )}
    >
      <Card>
        <CardHeader>
          <CardTitle as="h1">Đăng nhập</CardTitle>
        </CardHeader>
        <CardContent>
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
            <Button type="submit" className="w-full" loading={login.isPending}>
              Đăng nhập
            </Button>
          </form>
          <p className="mt-4 text-muted-foreground">
            Quên mật khẩu hoặc bị khóa?{" "}
            <Link to="/chat" className="text-primary underline">
              Chat với IT
            </Link>
          </p>
        </CardContent>
      </Card>

      {demo.isSuccess && (
        <Card>
          <CardHeader>
            <CardTitle>Chế độ demo: đăng nhập nhanh theo vai trò</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            <InlineError error={demoLogin.error} />
            <ul className="flex flex-col gap-3">
              {demo.data.map((account) => {
                const { headline, detail } = splitPurpose(account.purpose);
                return (
                  <li
                    key={account.employee_code}
                    className="flex flex-col items-start justify-between gap-3 rounded-md border border-border p-3 sm:flex-row"
                  >
                    <div className="flex min-w-0 flex-col gap-1">
                      <p className="font-semibold">
                        <span className="tabular-nums">{account.employee_code}</span>{" "}
                        <span className="font-normal text-muted-foreground">{roleLabel(account.role)}</span>
                      </p>
                      <p className="font-medium">{headline}</p>
                      {detail && <p className="text-xs text-muted-foreground">{detail}</p>}
                      {account.phone_token && (
                        <Link to={`/phone/${account.phone_token}`} className="text-primary underline" target="_blank">
                          Điện thoại mô phỏng
                        </Link>
                      )}
                    </div>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={demoLogin.isPending}
                      onClick={() => demoLogin.mutate(account.employee_code)}
                    >
                      Dùng tài khoản này{" "}
                      <span className="sr-only">{account.employee_code}</span>
                    </Button>
                  </li>
                );
              })}
            </ul>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
