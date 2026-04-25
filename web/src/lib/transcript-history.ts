"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState, type RefObject } from "react";
import { useQuery, type QueryKey } from "@tanstack/react-query";
import { projectsApi } from "@/lib/api";
import type { ConversationMessageItem } from "@/types/api";

const MESSAGE_PAGE_SIZE = 40;
const LOAD_MORE_SCROLL_THRESHOLD = 48;
const STICKY_BOTTOM_THRESHOLD = 64;

export type TranscriptHistoryState = {
  messages: ConversationMessageItem[];
  hasMoreBefore: boolean;
  isLoading: boolean;
  isLoadingOlder: boolean;
  error: Error | null;
  scrollRegionRef: RefObject<HTMLDivElement | null>;
  handleScroll: () => void;
  showJumpToLatest: boolean;
  scrollToLatest: () => void;
};

export function useConversationTranscriptHistory({
  projectId,
  queryKey,
  sessionId,
}: {
  projectId: string;
  queryKey: QueryKey;
  sessionId: string | null;
}): TranscriptHistoryState {
  const scrollRegionRef = useRef<HTMLDivElement | null>(null);
  const prependAdjustmentRef = useRef<{ previousScrollHeight: number; previousScrollTop: number } | null>(null);
  const lastSessionIdRef = useRef<string | null>(null);
  const lastNewestMessageIdRef = useRef<string | null>(null);
  const shouldStickToBottomRef = useRef(true);
  const [messages, setMessages] = useState<ConversationMessageItem[]>([]);
  const [hasMoreBefore, setHasMoreBefore] = useState(false);
  const [isLoadingOlder, setIsLoadingOlder] = useState(false);
  const [olderError, setOlderError] = useState<Error | null>(null);
  const [showJumpToLatest, setShowJumpToLatest] = useState(false);

  const latestPageQuery = useQuery({
    queryKey,
    enabled: Boolean(sessionId),
    queryFn: () =>
      projectsApi.listSessionMessages(projectId, sessionId as string, {
        limit: MESSAGE_PAGE_SIZE,
      }),
  });

  const scrollToLatest = useCallback(() => {
    const panel = scrollRegionRef.current;
    if (!panel) {
      return;
    }

    panel.scrollTop = panel.scrollHeight;
    shouldStickToBottomRef.current = true;
    setShowJumpToLatest(false);
  }, []);

  const loadOlderMessages = useCallback(async () => {
    if (!sessionId || !hasMoreBefore || isLoadingOlder || messages.length === 0) {
      return;
    }

    setIsLoadingOlder(true);
    setOlderError(null);
    try {
      const page = await projectsApi.listSessionMessages(projectId, sessionId, {
        beforeMessageId: messages[0]?.message_id,
        limit: MESSAGE_PAGE_SIZE,
      });
      setMessages((currentMessages) => mergeTranscriptMessages(page.messages, currentMessages));
      setHasMoreBefore(page.has_more_before ?? false);
    } catch (error) {
      setOlderError(error instanceof Error ? error : new Error("Failed to load message history."));
    } finally {
      setIsLoadingOlder(false);
    }
  }, [hasMoreBefore, isLoadingOlder, messages, projectId, sessionId]);

  const handleScroll = useCallback(() => {
    const panel = scrollRegionRef.current;
    if (!panel) {
      return;
    }

    const distanceFromBottom = panel.scrollHeight - panel.scrollTop - panel.clientHeight;
    const isNearBottom = distanceFromBottom <= STICKY_BOTTOM_THRESHOLD;
    shouldStickToBottomRef.current = isNearBottom;
    setShowJumpToLatest(!isNearBottom && messages.length > 0);

    if (panel.scrollTop <= LOAD_MORE_SCROLL_THRESHOLD && hasMoreBefore && !isLoadingOlder) {
      prependAdjustmentRef.current = {
        previousScrollHeight: panel.scrollHeight,
        previousScrollTop: panel.scrollTop,
      };
      void loadOlderMessages();
    }
  }, [hasMoreBefore, isLoadingOlder, loadOlderMessages, messages.length]);

  useEffect(() => {
    if (!sessionId) {
      if (messages.length > 0) {
        setMessages([]);
      }
      if (hasMoreBefore) {
        setHasMoreBefore(false);
      }
      if (isLoadingOlder) {
        setIsLoadingOlder(false);
      }
      if (olderError) {
        setOlderError(null);
      }
      if (showJumpToLatest) {
        setShowJumpToLatest(false);
      }
      return;
    }

    if (!latestPageQuery.data) {
      return;
    }

    const latestMessages = latestPageQuery.data.messages;
    const sessionChanged = lastSessionIdRef.current !== sessionId;
    if (sessionChanged) {
      if (!areSameMessageList(messages, latestMessages)) {
        setMessages(latestMessages);
      }
      setHasMoreBefore(latestPageQuery.data.has_more_before ?? false);
    } else {
      const mergedMessages = mergeLatestMessageWindow(messages, latestMessages);
      const latestWindowStart = latestMessages[0] ?? null;
      const retainsOlderHistory = latestWindowStart
        ? mergedMessages.some((message) => compareConversationMessages(message, latestWindowStart) < 0)
        : false;
      if (!areSameMessageList(messages, mergedMessages)) {
        setMessages(mergedMessages);
      }
      setHasMoreBefore(retainsOlderHistory ? hasMoreBefore : (latestPageQuery.data.has_more_before ?? false));
    }
    setOlderError(null);
  }, [hasMoreBefore, isLoadingOlder, latestPageQuery.data, messages, olderError, sessionId, showJumpToLatest]);

  useLayoutEffect(() => {
    const adjustment = prependAdjustmentRef.current;
    const panel = scrollRegionRef.current;
    if (!adjustment || !panel) {
      return;
    }

    panel.scrollTop = panel.scrollHeight - adjustment.previousScrollHeight + adjustment.previousScrollTop;
    prependAdjustmentRef.current = null;
  }, [messages.length]);

  useLayoutEffect(() => {
    const currentSessionId = sessionId ?? null;
    const newestMessageId = messages.at(-1)?.message_id ?? null;
    const sessionChanged = lastSessionIdRef.current !== currentSessionId;
    const newestMessageChanged = newestMessageId !== lastNewestMessageIdRef.current;

    lastSessionIdRef.current = currentSessionId;

    if (!currentSessionId) {
      lastNewestMessageIdRef.current = null;
      shouldStickToBottomRef.current = true;
      return;
    }

    if (prependAdjustmentRef.current) {
      lastNewestMessageIdRef.current = newestMessageId;
      return;
    }

    if (sessionChanged) {
      scrollToLatest();
      lastNewestMessageIdRef.current = newestMessageId;
      return;
    }

    if (!newestMessageChanged) {
      return;
    }

    if (shouldStickToBottomRef.current) {
      scrollToLatest();
    } else {
      setShowJumpToLatest(true);
    }
    lastNewestMessageIdRef.current = newestMessageId;
  }, [messages, scrollToLatest, sessionId]);

  return {
    messages,
    hasMoreBefore,
    isLoading: latestPageQuery.isPending && messages.length === 0,
    isLoadingOlder,
    error: olderError ?? (latestPageQuery.error instanceof Error ? latestPageQuery.error : null),
    scrollRegionRef,
    handleScroll,
    showJumpToLatest,
    scrollToLatest,
  };
}

