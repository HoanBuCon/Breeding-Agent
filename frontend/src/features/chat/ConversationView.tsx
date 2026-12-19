import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import type { StreamEvent } from "@/api/sse";
import type { Handoff } from "@/api/types";
import { ErrorState, InlineError, Loading } from "@/components/States";
import { useStreamLostBanner } from "@/components/SystemBanner";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { ME_KEY } from "@/features/auth/session";
import { Bubble } from "./Bubble";
import { noticeFromEvent, streamStartAfter, wantsOtp, type Notice } from "./events";
import { NoticeCard } from "./Notices";
import { OtpBox } from "./OtpBox";
import { decideScroll, isNearBottom } from "./scroll";
import { DetachedRow, FailureRow, PendingRow, WAITING_LABEL } from "./TurnStatus";
import { useChatTurn } from "./useChatTurn";
import { useConversationStream } from "./useConversationStream";

const messagesKey = (id: string) => ["conversation", id, "messages"] as const;
const conversationKey = (id: string) => ["conversation", id] as const;
const CONVERSATIONS_KEY = ["conversations"] as const;
const EMPTY_MESSAGES: never[] = [];
const EMPTY_MESSAGE_ERROR = "Hãy nhập nội dung tin nhắn.";
const COMPOSER_ERROR_ID = "composer-error";

