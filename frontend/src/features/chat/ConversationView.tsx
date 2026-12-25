import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ChevronDown } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "@/api/endpoints";
import { describeError } from "@/api/client";
import { queryKeys } from "@/api/queryKeys";
import type { StreamEvent } from "@/api/sse";
import type { ConversationListItem, Handoff, Message } from "@/api/types";
import { FootNote } from "@/components/FootNote";
import { ErrorState, InlineError, Loading } from "@/components/States";
import { useStreamLostBanner } from "@/components/SystemBanner";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { useSignInMethod } from "@/features/auth/session";
import { formatDateTime } from "@/lib/format";
import { conversationPath, phonePath, ROUTES, ticketPath } from "@/lib/routes";
import { cn } from "@/lib/utils";
import { Bubble } from "./Bubble";
import type { FirstMessageState } from "./composer";
import { newestSeq } from "./chatErrors";
import { noticeFromEvent, streamStartAfter, wantsOtp, type Notice } from "./events";
import { ConversationMenu, conversationName, NEW_CONVERSATION_LABEL } from "./ConversationMenu";
import { MessageForm } from "./MessageForm";
import { NoticeCard } from "./Notices";
import { OtpBox } from "./OtpBox";
import { DetachedRow, FailureRow, PendingRow, WAITING_LABEL } from "./TurnStatus";
import { useChatTurn } from "./useChatTurn";
import { useConversationStream } from "./useConversationStream";
import { useLogScroll } from "./useLogScroll";
import { useMessageHistory } from "./useMessageHistory";

interface ConversationViewProps {
  publicId: string;
  loggedIn: boolean;
  /** The entry in the list of a signed-in user. */
  item?: ConversationListItem;
}

