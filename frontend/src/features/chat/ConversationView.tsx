import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, UserRound } from "lucide-react";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import { describeError } from "@/api/client";
import type { StreamEvent } from "@/api/sse";
import type { Handoff, Message, MessagePage } from "@/api/types";
import { ErrorState, InlineError, Loading } from "@/components/States";
import { useStreamLostBanner } from "@/components/SystemBanner";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { COMPOSER, COMPOSER_TEXT, Textarea } from "@/components/ui/input";
import { Tooltip } from "@/components/ui/tooltip";
import { ME_KEY } from "@/features/auth/session";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { Bubble } from "./Bubble";
import { COMPOSER_NOTICE, MESSAGE_MAX_CHARS, type FirstMessageState } from "./composer";
import { newestSeq } from "./chatErrors";
import { allMessages, appendOlderPage, mergeNewestPage, nextOlderParam, olderPageParam, splitHistory, type History } from "./history";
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
const SEND_LABEL = "Gửi tin nhắn";
const EMPTY_MESSAGE_ERROR = "Hãy nhập nội dung tin nhắn.";
const COMPOSER_ERROR_ID = "composer-error";
const COMPOSER_NOTICE_ID = "composer-notice";

interface ConversationViewProps {
  publicId: string;
  loggedIn: boolean;
  /** How the conversation starts, known from the list of a signed-in user. */
  title?: string;
}

