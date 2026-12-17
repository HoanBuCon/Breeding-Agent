import { useState, type FormEvent } from "react";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

interface OtpBoxProps {
  pending: boolean;
  error: unknown;
  onSubmit: (code: string) => void;
}

/** The code is typed here and goes to the OTP endpoint only: not to the chat box, the message
 * list or the query cache (FR-CHAT-02). */
export function OtpBox({ pending, error, onSubmit }: OtpBoxProps) {
  const [code, setCode] = useState("");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const trimmed = code.trim();
    if (!trimmed) return;
    setCode("");
    onSubmit(trimmed);
  };
  return (
    <form onSubmit={submit} className="flex flex-col gap-2 rounded-md border border-border-strong bg-warning-subtle p-3" aria-label="Nhập mã OTP">
      <label htmlFor="otp-code" className="block font-medium">
        Nhập mã xác minh (OTP) đã gửi tới điện thoại của bạn
      </label>
      <div className="flex gap-2">
        <Input
          id="otp-code"
          value={code}
          onChange={(e) => setCode(e.target.value)}
          inputMode="numeric"
          autoComplete="one-time-code"
          maxLength={12}
          className="max-w-48"
          autoFocus
        />
        <Button type="submit" loading={pending} disabled={code.trim() === ""}>
          Xác minh
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">Mã này không được gửi cho trợ lý AI và không lưu trong cuộc trò chuyện.</p>
      <InlineError error={error} />
    </form>
  );
}
