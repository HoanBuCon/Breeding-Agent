import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useCallback, useMemo, useState } from "react";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { MessagePage } from "@/api/types";
import {
  allMessages,
  appendOlderPage,
  mergeNewestPage,
  nextOlderParam,
  olderPageParam,
  splitHistory,
  type History,
} from "./history";

interface OlderPageRequest {
  beforeSeq: number;
  /** Called when the page has arrived, just before it is put above the messages on screen. */
  onArrive: () => void;
}

/** The stored messages of a conversation: the newest page, kept fresh, and the older ones on request. `enabled` once the conversation is known to exist. */
export function useMessageHistory(publicId: string, enabled: boolean) {
  const queryClient = useQueryClient();
  const messages = useInfiniteQuery<
    MessagePage,
    Error,
    History,
    ReturnType<typeof queryKeys.messages>,
    number | undefined
  >({
    queryKey: queryKeys.messages(publicId),
    queryFn: ({ pageParam }) => api.listMessages(publicId, pageParam),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: olderPageParam,
    enabled,
  });

  // Joined into what is loaded, not refetched page by page: older pages stay, and no hole opens.
  const loadMessages = useCallback(async () => {
    const fresh = await api.listMessages(publicId);
    const merged = queryClient.setQueryData<History>(queryKeys.messages(publicId), (current) =>
      mergeNewestPage(current, fresh),
    );
    return allMessages(splitHistory(merged?.pages));
  }, [queryClient, publicId]);
  const [refreshError, setRefreshError] = useState<unknown>(null);
  const refreshMessages = useCallback(
    () => loadMessages().then(() => setRefreshError(null), setRefreshError),
    [loadMessages],
  );

  const { older, newest } = useMemo(() => splitHistory(messages.data?.pages), [messages.data]);
  const shown = useMemo(() => allMessages({ older, newest }), [older, newest]);

  const olderBefore = nextOlderParam(messages.data);
  const olderLoad = useMutation({
    mutationFn: ({ beforeSeq }: OlderPageRequest) => api.listMessages(publicId, beforeSeq),
    onSuccess: (page, { beforeSeq, onArrive }) => {
      onArrive();
      queryClient.setQueryData<History>(
        queryKeys.messages(publicId),
        (current) => current && appendOlderPage(current, page, beforeSeq),
      );
    },
  });

  return {
    older,
    newest,
    shown,
    isPending: messages.isPending,
    isError: messages.isError,
    isSuccess: messages.isSuccess,
    /** Of the first load or of the last refresh, or null. */
    error: messages.isError ? messages.error : refreshError,
    retry: () => void (messages.isError ? messages.refetch() : refreshMessages()),
    loadMessages,
    refreshMessages,
    hasOlder: olderBefore !== undefined,
    loadOlder: (onArrive: OlderPageRequest["onArrive"]) => {
      if (olderBefore !== undefined) olderLoad.mutate({ beforeSeq: olderBefore, onArrive });
    },
    loadingOlder: olderLoad.isPending,
    olderError: olderLoad.error,
  };
}
