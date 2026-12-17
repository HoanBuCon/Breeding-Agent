import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import type { User } from "@/api/types";
import { InlineError, Loading } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ME_KEY, useMe } from "./session";

export function LoginPage() {
  const me = useMe();
  const location = useLocation();
  const target = (location.state as { from?: string } | null)?.from ?? "/chat";
  if (me.isPending) return <Loading />;
  if (me.data) return <Navigate to={target} replace />;
  return <LoginForm target={target} />;
}

function LoginForm({ target }: { target: string }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  const onLoggedIn = (user: User) => {
    queryClient.setQueryData(ME_KEY, user);
    navigate(user.must_change_password ? "/change-password" : target, { replace: true });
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

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (username.trim() && password) login.mutate();
  };

  return (
    <main className="mx-auto grid max-w-4xl gap-6 p-6 md:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Đăng nhập cổng IT Helpdesk</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={submit} className="space-y-3">
            <label className="block text-sm">
              Tên đăng nhập
              <Input
                className="mt-1"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                autoComplete="username"
                autoFocus
              />
            </label>
            <label className="block text-sm">
              Mật khẩu
              <Input
                className="mt-1"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
              />
            </label>
            <InlineError error={login.error} />
            <Button type="submit" className="w-full" disabled={login.isPending}>
              {login.isPending ? "Đang đăng nhập..." : "Đăng nhập"}
            </Button>
          </form>
          <p className="mt-4 text-sm text-muted-foreground">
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
          <CardContent className="space-y-2">
            <InlineError error={demoLogin.error} />
            <ul className="space-y-2">
              {demo.data.map((account) => (
                <li
                  key={account.employee_code}
                  className="flex items-start justify-between gap-3 rounded-md border border-border p-3"
                >
                  <div className="text-sm">
                    <p className="font-medium">
                      {account.employee_code} <span className="text-muted-foreground">({account.role})</span>
                    </p>
                    <p className="text-muted-foreground">{account.purpose}</p>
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
                    Đăng nhập
                  </Button>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
    </main>
  );
}
