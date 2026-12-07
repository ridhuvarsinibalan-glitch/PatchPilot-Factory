/**
 * Real-Time W3C Server-Sent Events (SSE) client for PatchPilot Factory.
 * Connects to GET /api/workflows/{workflow_id}/events/stream with Last-Event-ID / after_id replay,
 * named-event listeners matching backend/app/services/event_bus.py, deduplication,
 * safe reconnect with backoff, and unmount cleanup.
 */

import type { EventDTO } from '../types/factory';
import { getApiBaseUrl } from './apiClient';

export const CANONICAL_SSE_EVENTS = [
  'project.created',
  'workflow.created',
  'workflow.started',
  'workflow.stage_changed',
  'agent.started',
  'agent.progress',
  'agent.completed',
  'agent.failed',
  'testing.started',
  'testing.completed',
  'debugging.started',
  'debugging.completed',
  'approval.requested',
  'approval.resolved',
  'approval.expired',
  'workflow.completed',
  'workflow.failed',
  'workflow.cancelled',
] as const;

export const TERMINAL_SSE_EVENTS = new Set<string>([
  'workflow.completed',
  'workflow.failed',
  'workflow.cancelled',
]);

export type SseConnectionState =
  | 'idle'
  | 'connecting'
  | 'open'
  | 'reconnecting'
  | 'closed'
  | 'error';

export interface SseSubscriptionOptions {
  baseUrl?: string;
  initialAfterId?: number;
  maxReconnectAttempts?: number;
  onEvent: (event: EventDTO) => void;
  onStateChange?: (state: SseConnectionState) => void;
  onReconnect?: () => void;
  onTerminal?: (event: EventDTO) => void;
  onError?: (message: string) => void;
}

export interface SseSubscriptionHandle {
  close: () => void;
  getLastEventId: () => number;
}

export function subscribeWorkflowEvents(
  workflowId: string,
  options: SseSubscriptionOptions
): SseSubscriptionHandle {
  let closed = false;
  let source: EventSource | null = null;
  let reconnectTimer: number | null = null;
  let reconnectAttempts = 0;
  let lastSeenId = Math.max(0, options.initialAfterId ?? 0);
  const seenIds = new Set<number>();
  const maxReconnects = options.maxReconnectAttempts ?? 5;
  const baseUrl = (options.baseUrl ?? getApiBaseUrl()).replace(/\/+$/, '');

  const clearReconnectTimer = () => {
    if (reconnectTimer !== null) {
      window.clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
  };

  const cleanupSource = () => {
    if (source) {
      source.close();
      source = null;
    }
  };

  const connect = (isReconnect: boolean) => {
    if (closed) return;
    cleanupSource();

    options.onStateChange?.(isReconnect ? 'reconnecting' : 'connecting');
    const url = `${baseUrl}/api/workflows/${encodeURIComponent(workflowId)}/events/stream?after_id=${lastSeenId}`;
    const es = new EventSource(url);
    source = es;

    es.onopen = () => {
      if (closed) return;
      const wasReconnect = reconnectAttempts > 0;
      reconnectAttempts = 0;
      options.onStateChange?.('open');
      if (wasReconnect) {
        options.onReconnect?.();
      }
    };

    const handleIncoming = (rawEvent: MessageEvent) => {
      if (closed) return;
      try {
        const parsed = JSON.parse(rawEvent.data) as EventDTO;
        const numericId =
          typeof parsed.id === 'number'
            ? parsed.id
            : rawEvent.lastEventId
            ? Number(rawEvent.lastEventId)
            : 0;

        if (numericId > 0) {
          if (seenIds.has(numericId) || numericId <= lastSeenId) {
            return;
          }
          seenIds.add(numericId);
          lastSeenId = numericId;
        }

        options.onEvent(parsed);

        const eventName = parsed.sse_event ?? rawEvent.type;
        if (TERMINAL_SSE_EVENTS.has(eventName) || TERMINAL_SSE_EVENTS.has(parsed.event_type)) {
          closed = true;
          clearReconnectTimer();
          cleanupSource();
          options.onStateChange?.('closed');
          options.onTerminal?.(parsed);
        }
      } catch {
        // Ignore malformed frame payload without crashing UI
      }
    };

    for (const evtName of CANONICAL_SSE_EVENTS) {
      es.addEventListener(evtName, handleIncoming as EventListener);
    }
    es.onmessage = handleIncoming;

    es.onerror = () => {
      if (closed) return;
      cleanupSource();
      if (reconnectAttempts >= maxReconnects) {
        options.onStateChange?.('error');
        options.onError?.('Live SSE stream disconnected after maximum retry attempts.');
        return;
      }
      reconnectAttempts += 1;
      options.onStateChange?.('reconnecting');
      const delayMs = Math.min(1000 * 2 ** (reconnectAttempts - 1), 8000);
      clearReconnectTimer();
      reconnectTimer = window.setTimeout(() => {
        connect(true);
      }, delayMs);
    };
  };

  connect(false);

  return {
    close: () => {
      closed = true;
      clearReconnectTimer();
      cleanupSource();
      options.onStateChange?.('closed');
    },
    getLastEventId: () => lastSeenId,
  };
}
