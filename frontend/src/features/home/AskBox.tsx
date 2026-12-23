import { useMutation } from "@tanstack/react-query";
import { ArrowUp } from "lucide-react";
import { useId, useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { COMPOSER, COMPOSER_TEXT, Textarea } from "@/components/ui/input";
import { Tooltip } from "@/components/ui/tooltip";
import { COMPOSER_NOTICE, type FirstMessageState } from "@/features/chat/composer";
import { MESSAGE_MAX_CHARS } from "@/lib/limits";
import { conversationPath } from "@/lib/routes";
import { cn } from "@/lib/utils";

const SEND_LABEL = "Gửi cho trợ lý";
const EMPTY_ERROR = "Hãy mô tả vấn đề trước khi gửi.";

interface Suggestion {
  label: string;
  text: string;
}

/** The one thing the home page asks for. Sending opens a conversation and hands the text to the chat. */
export function AskBox({ suggestions }: { suggestions: readonly Suggestion[] }) {
  const navigate = useNavigate();
  const [draft, setDraft] = useState("");
  const [empty, setEmpty] = useState(false);
  const field = useRef<HTMLTextAreaElement>(null);
  const noticeId = useId();
  const errorId = useId();
  const open = useMutation({
    mutationFn: (firstMessage: string) => api.openConversation().then((created) => ({ created, firstMessage })),
    onSuccess: ({ created, firstMessage }) => {
      const state: FirstMessageState = { firstMessage };
      navigate(conversationPath(created.public_id), { state });
    },
  });
  const busy = open.isPending || open.isSuccess;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const text = draft.trim();
    if (!text) {
      setEmpty(true);
      field.current?.focus();
      return;
    }
    if (!busy) open.mutate(text);
  };

  // Words the person typed are never replaced: a second suggestion replaces the first, typed text is added to.
  const fill = (text: string) => {
    setDraft((current) =>
      current === "" || suggestions.some((item) => item.text === current) ? text : `${current}\n${text}`,
    );
    setEmpty(false);
    field.current?.focus();
  };

  return (
    <div className="flex flex-col gap-3">
      <form aria-label="Gửi yêu cầu cho trợ lý" onSubmit={submit} noValidate className={COMPOSER}>
        <Textarea
          ref={field}
          aria-label="Mô tả vấn đề hoặc yêu cầu"
          aria-invalid={empty || undefined}
          aria-describedby={empty ? `${errorId} ${noticeId}` : noticeId}
          className={cn(COMPOSER_TEXT, "pt-3 text-base")}
          rows={2}
          value={draft}
          maxLength={MESSAGE_MAX_CHARS}
          placeholder="Ví dụ: máy in tầng 3 không in được từ sáng nay"
          onChange={(event) => {
            setDraft(event.target.value);
            setEmpty(false);
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              event.currentTarget.form?.requestSubmit();
            }
          }}
        />
        <div className="flex justify-end px-2 pb-2">
          <Tooltip content={SEND_LABEL}>
            <Button type="submit" size="icon" className="rounded-full" aria-label={SEND_LABEL} loading={busy}>
              {!busy && <ArrowUp className="size-4" aria-hidden />}
            </Button>
          </Tooltip>
        </div>
      </form>
      <p id={noticeId} className="text-center text-xs text-muted-foreground">
        {COMPOSER_NOTICE}
      </p>
      {empty && (
        <p id={errorId} role="alert" className="text-center text-destructive">
          {EMPTY_ERROR}
        </p>
      )}
      {open.isError && (
        <div className="text-center">
          <InlineError error={open.error} />
        </div>
      )}
      <ul aria-label="Gợi ý" className="flex flex-wrap justify-center gap-2 self-center xl:w-max">
        {suggestions.map((item) => (
          <li key={item.label}>
            <Button variant="secondary" size="sm" className="rounded-full px-3" onClick={() => fill(item.text)}>
              {item.label}
            </Button>
          </li>
        ))}
      </ul>
    </div>
  );
}