export function ConversationView({ publicId, loggedIn, item }: ConversationViewProps) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const conversation = useQuery({
    queryKey: queryKeys.conversation(publicId),
    queryFn: () => api.getConversation(publicId),
    retry: false,
  });
  const history = useMessageHistory(publicId, conversation.isSuccess);
  const { shown, loadMessages, refreshMessages } = history;

  const [draft, setDraft] = useState("");
  const [progress, setProgress] = useState<string | null>(null);
  // null until a turn or event says otherwise; then the server's flag from the last load applies.
  const [otpRequested, setOtpRequested] = useState<boolean | null>(null);
  const [notices, setNotices] = useState<Notice[]>([]);
  const [handoff, setHandoff] = useState<Handoff | null>(null);

  const awaitingOtp = otpRequested ?? conversation.data?.awaiting_otp === true;
  // The side list shows the start of the first message, which exists only after a turn.
  const refreshList = useCallback(
    () => queryClient.invalidateQueries({ queryKey: queryKeys.conversations }),
    [queryClient],
  );

  const { demoMode } = useSignInMethod();
  const phoneToken = useQuery({
    queryKey: queryKeys.demoPhone(publicId, awaitingOtp),
    queryFn: () => api.demoPhone(publicId),
    enabled: demoMode,
    retry: false,
  }).data?.phone_token;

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
  const historyReady = history.isSuccess;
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
        void queryClient.invalidateQueries({ queryKey: queryKeys.me });
        void queryClient.invalidateQueries({ queryKey: queryKeys.tickets });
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
      void queryClient.invalidateQueries({ queryKey: queryKeys.conversation(publicId) });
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
      navigate(conversationPath(created.public_id));
    },
  });

  const failureAction = turn.failure?.action;
  useEffect(() => {
    // A closed conversation must show as closed, not just fail once.
    if (failureAction === "new_conversation") {
      void queryClient.invalidateQueries({ queryKey: queryKeys.conversation(publicId) });
    }
  }, [failureAction, queryClient, publicId]);

  const { sending, detached, optimisticText } = turn;
  const { logRef, unseen, scrollToEnd, onScroll, holdPosition } = useLogScroll({
    // The newest seq, not the count: older messages added above are not new content.
    size: newestSeq(shown) + notices.length + (handoff?.ticket_number ? 1 : 0),
    progress,
    awaitingOtp,
    detached,
    hasFailure: turn.failure !== null,
    sending,
    oldestSeq: shown[0]?.seq,
    loadingOlder: history.loadingOlder,
  });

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
      <div className="flex h-11 shrink-0 items-center justify-between gap-3 px-(--page-gutter) max-md:hidden">
        <h2 className={cn("min-w-0 text-sm font-semibold", item && "-ml-2")}>
          {item ? (
            <ConversationMenu item={item}>
              <Button variant="ghost" size="sm" className="max-w-full text-sm font-semibold">
                <span className="truncate">{conversationName(item)}</span>
                <ChevronDown className="size-4 shrink-0" aria-hidden />
              </Button>
            </ConversationMenu>
          ) : (
            NEW_CONVERSATION_LABEL
          )}
        </h2>
        <span className="shrink-0 text-xs text-muted-foreground tabular-nums">
          Bắt đầu {formatDateTime(conversation.data.started_at)}
        </span>
      </div>
      <div className="relative flex min-h-0 flex-1 flex-col">
        <ScrollArea
          ref={logRef}
          onScroll={onScroll}
          role="log"
          tabIndex={-1}
          aria-label="Nội dung hội thoại"
          className="chat-column flex min-h-0 flex-1 flex-col gap-4 py-4 outline-none"
          aria-live="polite"
        >
          {history.error !== null && <ErrorState error={history.error} onRetry={history.retry} />}
          {history.isPending && <Loading />}
          {history.hasOlder && (
            <div className="flex flex-wrap items-center justify-center gap-3">
              {history.olderError && (
                <span role="alert" className="text-destructive">
                  Không tải được tin cũ hơn. {describeError(history.olderError)}
                </span>
              )}
              <Button
                size="sm"
                variant="secondary"
                loading={history.loadingOlder}
                onClick={() => history.loadOlder(holdPosition)}
              >
                {history.olderError ? "Thử lại" : "Xem tin cũ hơn"}
              </Button>
            </div>
          )}
          {!history.isPending && !history.isError && shown.length === 0 && !optimisticText && (
            <p className="p-4 text-center text-muted-foreground">
              Hãy mô tả vấn đề hoặc yêu cầu của bạn. Trợ lý sẽ hỗ trợ hoặc chuyển cho kỹ thuật viên.
            </p>
          )}
          {history.older.length > 0 && (
            <div aria-live="off" className="contents">
              {history.older.map(renderMessage)}
            </div>
          )}
          {history.newest.map(renderMessage)}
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
                <Link to={ticketPath(handoff.ticket_number)} className="link">
                  Xem ticket {handoff.ticket_number}
                </Link>
              ) : (
                <p>Mã ticket: {handoff.ticket_number}</p>
              )}
            </div>
          )}
        </ScrollArea>
        {unseen && (
          <Button
            size="sm"
            variant="secondary"
            className="absolute bottom-3 left-1/2 -translate-x-1/2 shadow-md"
            onClick={scrollToEnd}
          >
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
            loginFrom={conversationPath(publicId)}
            onRetry={() => void turn.retry()}
            onNewConversation={() => openNew.mutate()}
            openingNew={openNew.isPending}
          />
        )}
        <InlineError error={requestHuman.error ?? openNew.error} />
        {closed ? (
          <p className="text-muted-foreground">Hội thoại này đã kết thúc.</p>
        ) : (
          <MessageForm
            draft={draft}
            onDraftChange={setDraft}
            sending={sending}
            busy={busy}
            onSend={(text) => void turn.send(text)}
            handoffPending={requestHuman.isPending}
            onHandoff={() => requestHuman.mutate()}
            phoneHref={phoneToken ? phonePath(phoneToken) : undefined}
          />
        )}
        {/* The same words whatever was said, so they tell nothing about which documents exist (BR-19). A new
            conversation, because this one keeps the access it was opened with. */}
        {!loggedIn && (
          <FootNote>
            <Link to={ROUTES.login} state={{ from: ROUTES.chat }} className="link text-foreground">
              Đăng nhập
            </Link>{" "}
            rồi mở hội thoại mới để trợ lý tra được thêm tài liệu nội bộ.
          </FootNote>
        )}
      </div>
    </div>
  );
}
