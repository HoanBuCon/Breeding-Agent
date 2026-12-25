import { ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

interface OtpBoxProps {
  pending: boolean;
  error: unknown;
  /** What the server said about a wrong code; it is not part of the history. */
  rejected: string | null;
  onSubmit: (code: string) => void;
}

/** The code is typed here and goes to the OTP endpoint only: not to the chat box, the message
 * list or the query cache (FR-CHAT-02). */
export function OtpBox({ pending, error, rejected, onSubmit }: OtpBoxProps) {
  const [code, setCode] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (rejected) inputRef.current?.focus();
  }, [rejected]);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const trimmed = code.trim();
    if (!trimmed) return;
    setCode("");
    onSubmit(trimmed);
  };
  return (
    <form
      onSubmit={submit}
      className="flex flex-col gap-2 rounded-lg bg-muted px-4 py-3 [--field-focus:var(--background)] [--field:var(--background)]"
      aria-label="Nhập mã OTP"
    >
      <label htmlFor="otp-code" className="flex items-center gap-2 font-medium">
        <ShieldCheck className="size-4 shrink-0" aria-hidden />
        Nhập mã xác minh (OTP) đã gửi tới điện thoại của bạn
      </label>
      <div className="flex gap-2">
        <Input
          ref={inputRef}
          id="otp-code"
          aria-invalid={rejected ? true : undefined}
          aria-describedby={rejected ? "otp-rejected" : undefined}
          value={code}
          onChange={(e) => setCode(e.target.value)}
          inputMode="numeric"
          autoComplete="one-time-code"
          maxLength={12}
          className="max-w-48"
          autoFocus
        />
        <Button type="submit" loading={pending} disabled={code.trim() === ""} className="disabled:bg-secondary">
          Xác minh
        </Button>
      </div>
      {rejected && (
        <p id="otp-rejected" role="alert" className="text-destructive">
          {rejected}
        </p>
      )}
      <p className="text-xs text-muted-foreground">
        Mã này không được gửi cho trợ lý AI và không lưu trong cuộc trò chuyện.
      </p>
      <InlineError error={error} />
    </form>
  );
}
