import { ArrowUp, Smartphone, UserRound } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { FootNote } from "@/components/FootNote";
import { Button } from "@/components/ui/button";
import { COMPOSER, COMPOSER_TEXT, Textarea } from "@/components/ui/input";
import { Tooltip } from "@/components/ui/tooltip";
import { MESSAGE_MAX_CHARS } from "@/lib/limits";
import { cn } from "@/lib/utils";
import { COMPOSER_NOTICE } from "./composer";

const SEND_LABEL = "Gửi tin nhắn";
const EMPTY_MESSAGE_ERROR = "Hãy nhập nội dung tin nhắn.";
const COMPOSER_ERROR_ID = "composer-error";
const COMPOSER_NOTICE_ID = "composer-notice";

interface MessageFormProps {
  /** Kept by the page, which puts back a text that was not sent. */
  draft: string;
  onDraftChange: (draft: string) => void;
  sending: boolean;
  /** Nothing can be sent now: a message or a code is on its way. */
  busy: boolean;
  onSend: (text: string) => void;
  handoffPending: boolean;
  onHandoff: () => void;
  /** Demo mode: the page of the simulated phone that gets the codes of this conversation. */
  phoneHref?: string;
}

/** Where the person writes to the assistant, or asks for a technician. */
export function MessageForm({
  draft,
  onDraftChange,
  sending,
  busy,
  onSend,
  handoffPending,
  onHandoff,
  phoneHref,
}: MessageFormProps) {
  const [emptyError, setEmptyError] = useState(false);
  const [confirmingHandoff, setConfirmingHandoff] = useState(false);
  const field = useRef<HTMLTextAreaElement>(null);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const text = draft.trim();
    if (!text) {
      setEmptyError(true);
      field.current?.focus();
      return;
    }
    if (!sending) onSend(text);
  };

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-1">
      <div className={COMPOSER}>
        <Textarea
          ref={field}
          aria-label="Tin nhắn"
          aria-invalid={emptyError}
          aria-describedby={emptyError ? `${COMPOSER_ERROR_ID} ${COMPOSER_NOTICE_ID}` : COMPOSER_NOTICE_ID}
          className={cn(COMPOSER_TEXT, "pt-2")}
          rows={2}
          value={draft}
          maxLength={MESSAGE_MAX_CHARS}
          placeholder="Nhập tin nhắn..."
          onChange={(e) => {
            onDraftChange(e.target.value);
            setEmptyError(false);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              e.currentTarget.form?.requestSubmit();
            }
          }}
        />
        <div className="flex items-center justify-between gap-2 px-2 pb-2">
          <div className="flex flex-wrap items-center">
            <Button
              size="sm"
              variant="ghost"
              loading={handoffPending}
              disabled={busy}
              onClick={() => setConfirmingHandoff(true)}
            >
              <UserRound className="size-4" aria-hidden /> Gặp kỹ thuật viên
            </Button>
            {phoneHref && (
              <Button asChild size="sm" variant="ghost">
                <a href={phoneHref} target="_blank" rel="noreferrer">
                  <Smartphone className="size-4" aria-hidden /> Mở điện thoại
                </a>
              </Button>
            )}
          </div>
          <Tooltip content={SEND_LABEL}>
            <Button
              type="submit"
              size="icon"
              className="rounded-full"
              aria-label={SEND_LABEL}
              loading={sending}
              disabled={busy}
            >
              {!sending && <ArrowUp className="size-4" aria-hidden />}
            </Button>
          </Tooltip>
        </div>
      </div>
      {emptyError && (
        <p id={COMPOSER_ERROR_ID} role="alert" className="text-destructive">
          {EMPTY_MESSAGE_ERROR}
        </p>
      )}
      {/* Always there, so nothing moves while the person types. */}
      <FootNote id={COMPOSER_NOTICE_ID}>{COMPOSER_NOTICE}</FootNote>
      <ConfirmDialog
        open={confirmingHandoff}
        onOpenChange={setConfirmingHandoff}
        title="Chuyển cho kỹ thuật viên?"
        description="Hệ thống sẽ tạo một ticket từ hội thoại này để kỹ thuật viên liên hệ với bạn."
        confirmLabel="Gặp kỹ thuật viên"
        cancelLabel="Tiếp tục chat"
        onConfirm={() => {
          setConfirmingHandoff(false);
          onHandoff();
        }}
      />
    </form>
  );
}
