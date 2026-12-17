import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ME_KEY, useMe } from "./session";

export function ChangePasswordPage() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const me = useMe();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const mismatch = confirm !== "" && next !== confirm;

  const change = useMutation({
    mutationFn: () => api.changePassword(current, next),
    onSuccess: (user) => {
      queryClient.setQueryData(ME_KEY, user);
      navigate("/chat", { replace: true });
    },
    onSettled: () => {
      setCurrent("");
      setNext("");
      setConfirm("");
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (current && next && !mismatch) change.mutate();
  };

  return (
    <main className="mx-auto max-w-md p-6">
      <Card>
        <CardHeader>
          <CardTitle>Đổi mật khẩu</CardTitle>
        </CardHeader>
        <CardContent>
          {me.data?.must_change_password && (
            <p role="status" className="mb-3 rounded-md bg-amber-50 p-3 text-sm text-amber-900">
              Bạn đang dùng mật khẩu tạm. Hãy đặt mật khẩu mới trước khi tiếp tục.
            </p>
          )}
          <form onSubmit={submit} className="space-y-3">
            <label className="block text-sm">
              Mật khẩu hiện tại
              <Input className="mt-1" type="password" value={current} onChange={(e) => setCurrent(e.target.value)} autoComplete="current-password" />
            </label>
            <label className="block text-sm">
              Mật khẩu mới
              <Input className="mt-1" type="password" value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" />
            </label>
            <label className="block text-sm">
              Nhập lại mật khẩu mới
              <Input className="mt-1" type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" />
            </label>
            {mismatch && <p role="alert" className="text-sm text-destructive">Hai mật khẩu mới chưa khớp.</p>}
            <InlineError error={change.error} />
            <Button type="submit" className="w-full" disabled={change.isPending || mismatch}>
              Đổi mật khẩu
            </Button>
          </form>
        </CardContent>
      </Card>
    </main>
  );
}
