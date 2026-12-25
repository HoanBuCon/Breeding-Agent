import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { User } from "@/api/types";
import { FootNote } from "@/components/FootNote";
import { InlineError, Loading } from "@/components/States";
import { Button } from "@/components/ui/button";
import { FormField } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { roleLabel } from "@/lib/labels";
import { PASSWORD_FIELD_MAX_CHARS, USERNAME_MAX_CHARS } from "@/lib/limits";
import { phonePath, ROUTES } from "@/lib/routes";
import { cn } from "@/lib/utils";
import { ResetDemoButton } from "./ResetDemoButton";
import { useMe, useSignInMethod } from "./session";
import { useValidatedForm } from "./useValidatedForm";

/** The first sentence says who the account is; the rest explains the test scenario. */
export function splitPurpose(purpose: string): { headline: string; detail: string } {
  const end = purpose.search(/\.\s/);
  if (end === -1) return { headline: purpose, detail: "" };
  return { headline: purpose.slice(0, end + 1), detail: purpose.slice(end + 1).trim() };
}

/** The fixed codes a failed external sign-in comes back with; anything else in the address is ignored. */
const EXTERNAL_LOGIN_ERRORS: Record<string, string> = {
  expired: "Lần đăng nhập đã hết hạn. Hãy đăng nhập lại.",
  cancelled: "Chưa đăng nhập xong. Hãy đăng nhập lại.",
  failed: "Không đăng nhập được. Hãy thử lại.",
  unavailable: "Hệ thống tài khoản chưa trả lời. Hãy thử lại sau.",
  not_linked: "Tài khoản này chưa gắn được với nhân viên nào. Hãy liên hệ bộ phận IT.",
  disabled: "Tài khoản đã bị vô hiệu hóa.",
  locked: "Tài khoản đang bị khóa. Bạn có thể trò chuyện với IT để được mở khóa.",
  denied: "Không đăng nhập được lúc này.",
};

export function LoginPage() {
  const me = useMe();
  const signIn = useSignInMethod();
  const location = useLocation();
  const target = (location.state as { from?: string } | null)?.from ?? "/";
  if (me.isPending || signIn.isPending) return <Loading />;
  // Also the redirect that runs right after logging in, so it has to honour a forced change.
  if (me.data) return <Navigate to={me.data.must_change_password ? ROUTES.changePassword : target} replace />;
  return <LoginForm target={target} external={signIn.external} canResetDemo={signIn.canResetDemo} />;
}

function ExternalSignIn({ target }: { target: string }) {
  const [params] = useSearchParams();
  const code = params.get("login_error");
  const problem = code === null ? null : (EXTERNAL_LOGIN_ERRORS[code] ?? EXTERNAL_LOGIN_ERRORS.failed);
  return (
    <>
      {problem && (
        <p role="alert" className="text-sm text-destructive">
          {problem}
        </p>
      )}
      <Button asChild className="self-start">
        {/* A full page load: the server sends the browser on to the account system. */}
        <a href={`/api/auth/oidc/start?return_to=${encodeURIComponent(target)}`}>Đăng nhập bằng tài khoản công ty</a>
      </Button>
    </>
  );
}

interface LoginFormProps {
  target: string;
  external: boolean;
  canResetDemo: boolean;
}

function LoginForm({ target, external, canResetDemo }: LoginFormProps) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  const onLoggedIn = (user: User) => {
    queryClient.setQueryData(queryKeys.me, user);
    navigate(user.must_change_password ? ROUTES.changePassword : target, { replace: true });
  };

  const login = useMutation({
    mutationFn: () => api.login(username.trim(), password),
    onSuccess: onLoggedIn,
    onSettled: () => setPassword(""),
  });

  // 200 means demo mode; any other answer (404 outside demo) hides the quick login (FR-AUTH-04).
  const demo = useQuery({
    queryKey: queryKeys.demoAccounts,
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
      <section
        className={cn(
          "flex flex-col gap-3 px-(--page-gutter) py-4",
          demo.isSuccess ? "lg:w-96 lg:shrink-0 lg:border-r lg:border-border" : "mx-auto w-full max-w-sm",
        )}
      >
        <h1 className="text-lg font-semibold">Đăng nhập</h1>
        {external ? (
          <ExternalSignIn target={target} />
        ) : (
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
                  maxLength={USERNAME_MAX_CHARS}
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
                  maxLength={PASSWORD_FIELD_MAX_CHARS}
                />
              )}
            </FormField>
            <Button type="submit" loading={login.isPending}>
              Đăng nhập
            </Button>
          </form>
        )}
        <FootNote>
          Quên mật khẩu hoặc bị khóa?{" "}
          <Link to={ROUTES.chat} className="link">
            Chat với IT
          </Link>
        </FootNote>
      </section>

      {demo.isSuccess && (
        <section aria-labelledby="demo-heading" className="min-w-0 flex-1 border-t border-border lg:border-t-0">
          <div className="flex flex-wrap items-center justify-between gap-2 px-(--page-gutter) py-4">
            <h2 id="demo-heading" className="text-sm font-semibold">
              {external ? "Tài khoản mẫu" : "Đăng nhập nhanh bằng tài khoản mẫu"}
            </h2>
            {canResetDemo && <ResetDemoButton />}
          </div>
          <InlineError error={demoLogin.error} />
          <ul className="border-t border-border">
            {demo.data.map((account) => {
              const { headline, detail } = splitPurpose(account.purpose);
              return (
                <li
                  key={account.employee_code}
                  className="flex items-start justify-between gap-3 border-b border-border px-(--page-gutter) py-2"
                >
                  <div className="min-w-0 text-cell">
                    <p>
                      <span className="font-semibold">{account.full_name}</span>{" "}
                      <span className="text-muted-foreground">
                        <span className="tabular-nums">{account.employee_code}</span> · {roleLabel(account.role)}
                      </span>
                    </p>
                    <p>{headline}</p>
                    {detail && <p className="text-xs text-muted-foreground">{detail}</p>}
                  </div>
                  <div className="flex shrink-0 gap-4 max-sm:flex-col max-sm:items-end max-sm:gap-1">
                    {account.phone_token && (
                      <Button asChild size="row" variant="ghost">
                        <a
                          href={phonePath(account.phone_token)}
                          target="_blank"
                          rel="noreferrer"
                          aria-label={`Mở điện thoại của ${account.full_name}`}
                        >
                          Mở điện thoại
                        </a>
                      </Button>
                    )}
                    {!external && (
                      <Button
                        size="row"
                        variant="ghost"
                        disabled={demoLogin.isPending}
                        onClick={() => demoLogin.mutate(account.employee_code)}
                      >
                        Dùng <span className="max-sm:sr-only">tài khoản này</span>{" "}
                        <span className="sr-only">{account.full_name}</span>
                      </Button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
}
