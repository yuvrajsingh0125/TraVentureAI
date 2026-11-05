import React, { useState, useEffect, useCallback } from 'react';
import { SessionsSidebar } from './components/SessionsSidebar';
import { ChatPanel } from './components/ChatPanel';
import { ItineraryPanel } from './components/ItineraryPanel';
import { sendChat, fetchTrips, fetchTripDetail, deleteTrip } from './api';
import type { ChatMessage, Session, TripDetail, TripSummary, WorkspaceLayout } from './types';
import { 
  Columns2, 
  MessageSquare, 
  PanelLeft, 
  Luggage,
} from 'lucide-react';

const SESSIONS_STORAGE_KEY = 'traventure_sessions_v1';

function createInitialSession(): Session {
  const now = new Date().toISOString();
  return {
    id: `sess_${Date.now()}`,
    title: 'New Trip Plan',
    messages: [],
    activeTripId: null,
    createdAt: now,
    updatedAt: now,
  };
}

function loadSavedSessions(): Session[] {
  try {
    const raw = localStorage.getItem(SESSIONS_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed) && parsed.length > 0) {
        return parsed;
      }
    }
  } catch (e) {
    console.warn('Failed to load sessions from storage:', e);
  }
  return [createInitialSession()];
}

export const App: React.FC = () => {
  // Session State
  const [sessions, setSessions] = useState<Session[]>(loadSavedSessions);
  const [activeSessionId, setActiveSessionId] = useState<string>(() => sessions[0]?.id || `sess_${Date.now()}`);

  // Sidebar Collapse State
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState<boolean>(false);

  // Workspace View State ('split' | 'chat-only' | 'itinerary-only')
  const [layout, setLayout] = useState<WorkspaceLayout>('split');

  // Trips State
  const [trips, setTrips] = useState<TripSummary[]>([]);
  const [activeTripId, setActiveTripId] = useState<string | null>(null);
  const [activeTrip, setActiveTrip] = useState<TripDetail | null>(null);

  // Loading States
  const [isLoadingChat, setIsLoadingChat] = useState<boolean>(false);
  const [isLoadingTrips, setIsLoadingTrips] = useState<boolean>(false);
  const [isLoadingDetail, setIsLoadingDetail] = useState<boolean>(false);

  // Active Session
  const activeSession = sessions.find((s) => s.id === activeSessionId) || sessions[0];
  const messages = activeSession?.messages || [];

  // Persist sessions to localStorage
  useEffect(() => {
    try {
      localStorage.setItem(SESSIONS_STORAGE_KEY, JSON.stringify(sessions));
    } catch (e) {
      console.warn('Failed to persist sessions:', e);
    }
  }, [sessions]);

  // Load specific trip detail
  const selectTrip = useCallback(async (tripId: string) => {
    setActiveTripId(tripId);
    setIsLoadingDetail(true);

    // Also link activeTripId to active session
    setSessions((prev) =>
      prev.map((s) =>
        s.id === activeSessionId ? { ...s, activeTripId: tripId, updatedAt: new Date().toISOString() } : s
      )
    );

    try {
      const detail = await fetchTripDetail(tripId);
      setActiveTrip(detail);
    } catch (err) {
      console.error('Failed to load trip detail:', err);
    } finally {
      setIsLoadingDetail(false);
    }
  }, [activeSessionId]);

  // Fetch all trips and optionally select initial/newest
  const loadTrips = useCallback(async (preferredTripId?: string) => {
    setIsLoadingTrips(true);
    try {
      const list = await fetchTrips();
      setTrips(list);

      if (list.length > 0) {
        if (preferredTripId && list.some((t) => t._id === preferredTripId)) {
          await selectTrip(preferredTripId);
        } else if (activeTripId && list.some((t) => t._id === activeTripId)) {
          await selectTrip(activeTripId);
        } else {
          const latest = list[list.length - 1];
          await selectTrip(latest._id);
        }
      } else {
        setActiveTrip(null);
        setActiveTripId(null);
      }
    } catch (err) {
      console.error('Failed to fetch trips:', err);
    } finally {
      setIsLoadingTrips(false);
    }
  }, [activeTripId, selectTrip]);

  // Delete trip handler with adjacent reselection and session hygiene
  const handleDeleteTrip = useCallback(
    async (tripId: string) => {
      await deleteTrip(tripId);

      const remainingTrips = trips.filter((t) => t._id !== tripId);
      setTrips(remainingTrips);

      let nextActiveTripId: string | null = null;

      if (activeTripId === tripId) {
        if (remainingTrips.length > 0) {
          const deletedIndex = trips.findIndex((t) => t._id === tripId);
          const nextIndex = Math.min(Math.max(0, deletedIndex), remainingTrips.length - 1);
          nextActiveTripId = remainingTrips[nextIndex]._id;
          await selectTrip(nextActiveTripId);
        } else {
          setActiveTrip(null);
          setActiveTripId(null);
        }
      } else {
        nextActiveTripId = activeTripId;
      }

      setSessions((prev) =>
        prev.map((s) => {
          if (s.activeTripId === tripId) {
            return {
              ...s,
              activeTripId: s.id === activeSessionId ? nextActiveTripId : null,
              updatedAt: new Date().toISOString(),
            };
          }
          return s;
        })
      );
    },
    [activeTripId, activeSessionId, selectTrip, trips]
  );

  // Initial load
  useEffect(() => {
    loadTrips(activeSession?.activeTripId || undefined);
  }, []);

  // Session Handlers
  const handleNewSession = () => {
    const newSess = createInitialSession();
    setSessions((prev) => [newSess, ...prev]);
    setActiveSessionId(newSess.id);
    setLayout('split');
  };

  const handleSelectSession = (id: string) => {
    setActiveSessionId(id);
    const target = sessions.find((s) => s.id === id);
    if (target?.activeTripId) {
      selectTrip(target.activeTripId);
    }
  };

  const handleDeleteSession = (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const remaining = sessions.filter((s) => s.id !== id);
    if (remaining.length === 0) {
      const fresh = createInitialSession();
      setSessions([fresh]);
      setActiveSessionId(fresh.id);
    } else {
      setSessions(remaining);
      if (activeSessionId === id) {
        setActiveSessionId(remaining[0].id);
      }
    }
  };

  // Chat Submission Handler
  const handleSendMessage = async (text: string) => {
    const userMessage: ChatMessage = { role: 'user', content: text };
    const nextMessages = [...messages, userMessage];

    // Auto-update session title on first user turn
    const shouldRenameTitle =
      activeSession.title === 'New Trip Plan' && nextMessages.filter((m) => m.role === 'user').length === 1;
    const cleanTitle = shouldRenameTitle
      ? text.length > 30
        ? `${text.substring(0, 30)}...`
        : text
      : activeSession.title;

    setSessions((prev) =>
      prev.map((s) =>
        s.id === activeSessionId
          ? {
              ...s,
              title: cleanTitle,
              messages: nextMessages,
              updatedAt: new Date().toISOString(),
            }
          : s
      )
    );

    setIsLoadingChat(true);

    try {
      const previousTripCount = trips.length;
      const response = await sendChat(nextMessages, activeTripId);
      const assistantMessage: ChatMessage = {
        role: 'assistant',
        content: response.content,
      };

      const finalMessages = [...nextMessages, assistantMessage];
      setSessions((prev) =>
        prev.map((s) =>
          s.id === activeSessionId
            ? {
                ...s,
                messages: finalMessages,
                updatedAt: new Date().toISOString(),
              }
            : s
        )
      );

      // Re-sync trips and canvas
      const freshTrips = await fetchTrips();
      setTrips(freshTrips);

      if (freshTrips.length > previousTripCount) {
        const newestTrip = freshTrips[freshTrips.length - 1];
        await selectTrip(newestTrip._id);
      } else if (activeTripId) {
        await selectTrip(activeTripId);
      }
    } catch (err) {
      const errorMessage =
        err instanceof Error ? err.message : 'Unknown network error';
      setSessions((prev) =>
        prev.map((s) =>
          s.id === activeSessionId
            ? {
                ...s,
                messages: [
                  ...nextMessages,
                  {
                    role: 'assistant',
                    content: `⚠️ Failed to get response: ${errorMessage}. Ensure FastAPI is running on port 8000.`,
                  },
                ],
              }
            : s
        )
      );
    } finally {
      setIsLoadingChat(false);
      // Ensure canvas is re-synced with Atlas even if client experienced socket drops
      try {
        await loadTrips(activeTripId || undefined);
      } catch (e) {
        console.warn('Post-turn canvas sync failed:', e);
      }
    }
  };

  return (
    <div className="flex h-screen w-screen bg-stone-100 overflow-hidden text-stone-900 font-sans">
      {/* 1. Collapsible Sessions Sidebar */}
      <SessionsSidebar
        sessions={sessions}
        activeSessionId={activeSessionId}
        isCollapsed={isSidebarCollapsed}
        onToggleCollapse={() => setIsSidebarCollapsed((prev) => !prev)}
        onSelectSession={handleSelectSession}
        onNewSession={handleNewSession}
        onDeleteSession={handleDeleteSession}
      />

      {/* Main Container */}
      <div className="flex-1 flex flex-col h-full overflow-hidden">
        {/* Top Navbar */}
        <header className="h-14 bg-white border-b border-stone-200 px-5 flex items-center justify-between z-10 shrink-0">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setIsSidebarCollapsed((prev) => !prev)}
              className="p-1.5 rounded-lg border border-stone-200 hover:bg-stone-50 text-stone-600 transition-colors cursor-pointer"
              title="Toggle Sessions Sidebar"
            >
              <PanelLeft className="w-4 h-4" />
            </button>

            <div className="flex items-center gap-2">
              <span className="font-extrabold text-sm tracking-tight text-stone-900">
                TraVenture<span className="text-amber-600 font-bold ml-0.5">AI</span>
              </span>
              <span className="text-stone-300">/</span>
              <span className="text-xs font-semibold text-stone-600 truncate max-w-xs sm:max-w-md">
                {activeSession.title}
              </span>
            </div>
          </div>

          {/* Center/Right Layout View Toggles */}
          <div className="flex items-center gap-2">
            <div className="hidden sm:flex items-center bg-stone-100 p-1 rounded-xl border border-stone-200 text-xs">
              <button
                type="button"
                onClick={() => setLayout('split')}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg font-semibold transition-all cursor-pointer ${
                  layout === 'split'
                    ? 'bg-white text-stone-900 shadow-2xs'
                    : 'text-stone-500 hover:text-stone-800'
                }`}
                title="Split View (Chat & Canvas)"
              >
                <Columns2 className="w-3.5 h-3.5" />
                <span>Split</span>
              </button>

              <button
                type="button"
                onClick={() => setLayout('chat-only')}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg font-semibold transition-all cursor-pointer ${
                  layout === 'chat-only'
                    ? 'bg-white text-stone-900 shadow-2xs'
                    : 'text-stone-500 hover:text-stone-800'
                }`}
                title="Focus on Chat"
              >
                <MessageSquare className="w-3.5 h-3.5" />
                <span>Chat</span>
              </button>

              <button
                type="button"
                onClick={() => setLayout('itinerary-only')}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg font-semibold transition-all cursor-pointer ${
                  layout === 'itinerary-only'
                    ? 'bg-white text-stone-900 shadow-2xs'
                    : 'text-stone-500 hover:text-stone-800'
                }`}
                title="Focus on Itinerary Canvas"
              >
                <Luggage className="w-3.5 h-3.5" />
                <span>Canvas</span>
              </button>
            </div>

            <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200/80 text-emerald-800 text-[11px] font-semibold">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
              <span className="hidden md:inline">Atlas Synced</span>
            </div>
          </div>
        </header>

        {/* Workspace Canvas (Split / Single) */}
        <main className="flex-1 flex flex-col md:flex-row overflow-hidden">
          {/* Chat Panel */}
          {(layout === 'split' || layout === 'chat-only') && (
            <section
              className={`h-full transition-all duration-200 ${
                layout === 'chat-only'
                  ? 'w-full'
                  : 'w-full md:w-[42%] lg:w-[40%] xl:w-[38%] shrink-0'
              }`}
            >
              <ChatPanel
                messages={messages}
                isLoading={isLoadingChat}
                onSendMessage={handleSendMessage}
                onFocusItinerary={
                  layout === 'split' ? () => setLayout('itinerary-only') : undefined
                }
              />
            </section>
          )}

          {/* Itinerary Canvas Panel */}
          {(layout === 'split' || layout === 'itinerary-only') && (
            <section
              className={`h-full transition-all duration-200 ${
                layout === 'itinerary-only'
                  ? 'w-full'
                  : 'w-full md:w-[58%] lg:w-[60%] xl:w-[62%]'
              }`}
            >
              <ItineraryPanel
                trips={trips}
                activeTrip={activeTrip}
                activeTripId={activeTripId}
                isLoadingTrips={isLoadingTrips}
                isLoadingDetail={isLoadingDetail}
                isExpandedFull={layout === 'itinerary-only'}
                onToggleExpandFull={() =>
                  setLayout((prev) => (prev === 'itinerary-only' ? 'split' : 'itinerary-only'))
                }
                onSelectTrip={selectTrip}
                onRefresh={() => loadTrips(activeTripId || undefined)}
                onDeleteTrip={handleDeleteTrip}
              />
            </section>
          )}
        </main>
      </div>
    </div>
  );
};

export default App;
