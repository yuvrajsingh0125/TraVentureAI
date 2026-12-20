import React, { useEffect, useRef, useState } from 'react';
import { sendChat } from './api';
import { ChatPanel } from './components/ChatPanel';
import type { ChatMessage, UserLocation } from './types';

const DEFAULT_DEV_ORIGINS = [
  'http://localhost:4200',
  'http://127.0.0.1:4200',
  'http://localhost:5000',
  'http://127.0.0.1:5000',
];

function buildAllowedParentOrigins(): Set<string> {
  const envRaw = (import.meta.env.VITE_ALLOWED_PARENT_ORIGINS as string | undefined) || '';
  const configured = envRaw
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
  const origins = new Set(configured.length > 0 ? configured : DEFAULT_DEV_ORIGINS);
  if (typeof window !== 'undefined' && window.location?.origin) {
    origins.add(window.location.origin);
  }
  return origins;
}

const ALLOWED_PARENT_ORIGINS = buildAllowedParentOrigins();

function isAllowedOrigin(origin: string): boolean {
  return Boolean(origin) && ALLOWED_PARENT_ORIGINS.has(origin);
}

function getInitialEmbedParams(): { tripId: string | null; singleTripMode: boolean } {
  const params = new URLSearchParams(window.location.search);
  const rawTripId = params.get('tripId');
  const tripId = rawTripId && rawTripId !== 'new' ? rawTripId : null;
  const rawSingle = params.get('singleTripMode');
  const singleTripMode = rawSingle === '1' || rawSingle === 'true';
  return { tripId, singleTripMode };
}

function chatStorageKey(userId: string | null, tripId: string | null): string {
  return `traventure_chat:${userId || 'anon'}:${tripId || 'new'}`;
}

function loadChatHistory(userId: string | null, tripId: string | null): ChatMessage[] {
  try {
    const raw = localStorage.getItem(chatStorageKey(userId, tripId));
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) {
        return parsed;
      }
    }
  } catch {
    // Ignore storage parse errors
  }
  return [];
}

function saveChatHistory(userId: string | null, tripId: string | null, msgs: ChatMessage[]): void {
  try {
    localStorage.setItem(chatStorageKey(userId, tripId), JSON.stringify(msgs));
  } catch {
    // Ignore storage quota errors
  }
}

interface AuthMessagePayload {
  type?: string;
  token?: string;
  apiBase?: string;
  tripId?: string | null;
  userId?: string | null;
  singleTripMode?: boolean;
}

export const EmbedChatApp: React.FC = () => {
  const initialParams = getInitialEmbedParams();
  const [activeTripId, setActiveTripId] = useState<string | null>(initialParams.tripId);
  const [singleTripMode, setSingleTripMode] = useState<boolean>(initialParams.singleTripMode);
  const [authToken, setAuthToken] = useState<string | null>(null);
  const [apiBase, setApiBase] = useState<string>('');
  const [userId, setUserId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>(() =>
    loadChatHistory(null, initialParams.tripId)
  );
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [userLocation, setUserLocation] = useState<UserLocation | null>(null);

  const parentOriginRef = useRef<string | null>(null);

  useEffect(() => {
    const handleMessage = (event: MessageEvent) => {
      if (window.parent !== window && event.source !== window.parent) {
        return;
      }
      if (!isAllowedOrigin(event.origin)) {
        return;
      }
      const data = event.data as AuthMessagePayload | null;
      if (!data || data.type !== 'TRAVENTURE_AUTH') {
        return;
      }

      parentOriginRef.current = event.origin;
      const resolvedTripId = data.tripId && data.tripId !== 'new' ? data.tripId : null;
      const resolvedUserId = data.userId || null;

      setAuthToken(data.token || null);
      if (typeof data.apiBase === 'string') {
        setApiBase(data.apiBase);
      }
      setUserId(resolvedUserId);
      setActiveTripId(resolvedTripId);
      if (typeof data.singleTripMode === 'boolean') {
        setSingleTripMode(data.singleTripMode);
      }
      setMessages(loadChatHistory(resolvedUserId, resolvedTripId));
    };

    window.addEventListener('message', handleMessage);

    if (window.parent && window.parent !== window) {
      let readyTargetOrigin = '*';
      try {
        if (document.referrer) {
          const refOrigin = new URL(document.referrer).origin;
          if (isAllowedOrigin(refOrigin)) {
            readyTargetOrigin = refOrigin;
          }
        }
      } catch {
        // Use '*' fallback only for the non-sensitive READY signal
      }
      window.parent.postMessage({ type: 'TRAVENTURE_CHAT_READY' }, readyTargetOrigin);
    }

    return () => {
      window.removeEventListener('message', handleMessage);
    };
  }, []);

  const handleSendMessage = async (text: string) => {
    const userMessage: ChatMessage = { role: 'user', content: text };
    const nextMessages = [...messages, userMessage];

    if (!authToken) {
      const authPromptMessages: ChatMessage[] = [
        ...nextMessages,
        {
          role: 'assistant',
          content: 'Please sign in via the parent workspace to chat with TraVenture Agent.',
        },
      ];
      setMessages(authPromptMessages);
      return;
    }

    setMessages(nextMessages);
    saveChatHistory(userId, activeTripId, nextMessages);
    setIsLoading(true);

    try {
      const response = await sendChat(nextMessages, activeTripId, userLocation, {
        apiBaseOverride: apiBase,
        authToken,
      });
      const finalMessages: ChatMessage[] = [
        ...nextMessages,
        { role: 'assistant', content: response.content },
      ];
      const resolvedTripId = response.active_trip_id || activeTripId;

      saveChatHistory(userId, resolvedTripId, finalMessages);
      setMessages(finalMessages);
      if (resolvedTripId !== activeTripId) {
        setActiveTripId(resolvedTripId);
      }

      if (
        response.active_trip_id &&
        parentOriginRef.current &&
        window.parent &&
        window.parent !== window
      ) {
        window.parent.postMessage(
          { type: 'TRAVENTURE_TRIP_UPDATED', tripId: response.active_trip_id },
          parentOriginRef.current
        );
      }
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : 'Unknown network error';
      const errorMessages: ChatMessage[] = [
        ...nextMessages,
        {
          role: 'assistant',
          content: `⚠️ Failed to get response: ${errorMessage}`,
        },
      ];
      saveChatHistory(userId, activeTripId, errorMessages);
      setMessages(errorMessages);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="h-screen w-screen overflow-hidden bg-white">
      <ChatPanel
        messages={messages}
        isLoading={isLoading}
        userLocation={userLocation}
        onUserLocationChange={setUserLocation}
        onSendMessage={handleSendMessage}
        singleTripMode={singleTripMode}
      />
    </div>
  );
};

export default EmbedChatApp;
