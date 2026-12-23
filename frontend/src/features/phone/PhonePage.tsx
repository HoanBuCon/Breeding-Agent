import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import { ErrorState, Loading } from "@/components/States";
import { formatDateTime } from "@/lib/format";
import { APP_NAME } from "@/lib/pageTitle";

const REFRESH_MS = 2000;

/** The simulated phone of one employee: OTP and notification texts (demo mode only). */
export function PhonePage() {
  const { token = "" } = useParams();
  const phone = useQuery({
    queryKey: queryKeys.phone(token),
    queryFn: () => api.phone(token),
    refetchInterval: REFRESH_MS,
    retry: false,
  });
  useEffect(() => {
    document.title = `Điện thoại mô phỏng · ${APP_NAME}`;
  }, []);
  if (phone.isPending) return <Loading />;
  if (phone.isError) {
    return (
      <ErrorState
        error={phone.error}
        onRetry={() => void phone.refetch()}
        notFoundHint="Điện thoại mô phỏng chỉ có ở chế độ demo; đường dẫn này không đúng hoặc thiết bị đã bị thu hồi."
      />
    );
  }
  return (
    <main className="mx-auto min-h-dvh max-w-sm border-x border-border bg-card">
      <header className="border-b border-border bg-muted px-3 py-2 text-center">
        <h1 className="font-semibold">{phone.data.owner_name}</h1>
        <p className="text-xs text-muted-foreground">{phone.data.owner_code} · điện thoại mô phỏng</p>
      </header>
      <ul className="flex flex-col gap-2 p-3">
        {phone.data.messages.length === 0 && (
          <li className="p-4 text-center text-muted-foreground">Chưa có tin nhắn.</li>
        )}
        {[...phone.data.messages].reverse().map((message) => (
          <li key={message.id} className="rounded-md bg-muted px-3 py-2">
            <p className="whitespace-pre-wrap break-words">{message.body ?? "(tin nhắn đã bị ẩn)"}</p>
            <p className="mt-1 text-xs text-muted-foreground tabular-nums">{formatDateTime(message.created_at)}</p>
          </li>
        ))}
      </ul>
    </main>
  );
}
