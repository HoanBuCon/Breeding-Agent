import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api } from "@/api/endpoints";
import type { StreamEvent } from "@/api/sse";
import type { Citation, Handoff } from "@/api/types";
import { SafeMarkdown } from "@/components/SafeMarkdown";
import { ErrorState, InlineError, Loading } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import { ME_KEY } from "@/features/auth/session";
import { noticeFromEvent, streamStartAfter, wantsOtp, type Notice } from "./events";
import { NoticeCard } from "./Notices";
import { OtpBox } from "./OtpBox";
import { useConversationStream } from "./useConversationStream";

const messagesKey = (id: string) => ["conversation", id, "messages"] as const;
const conversationKey = (id: string) => ["conversation", id] as const;
const CONVERSATIONS_KEY = ["conversations"] as const;

export function ConversationView({ publicId, loggedIn }: { publicId: string; loggedIn: boolean }) {
  const queryClient = useQueryClient();
  const conversation = useQuery({
    queryKey: conversationKey(publicId),
    queryFn: () => api.getConversation(publicId),
    retry: false,
  });
  const messages = useQuery({
    queryKey: messagesKey(publicId),
    queryFn: () => api.listMessages(publicId),
    enabled: conversation.isSuccess,
  });

  const [draft, setDraft] = useState("");
  const [pendingText, setPendingText] = useState<string | null>(null);
  const [progress, setProgress] = useState<string | null>(null);
  // null until a turn or event says otherwise; then the server's flag from the last load applies.
  const [otpRequested, setOtpRequested] = useState<boolean | null>(null);
  const [notices, setNotices] = useState<Notice[]>([]);
  const [handoff, setHandoff] = useState<Handoff | null>(null);

  const awaitingOtp = otpRequested ?? conversation.data?.awaiting_otp === true;
  const refreshMessages = () => queryClient.invalidateQueries({ queryKey: messagesKey(publicId) });
  // The side list shows the start of the first message, which exists only after a turn.
  const refreshList = () => queryClient.invalidateQueries({ queryKey: CONVERSATIONS_KEY });

  const onStreamEvent = (event: StreamEvent) => {
    if (event.name === "progress") {
      const label = event.data.label;
      if (typeof label === "string") setProgress(label);
    } else if (event.name === "ui_action") {
      if (wantsOtp(event.data.action)) setOtpRequested(true);
    } else if (event.name === "reply") {
      setProgress(null);
      setOtpRequested(wantsOtp(event.data.ui_action));
      void refreshMessages();
    } else {
      const notice = noticeFromEvent(event);
      if (notice) {
        setNotices((current) => (current.some((n) => n.key === notice.key) ? current : [...current, notice]));
        void queryClient.invalidateQueries({ queryKey: ME_KEY });
        void queryClient.invalidateQueries({ queryKey: ["tickets"] });
      }
    }
  };
  const { lost } = useConversationStream(
    publicId,
    onStreamEvent,
    conversation.data ? streamStartAfter(conversation.data) : undefined,
  );

  const send = useMutation({
    mutationFn: (text: string) => api.sendMessage(publicId, text),
    onMutate: (text) => {
      setPendingText(text);
      setProgress(null);
      setDraft("");
    },
    onSuccess: (turn) => {
      setOtpRequested(wantsOtp(turn.ui_action));
      void refreshList();
    },
    onError: (_error, text) => setDraft((current) => current || text),
    onSettled: async () => {
      await refreshMessages();
      setPendingText(null);
      setProgress(null);
    },
  });

  const submitOtp = useMutation({
    mutationFn: (code: string) => api.submitOtp(publicId, code),
    onSuccess: (turn) => {
      setOtpRequested(wantsOtp(turn.ui_action));
      void refreshList();
    },
    onSettled: () => {
      void refreshMessages();
      void queryClient.invalidateQueries({ queryKey: conversationKey(publicId) });
    },
  });

  const requestHuman = useMutation({
    mutationFn: () => api.handoff(publicId),
    onSuccess: (result) => {
      setHandoff(result);
      void refreshList();
    },
    onSettled: () => void refreshMessages(),
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const text = draft.trim();
    if (text && !send.isPending) send.mutate(text);
  };

  const endRef = useRef<HTMLDivElement>(null);
  const shown = messages.data ?? [];
  const messageCount = shown.length;
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "end" });
  }, [messageCount, pendingText, progress, awaitingOtp, notices.length]);

  if (conversation.isPending) return <Loading />;
  if (conversation.isError) {
    return (
      <ErrorState
        error={conversation.error}
        onRetry={() => void conversation.refetch()}
        notFoundHint="Không có hội thoại này, hoặc bạn không phải chủ của nó."
      />
    );
  }
  const closed = conversation.data.status !== "active";
  const busy = send.isPending || submitOtp.isPending;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div role="log" aria-label="Nội dung hội thoại" className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4" aria-live="polite">
        {messages.isError && <ErrorState error={messages.error} onRetry={() => void messages.refetch()} />}
        {messages.isPending && <Loading />}
        {messages.isSuccess && shown.length === 0 && !pendingText && (
          <p className="p-6 text-center text-muted-foreground">
            Hãy mô tả vấn đề hoặc yêu cầu của bạn. Trợ lý sẽ hỗ trợ hoặc chuyển cho kỹ thuật viên.
          </p>
        )}
        {shown.map((message) => (
          <Bubble key={message.seq} role={message.role} content={message.content} citations={message.citations} />
        ))}
        {pendingText && <Bubble role="user" content={pendingText} />}
        {send.isPending && (
          <p role="status" className="text-muted-foreground">
            {progress ?? "Trợ lý đang xử lý..."}
          </p>
        )}
        {notices.map((notice) => (
          <NoticeCard key={notice.key} notice={notice} />
        ))}
        {handoff && (
          <div role="status" className="rounded-md border border-border bg-card p-3">
            <p className="whitespace-pre-wrap">{handoff.reply}</p>
            {handoff.ticket_number && loggedIn && (
              <Link to={`/tickets/${handoff.ticket_number}`} className="text-primary underline">
                Xem ticket {handoff.ticket_number}
              </Link>
            )}
            {handoff.ticket_number && !loggedIn && <p>Mã ticket: {handoff.ticket_number}</p>}
          </div>
        )}
        <div ref={endRef} />
      </div>

      <div className="flex flex-col gap-2 border-t border-border p-3">
        {lost && (
          <p role="alert" className="text-xs text-warning">
            Mất kết nối cập nhật trực tiếp. Hãy tải lại trang nếu không thấy câu trả lời.
          </p>
        )}
        {awaitingOtp && !closed && (
          <OtpBox
            pending={submitOtp.isPending}
            error={submitOtp.error}
            onSubmit={(code) => submitOtp.mutate(code)}
          />
        )}
        <InlineError error={send.error ?? requestHuman.error} />
        {closed ? (
          <p className="text-muted-foreground">Hội thoại này đã kết thúc.</p>
        ) : (
          <form onSubmit={submit} className="flex items-end gap-2">
            <Textarea
              aria-label="Tin nhắn"
              className="min-h-10 flex-1 resize-none"
              rows={2}
              value={draft}
              maxLength={4000}
              placeholder="Nhập tin nhắn..."
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  e.currentTarget.form?.requestSubmit();
                }
              }}
            />
            <Button type="submit" loading={send.isPending} disabled={busy || draft.trim() === ""}>
              Gửi tin nhắn
            </Button>
            <Button
              variant="outline"
              loading={requestHuman.isPending}
              disabled={busy}
              onClick={() => requestHuman.mutate()}
            >
              Gặp kỹ thuật viên
            </Button>
          </form>
        )}
      </div>
    </div>
  );
}

