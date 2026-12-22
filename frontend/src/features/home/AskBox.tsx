import { useMutation } from "@tanstack/react-query";
import { useId, useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import { InlineError } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { COMPOSER_NOTICE, MESSAGE_MAX_CHARS, type FirstMessageState } from "@/features/chat/composer";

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
      navigate(`/chat/${created.public_id}`, { state });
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
    setDraft((current) => (current === "" || suggestions.some((item) => item.text === current) ? text : `${current}\n${text}`));
    setEmpty(false);
    field.current?.focus();
  };

  return (
    <div className="flex flex-col gap-3">
      <form aria-label="Gửi yêu cầu cho trợ lý" onSubmit={submit} noValidate className="flex flex-col rounded-md border border-input bg-card text-foreground">
        <Textarea
          ref={field}
          aria-label="Mô tả vấn đề hoặc yêu cầu"
          aria-invalid={empty || undefined}
          aria-describedby={empty ? `${errorId} ${noticeId}` : noticeId}
          className="resize-none border-0 bg-transparent px-3 py-2 text-base -outline-offset-2"
          rows={3}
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
        <div className="flex items-end justify-between gap-3 px-3 pb-2">
          <p id={noticeId} className="text-xs text-muted-foreground">
            {COMPOSER_NOTICE}
          </p>
          <Button type="submit" loading={busy}>
            Gửi cho trợ lý
          </Button>
        </div>
      </form>
      {empty && (
        <p id={errorId} role="alert" className="rounded-md bg-card px-2 py-1 text-destructive">
          {EMPTY_ERROR}
        </p>
      )}
      {open.isError && (
        <div className="rounded-md bg-card px-2 py-1">
          <InlineError error={open.error} />
        </div>
      )}
      <ul aria-label="Gợi ý" className="flex flex-wrap gap-2">
        {suggestions.map((item) => (
          <li key={item.label}>
            <button
              type="button"
              className="inline-flex h-(--control-height-sm) cursor-pointer items-center rounded-md border border-brand-muted px-2 text-cell hover:underline pointer-coarse:min-h-11"
              onClick={() => fill(item.text)}
            >
              {item.label}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