export function ConversationView({ publicId, loggedIn, title }: ConversationViewProps) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const conversation = useQuery({
    queryKey: conversationKey(publicId),
    queryFn: () => api.getConversation(publicId),
    retry: false,
  });
  const messages = useInfiniteQuery<MessagePage, Error, History, ReturnType<typeof messagesKey>, number | undefined>({
    queryKey: messagesKey(publicId),
    queryFn: ({ pageParam }) => api.listMessages(publicId, pageParam),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: olderPageParam,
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
  // Joined into what is loaded, not refetched page by page: older pages stay, and no hole opens.
  const loadMessages = useCallback(async () => {
    const fresh = await api.listMessages(publicId);
    const merged = queryClient.setQueryData<History>(messagesKey(publicId), (current) => mergeNewestPage(current, fresh));
    return allMessages(splitHistory(merged?.pages));
  }, [queryClient, publicId]);
  const [refreshError, setRefreshError] = useState<unknown>(null);
  const refreshMessages = useCallback(
    () => loadMessages().then(() => setRefreshError(null), setRefreshError),
    [loadMessages],
  );
  // The side list shows the start of the first message, which exists only after a turn.
  const refreshList = useCallback(() => queryClient.invalidateQueries({ queryKey: CONVERSATIONS_KEY }), [queryClient]);

  const { older: olderMessages, newest } = useMemo(() => splitHistory(messages.data?.pages), [messages.data]);
  const shown = useMemo(() => allMessages({ older: olderMessages, newest }), [olderMessages, newest]);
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

  // A first message typed on the home page is sent here, once: the state is dropped from history
  // before sending, so a reload or going back finds nothing to send, and a conversation that already
  // has messages is never written to.
  const location = useLocation();
  const handedOver = useRef(false);
  const firstMessage = (location.state as Partial<FirstMessageState> | null)?.firstMessage;
  const historyReady = messages.isSuccess;
  const { send } = turn;
  const hasMessages = shown.length > 0;
  useEffect(() => {
    if (handedOver.current || typeof firstMessage !== "string" || !historyReady) return;
    handedOver.current = true;
    navigate(location.pathname, { replace: true, state: null });
    if (!hasMessages) void send(firstMessage);
  }, [firstMessage, historyReady, hasMessages, send, navigate, location.pathname]);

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

  // The newest seq, not the count: older messages added above must neither follow nor flag new content.
  const contentSize = newestSeq(shown) + notices.length + (handoff?.ticket_number ? 1 : 0);
  const previousSize = useRef(contentSize);
  const { sending, detached, optimisticText } = turn;
  const hasFailure = turn.failure !== null;
  useEffect(() => {
    const grew = contentSize > previousSize.current;
    previousSize.current = contentSize;
    if (decideScroll({ ownMessage: false, nearBottom: nearBottom.current }) === "follow") scrollToEnd();
    else if (grew) setUnseen(true);
  }, [contentSize, progress, awaitingOtp, detached, hasFailure, scrollToEnd]);
  const olderAnchor = useRef<{ height: number; top: number } | null>(null);
  const oldestSeq = shown[0]?.seq;
  const olderBefore = nextOlderParam(messages.data);
  const olderLoad = useMutation({
    mutationFn: (beforeSeq: number) => api.listMessages(publicId, beforeSeq).then((page) => ({ page, beforeSeq })),
    onSuccess: ({ page, beforeSeq }) => {
      // Measured when the page arrives, not on the click: the person may have scrolled meanwhile.
      const log = logRef.current;
      if (log) {
        olderAnchor.current = { height: log.scrollHeight, top: log.scrollTop };
        // The button is disabled meanwhile and goes away with the last page; focus stays in the history, not on the body.
        if (log.contains(document.activeElement)) log.focus({ preventScroll: true });
      }
      queryClient.setQueryData<History>(messagesKey(publicId), (current) => current && appendOlderPage(current, page, beforeSeq));
    },
  });
  const loadingOlder = olderLoad.isPending;
  useLayoutEffect(() => {
    const log = logRef.current;
    const anchor = olderAnchor.current;
    if (!log || !anchor || loadingOlder) return;
    olderAnchor.current = null;
    log.scrollTop = anchor.top + (log.scrollHeight - anchor.height);
  }, [oldestSeq, loadingOlder]);
  const ownLoadFailed = messages.isError;
  const loadError = ownLoadFailed ? messages.error : refreshError;
  const retryLoad = () => void (ownLoadFailed ? messages.refetch() : refreshMessages());
  const loadOlder = () => {
    if (olderBefore !== undefined) olderLoad.mutate(olderBefore);
  };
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
  const renderMessage = (message: Message) => (
    <Bubble
      key={message.seq}
      role={message.role}
      content={message.content}
      citations={message.citations}
      linkTickets={loggedIn}
    />
  );
  const closed = conversation.data.status !== "active";
  const busy = sending || submitOtp.isPending;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex min-h-9 shrink-0 items-center justify-between gap-3 border-b border-border px-(--page-gutter) max-md:hidden">
        <h2 className="truncate text-sm font-semibold">{title || "Hội thoại mới"}</h2>
        <span className="shrink-0 text-xs text-muted-foreground tabular-nums">Bắt đầu {formatDateTime(conversation.data.started_at)}</span>
      </div>
      <div className="relative flex min-h-0 flex-1 flex-col">
        <ScrollArea
          ref={logRef}
          onScroll={onLogScroll}
          role="log"
          tabIndex={-1}
          aria-label="Nội dung hội thoại"
          className="chat-column flex min-h-0 flex-1 flex-col gap-4 py-4 outline-none"
          aria-live="polite"
        >
          {loadError !== null && <ErrorState error={loadError} onRetry={retryLoad} />}
          {messages.isPending && <Loading />}
          {olderBefore !== undefined && (
            <div className="flex flex-wrap items-center justify-center gap-3">
              {olderLoad.isError && (
                <span role="alert" className="text-destructive">
                  Không tải được tin cũ hơn. {describeError(olderLoad.error)}
                </span>
              )}
              <Button size="sm" variant="secondary" loading={loadingOlder} onClick={loadOlder}>
                {olderLoad.isError ? "Thử lại" : "Xem tin cũ hơn"}
              </Button>
            </div>
          )}
          {!messages.isPending && !messages.isError && shown.length === 0 && !optimisticText && (
            <p className="p-4 text-center text-muted-foreground">
              Hãy mô tả vấn đề hoặc yêu cầu của bạn. Trợ lý sẽ hỗ trợ hoặc chuyển cho kỹ thuật viên.
            </p>
          )}
          {olderMessages.length > 0 && (
            <div aria-live="off" className="contents">
              {olderMessages.map(renderMessage)}
            </div>
          )}
          {newest.map(renderMessage)}
          {optimisticText && <Bubble role="user" content={optimisticText} />}
          {sending && <PendingRow label={progress ?? WAITING_LABEL} onStop={turn.stop} />}
          {detached && <DetachedRow kind={detached} onReload={() => void refreshMessages()} />}
          {notices.map((notice) => (
            <NoticeCard key={notice.key} notice={notice} />
          ))}
          {/* The answer itself is stored by the server and shown with the history; this only adds the way to the ticket. */}
          {handoff?.ticket_number && (
            <div role="status">
              {loggedIn ? (
                <Link to={`/tickets/${handoff.ticket_number}`} className="link">
                  Xem ticket {handoff.ticket_number}
                </Link>
              ) : (
                <p>Mã ticket: {handoff.ticket_number}</p>
              )}
            </div>
          )}
        </ScrollArea>
        {unseen && (
          <Button size="sm" variant="secondary" className="absolute bottom-3 left-1/2 -translate-x-1/2 shadow-md" onClick={scrollToEnd}>
            <ArrowDown className="size-4" aria-hidden /> Tin mới
          </Button>
        )}
      </div>

      <div className="chat-column flex flex-col gap-2 pt-1 pb-3">
        {awaitingOtp && !closed && (
          <OtpBox
            pending={submitOtp.isPending}
            error={submitOtp.error}
            rejected={wantsOtp(submitOtp.data?.ui_action) ? (submitOtp.data?.reply ?? null) : null}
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
          <form onSubmit={submit} noValidate className="flex flex-col gap-1">
            <div className={COMPOSER}>
              <Textarea
                ref={composerRef}
                aria-label="Tin nhắn"
                aria-invalid={emptyError}
                aria-describedby={emptyError ? `${COMPOSER_ERROR_ID} ${COMPOSER_NOTICE_ID}` : COMPOSER_NOTICE_ID}
                className={cn(COMPOSER_TEXT, "min-h-10 pt-2")}
                rows={2}
                value={draft}
                maxLength={MESSAGE_MAX_CHARS}
                placeholder="Nhập tin nhắn..."
                onChange={(e) => {
                  setDraft(e.target.value);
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
                <Button size="sm" variant="ghost" loading={requestHuman.isPending} disabled={busy} onClick={() => requestHuman.mutate()}>
                  <UserRound className="size-4" aria-hidden /> Gặp kỹ thuật viên
                </Button>
                <Tooltip content={SEND_LABEL}>
                  <Button type="submit" size="icon" className="rounded-full" aria-label={SEND_LABEL} loading={sending} disabled={busy}>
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
            <p id={COMPOSER_NOTICE_ID} className="text-xs text-muted-foreground">
              {COMPOSER_NOTICE}
            </p>
          </form>
        )}
      </div>
    </div>
  );
}
