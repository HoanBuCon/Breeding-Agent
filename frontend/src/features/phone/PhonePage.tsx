import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import { ApiError } from "@/api/client";
import { ErrorBox, Loading } from "@/components/States";
import { formatDateTime } from "@/lib/format";

const REFRESH_MS = 2000;

/** The simulated phone of one employee: OTP and notification texts (demo mode only). */
export function PhonePage() {
  const { token = "" } = useParams();
  const phone = useQuery({
    queryKey: ["phone", token],
    queryFn: () => api.phone(token),
    refetchInterval: REFRESH_MS,
    retry: false,
  });
  if (phone.isPending) return <Loading />;
  if (phone.isError) {
    const unavailable = phone.error instanceof ApiError && phone.error.kind === "not_found";
    return unavailable ? (
      <p role="alert" className="p-6 text-center text-sm">
        Điện thoại mô phỏng chỉ có ở chế độ demo, hoặc đường dẫn này không đúng.
      </p>
    ) : (
      <ErrorBox error={phone.error} onRetry={() => void phone.refetch()} />
    );
  }
  return (
    <main className="mx-auto min-h-screen max-w-sm border-x border-border bg-card">
      <header className="border-b border-border bg-muted p-3 text-center text-sm">
        <p className="font-semibold">{phone.data.owner_name}</p>
        <p className="text-xs text-muted-foreground">{phone.data.owner_code} · điện thoại mô phỏng</p>
      </header>
      <ul className="space-y-2 p-3">
        {phone.data.messages.length === 0 && (
          <li className="p-6 text-center text-sm text-muted-foreground">Chưa có tin nhắn.</li>
        )}
        {[...phone.data.messages].reverse().map((message) => (
          <li key={message.id} className="rounded-lg border border-border bg-background p-3 text-sm">
            <p className="whitespace-pre-wrap break-words">{message.body ?? "(tin nhắn đã bị ẩn)"}</p>
            <p className="mt-1 text-xs text-muted-foreground">{formatDateTime(message.created_at)}</p>
          </li>
        ))}
      </ul>
    </main>
  );
}