function mergeTranscriptMessages(
  olderMessages: ConversationMessageItem[],
  currentMessages: ConversationMessageItem[],
): ConversationMessageItem[] {
  const byId = new Map<string, ConversationMessageItem>();
  for (const message of [...olderMessages, ...currentMessages]) {
    byId.set(message.message_id, message);
  }
  return [...byId.values()].sort(compareConversationMessages);
}

function mergeLatestMessageWindow(
  currentMessages: ConversationMessageItem[],
  latestMessages: ConversationMessageItem[],
): ConversationMessageItem[] {
  if (currentMessages.length === 0) {
    return latestMessages;
  }
  const latestWindowStart = latestMessages[0];
  const olderMessages = latestWindowStart
    ? currentMessages.filter((message) => compareConversationMessages(message, latestWindowStart) < 0)
    : currentMessages;
  return mergeTranscriptMessages(olderMessages, latestMessages);
}

function compareConversationMessages(
  left: ConversationMessageItem,
  right: ConversationMessageItem,
): number {
  return (
    Date.parse(left.created_at) - Date.parse(right.created_at) ||
    left.message_id.localeCompare(right.message_id)
  );
}

function areSameMessageList(
  left: ConversationMessageItem[],
  right: ConversationMessageItem[],
): boolean {
  if (left.length !== right.length) {
    return false;
  }
  return left.every((message, index) => message.message_id === right[index]?.message_id);
}