export function ConversationView({ publicId, loggedIn }: { publicId: string; loggedIn: boolean }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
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
  const [emptyError, setEmptyError] = useState(false);
  const [progress, setProgress] = useState<string | null>(null);
  // null until a turn or event says otherwise; then the server's flag from the last load applies.
  const [otpRequested, setOtpRequested] = useState<boolean | null>(null);
  const [notices, setNotices] = useState<Notice[]>([]);
  const [handoff, setHandoff] = useState<Handoff | null>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);

  const awaitingOtp = otpRequested ?? conversation.data?.awaiting_otp === true;
  const refreshMessages = useCallback(
    () => queryClient.invalidateQueries({ queryKey: messagesKey(publicId) }),
    [queryClient, publicId],
  );
  const loadMessages = useCallback(
    () =>
      queryClient.fetchQuery({ queryKey: messagesKey(publicId), queryFn: () => api.listMessages(publicId), staleTime: 0 }),
    [queryClient, publicId],
  );
  // The side list shows the start of the first message, which exists only after a turn.
  const refreshList = useCallback(() => queryClient.invalidateQueries({ queryKey: CONVERSATIONS_KEY }), [queryClient]);

  const shown = messages.data ?? EMPTY_MESSAGES;
  const turn = useChatTurn({
    publicId,
    messages: shown,
    loadMessages,
    refreshMessages,
    onTurn: useCallback(
      (result) => {
        setOtpRequested(wantsOtp(result.ui_action));
        void refreshList();
      },
      [refreshList],
    ),
    restoreText: useCallback((text: string) => setDraft((current) => current || text), []),
    consumeText: useCallback((text: string) => setDraft((current) => (current.trim() === text ? "" : current)), []),
  });

  const onStreamEvent = (event: StreamEvent) => {
    if (event.name === "progress") {
      const label = event.data.label;
      if (typeof label === "string") setProgress(label);
    } else if (event.name === "ui_action") {
      if (wantsOtp(event.data.action)) setOtpRequested(true);
    } else if (event.name === "reply") {
      setProgress(null);
      setOtpRequested(wantsOtp(event.data.ui_action));
      turn.onReply();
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
  useStreamLostBanner(lost ? () => void refreshMessages() : null);

  const submitOtp = useMutation({
    mutationFn: (code: string) => api.submitOtp(publicId, code),
    onSuccess: (result) => {
      setOtpRequested(wantsOtp(result.ui_action));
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

  const openNew = useMutation({
    mutationFn: api.openConversation,
    onSuccess: (created) => {
      void refreshList();
      navigate(`/chat/${created.public_id}`);
    },
  });

  const failureAction = turn.failure?.action;
  useEffect(() => {
    // A closed conversation must show as closed, not just fail once.
    if (failureAction === "new_conversation") {
      void queryClient.invalidateQueries({ queryKey: conversationKey(publicId) });
    }
  }, [failureAction, queryClient, publicId]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const text = draft.trim();
    if (!text) {
      setEmptyError(true);
      composerRef.current?.focus();
      return;
    }
    if (!turn.sending) void turn.send(text);
  };

  const logRef = useRef<HTMLDivElement>(null);
  const nearBottom = useRef(true);
  const [unseen, setUnseen] = useState(false);
  const scrollToEnd = useCallback(() => {
    const log = logRef.current;
    if (!log) return;
    log.scrollTop = log.scrollHeight;
    nearBottom.current = true;
    setUnseen(false);
  }, []);
  const onLogScroll = () => {
    const log = logRef.current;
    if (!log) return;
    nearBottom.current = isNearBottom(log);
    if (nearBottom.current) setUnseen(false);
  };

  const contentSize = shown.length + notices.length + (handoff ? 1 : 0);
  const previousSize = useRef(contentSize);
  const { sending, detached, optimisticText } = turn;
  const hasFailure = turn.failure !== null;
  useEffect(() => {
    const grew = contentSize > previousSize.current;
    previousSize.current = contentSize;
    if (decideScroll({ ownMessage: false, nearBottom: nearBottom.current }) === "follow") scrollToEnd();
    else if (grew) setUnseen(true);
  }, [contentSize, progress, awaitingOtp, detached, hasFailure, scrollToEnd]);
  useEffect(() => {
    if (sending && decideScroll({ ownMessage: true, nearBottom: nearBottom.current }) === "follow") scrollToEnd();
  }, [sending, scrollToEnd]);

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
  const busy = sending || submitOtp.isPending;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="relative flex min-h-0 flex-1 flex-col">
        <div
          ref={logRef}
          onScroll={onLogScroll}
          role="log"
          aria-label="Nội dung hội thoại"
          className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4"
          aria-live="polite"
        >
          {messages.isError && <ErrorState error={messages.error} onRetry={() => void messages.refetch()} />}
          {messages.isPending && <Loading />}
          {messages.isSuccess && shown.length === 0 && !optimisticText && (
            <p className="p-6 text-center text-muted-foreground">
              Hãy mô tả vấn đề hoặc yêu cầu của bạn. Trợ lý sẽ hỗ trợ hoặc chuyển cho kỹ thuật viên.
            </p>
          )}
          {shown.map((message) => (
            <Bubble key={message.seq} role={message.role} content={message.content} citations={message.citations} />
          ))}
          {optimisticText && <Bubble role="user" content={optimisticText} />}
          {sending && <PendingRow label={progress ?? WAITING_LABEL} onStop={turn.stop} />}
          {detached && <DetachedRow kind={detached} onReload={() => void refreshMessages()} />}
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
        </div>
        {unseen && (
          <Button size="sm" variant="outline" className="absolute bottom-3 left-1/2 -translate-x-1/2 shadow-md" onClick={scrollToEnd}>
            <ArrowDown className="size-4" aria-hidden /> Tin mới
          </Button>
        )}
      </div>

      <div className="flex flex-col gap-2 border-t border-border p-3">
        {awaitingOtp && !closed && (
          <OtpBox
            pending={submitOtp.isPending}
            error={submitOtp.error}
            onSubmit={(code) => submitOtp.mutate(code)}
          />
        )}
        {turn.failure && (
          <FailureRow
            failure={turn.failure}
            loggedIn={loggedIn}
            retrying={turn.retrying}
            loginFrom={`/chat/${publicId}`}
            onRetry={() => void turn.retry()}
            onNewConversation={() => openNew.mutate()}
            openingNew={openNew.isPending}
          />
        )}
        <InlineError error={requestHuman.error ?? openNew.error} />
        {closed ? (
          <p className="text-muted-foreground">Hội thoại này đã kết thúc.</p>
        ) : (
          <form onSubmit={submit} noValidate className="flex flex-wrap items-end gap-2 md:flex-nowrap">
            <div className="flex min-w-0 flex-1 basis-full flex-col gap-1 md:basis-0">
              <Textarea
                ref={composerRef}
                aria-label="Tin nhắn"
                aria-invalid={emptyError}
                aria-describedby={emptyError ? COMPOSER_ERROR_ID : undefined}
                className="min-h-10 resize-none"
                rows={2}
                value={draft}
                maxLength={4000}
                placeholder="Nhập tin nhắn..."
                onChange={(e) => {
                  setDraft(e.target.value);
                  setEmptyError(false);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    e.currentTarget.form?.requestSubmit();
                  }
                }}
              />
              {emptyError && (
                <p id={COMPOSER_ERROR_ID} role="alert" className="text-destructive">
                  {EMPTY_MESSAGE_ERROR}
                </p>
              )}
            </div>
            <Button type="submit" loading={sending} disabled={busy}>
              Gửi tin nhắn
            </Button>
            <Button variant="outline" loading={requestHuman.isPending} disabled={busy} onClick={() => requestHuman.mutate()}>
              Gặp kỹ thuật viên
            </Button>
          </form>
        )}
      </div>
    </div>
  );
}