function Bubble({ role, content, citations = [] }: { role: string; content: string; citations?: readonly Citation[] }) {
  const mine = role === "user";
  return (
    <div className={cn("flex", mine ? "justify-end" : "justify-start")}>
      <div
        data-message={role}
        className={cn(
          "max-w-prose rounded-md px-3 py-2",
          mine ? "bg-muted text-foreground" : "border border-border bg-card",
        )}
      >
        {role === "assistant" ? (
          <>
            <SafeMarkdown text={content} citations={citations} />
            <Sources citations={citations} />
          </>
        ) : (
          <p className="whitespace-pre-wrap break-words">{content}</p>
        )}
      </div>
    </div>
  );
}

function Sources({ citations }: { citations: readonly Citation[] }) {
  if (citations.length === 0) return null;
  return (
    <section aria-label="Nguồn trích dẫn" className="mt-2 border-t border-border pt-2">
      <h3 className="mb-1 text-xs font-semibold text-muted-foreground">Nguồn</h3>
      <ul className="flex flex-col gap-1">
        {citations.map((citation) => (
          <li key={citation.ref} className="flex flex-wrap items-baseline gap-x-2 text-xs">
            <span className="rounded-sm border border-border bg-muted px-1 tabular-nums">
              {citation.document_code} · mục {citation.ord}
            </span>
            <span className="font-medium">{citation.document_title}</span>
            {citation.heading && <span className="text-muted-foreground">{citation.heading}</span>}
          </li>
        ))}
      </ul>
    </section>
  );
}
