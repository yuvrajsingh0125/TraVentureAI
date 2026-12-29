import React, { useState, useEffect, useCallback, useRef } from 'react';
import { SessionsSidebar } from './components/SessionsSidebar';
import { ChatPanel } from './components/ChatPanel';
import { ItineraryPanel } from './components/ItineraryPanel';
import { AuthScreen } from './components/AuthScreen';
import { WeatherQuickCheck } from './components/WeatherQuickCheck';
import {
  clearClientGeoCache,
  deleteSession,
  deleteTrip,
  fetchSessions,
  fetchTripDetail,
  fetchTrips,
  logoutUser,
  refreshSession,
  saveSession,
  sendChat,
  setAccessToken,
  setOnUnauthorized,
  updateTripPlan,
} from './api';
import type {
  AuthUser,
  ChatMessage,
  DayPlan,
  MobileTab,
  Session,
  TripDetail,
  TripSummary,
  UserLocation,
  WorkspaceLayout,
} from './types';
import {
  CloudSun,
  Columns2,
  Compass,
  Download,
  LogOut,
  Luggage,
  Map as MapIcon,
  Menu,
  MessageSquare,
  PanelLeft,
  WifiOff,
} from 'lucide-react';

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed'; platform: string }>;
}

const OfflineBanner: React.FC = () => (
  <div
    role="status"
    className="no-print shrink-0 bg-amber-50 border-b border-amber-200 px-3 md:px-5 py-1.5 text-amber-900 text-[11px] flex items-center gap-2"
  >
    <WifiOff className="w-3.5 h-3.5 text-amber-700 shrink-0" />
    <span className="truncate font-medium">
      Offline — cached shell, local chats &amp; saved trip snapshots stay available (read-only); AI chat, edits, map tiles &amp; live weather need a connection.
    </span>
  </div>
);

function sessionsStorageKey(userId: string): string {
  return `traventure_sessions:${userId}`;
}

function activeSessionStorageKey(userId: string): string {
  return `traventure_active_session:${userId}`;
}

function tripsStorageKey(userId: string): string {
  return `traventure_trips:${userId}`;
}

function tripDetailsStorageKey(userId: string): string {
  return `traventure_trip_details:${userId}`;
}

function clearUserBrowserStorage(userId?: string): void {
  try {
    if (userId) {
      localStorage.removeItem(sessionsStorageKey(userId));
      localStorage.removeItem(activeSessionStorageKey(userId));
      localStorage.removeItem(tripsStorageKey(userId));
      localStorage.removeItem(tripDetailsStorageKey(userId));
    }
    localStorage.removeItem('traventure_sessions');
    localStorage.removeItem('traventure_sessions_v1');
    localStorage.removeItem('traventure_active_session');
  } catch {
    // Ignore storage errors
  }
}

function loadSavedTrips(userId: string): TripSummary[] {
  try {
    const raw = localStorage.getItem(tripsStorageKey(userId));
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) return parsed;
    }
  } catch (e) {
    console.warn('Failed to load cached trips:', e);
  }
  return [];
}

function loadSavedTripDetailsMap(userId: string): Record<string, TripDetail> {
  try {
    const raw = localStorage.getItem(tripDetailsStorageKey(userId));
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
        return parsed as Record<string, TripDetail>;
      }
    }
  } catch (e) {
    console.warn('Failed to load cached trip details:', e);
  }
  return {};
}

function loadSavedTripDetail(userId: string, tripId: string | null | undefined): TripDetail | null {
  if (!tripId) return null;
  return loadSavedTripDetailsMap(userId)[tripId] || null;
}

function saveTripsSnapshot(userId: string, list: TripSummary[]): void {
  try {
    localStorage.setItem(tripsStorageKey(userId), JSON.stringify(list));
    const validIds = new Set(list.map((t) => t._id));
    const details = loadSavedTripDetailsMap(userId);
    const pruned: Record<string, TripDetail> = {};
    for (const [id, detail] of Object.entries(details)) {
      if (validIds.has(id)) pruned[id] = detail;
    }
    localStorage.setItem(tripDetailsStorageKey(userId), JSON.stringify(pruned));
  } catch (e) {
    console.warn('Failed to save cached trips snapshot:', e);
  }
}

function saveTripDetailSnapshot(userId: string, detail: TripDetail): void {
  try {
    const details = loadSavedTripDetailsMap(userId);
    details[detail._id] = detail;
    localStorage.setItem(tripDetailsStorageKey(userId), JSON.stringify(details));
  } catch (e) {
    console.warn('Failed to save cached trip detail:', e);
  }
}

function removeTripSnapshot(userId: string, tripId: string): void {
  try {
    const nextList = loadSavedTrips(userId).filter((t) => t._id !== tripId);
    saveTripsSnapshot(userId, nextList);
  } catch {
    // Ignore storage cleanup errors
  }
}

function createInitialSession(): Session {
  const now = new Date().toISOString();
  return {
    id: `sess_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`,
    title: 'New Trip Plan',
    messages: [],
    activeTripId: null,
    createdAt: now,
    updatedAt: now,
  };
}

function loadSavedSessions(userId: string): Session[] {
  try {
    const raw = localStorage.getItem(sessionsStorageKey(userId));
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

function loadSavedActiveSessionId(userId: string, initialSessions: Session[]): string {
  try {
    const savedId = localStorage.getItem(activeSessionStorageKey(userId));
    if (savedId && initialSessions.some((s) => s.id === savedId)) {
      return savedId;
    }
  } catch (e) {
    console.warn('Failed to load active session ID from storage:', e);
  }
  return initialSessions[0]?.id || `sess_${Date.now()}`;
}

interface WorkspaceProps {
  user: AuthUser;
  onSignOut: () => Promise<void>;
  isOnline: boolean;
  canInstall: boolean;
  onInstall: () => Promise<void>;
}

const AuthenticatedWorkspace: React.FC<WorkspaceProps> = ({
  user,
  onSignOut,
  isOnline,
  canInstall,
  onInstall,
}) => {
  const [sessions, setSessions] = useState<Session[]>(() => loadSavedSessions(user.id));
  const [activeSessionId, setActiveSessionId] = useState<string>(() =>
    loadSavedActiveSessionId(user.id, loadSavedSessions(user.id))
  );
  const [syncStatus, setSyncStatus] = useState<'synced' | 'syncing' | 'offline'>('synced');

  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState<boolean>(false);
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState<boolean>(false);
  const [layout, setLayout] = useState<WorkspaceLayout>('split');
  const [mobileTab, setMobileTab] = useState<MobileTab>('chat');
  const [itineraryViewMode, setItineraryViewMode] = useState<'timeline' | 'map'>('timeline');
  const [isWeatherOpen, setIsWeatherOpen] = useState<boolean>(false);

  const [trips, setTrips] = useState<TripSummary[]>(() => loadSavedTrips(user.id));
  const [activeTripId, setActiveTripId] = useState<string | null>(() => {
    const savedSessions = loadSavedSessions(user.id);
    const savedSessId = loadSavedActiveSessionId(user.id, savedSessions);
    const target = savedSessions.find((s) => s.id === savedSessId) || savedSessions[0];
    return target?.activeTripId || null;
  });
  const [activeTrip, setActiveTrip] = useState<TripDetail | null>(() => {
    const savedSessions = loadSavedSessions(user.id);
    const savedSessId = loadSavedActiveSessionId(user.id, savedSessions);
    const target = savedSessions.find((s) => s.id === savedSessId) || savedSessions[0];
    return loadSavedTripDetail(user.id, target?.activeTripId);
  });

  const [isLoadingChat, setIsLoadingChat] = useState<boolean>(false);
  const [isLoadingTrips, setIsLoadingTrips] = useState<boolean>(false);
  const [isLoadingDetail, setIsLoadingDetail] = useState<boolean>(false);
  const [userLocation, setUserLocation] = useState<UserLocation | null>(null);

  const activeSession = sessions.find((s) => s.id === activeSessionId) || sessions[0];
  const messages = activeSession?.messages || [];
  const activeSessionIdRef = useRef<string>(activeSessionId);
  useEffect(() => {
    activeSessionIdRef.current = activeSessionId;
  }, [activeSessionId]);

  useEffect(() => {
    if (!isWeatherOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setIsWeatherOpen(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isWeatherOpen]);

  useEffect(() => {
    try {
      localStorage.setItem(sessionsStorageKey(user.id), JSON.stringify(sessions));
    } catch (e) {
      console.warn('Failed to persist sessions:', e);
    }
  }, [sessions, user.id]);

  useEffect(() => {
    try {
      if (activeSessionId) {
        localStorage.setItem(activeSessionStorageKey(user.id), activeSessionId);
      }
    } catch (e) {
      console.warn('Failed to persist active session ID:', e);
    }
  }, [activeSessionId, user.id]);

  const persistSessionRemote = useCallback(async (session: Session) => {
    try {
      await saveSession(session);
      setSyncStatus('synced');
    } catch (err) {
      console.warn(`Failed to persist session ${session.id} to remote:`, err);
      setSyncStatus('offline');
    }
  }, []);

  const selectTrip = useCallback(
    async (tripId: string, linkToSession: boolean = false) => {
      setActiveTripId(tripId);
      setIsLoadingDetail(true);

      if (linkToSession) {
        const currentSessionId = activeSessionIdRef.current;
        const nowIso = new Date().toISOString();
        setSessions((prev) =>
          prev.map((s) => {
            if (s.id === currentSessionId && s.activeTripId !== tripId) {
              const updated = { ...s, activeTripId: tripId, updatedAt: nowIso };
              persistSessionRemote(updated);
              return updated;
            }
            return s;
          })
        );
      }

      const cachedDetail = loadSavedTripDetail(user.id, tripId);
      if (cachedDetail) {
        setActiveTrip(cachedDetail);
      } else {
        setActiveTrip((prev) => (prev?._id === tripId ? prev : null));
      }

      if (!navigator.onLine) {
        setIsLoadingDetail(false);
        return;
      }

      try {
        const detail = await fetchTripDetail(tripId);
        setActiveTrip(detail);
        saveTripDetailSnapshot(user.id, detail);
      } catch (err) {
        if (!cachedDetail) {
          console.error('Failed to load trip detail:', err);
        } else {
          setSyncStatus('offline');
        }
      } finally {
        setIsLoadingDetail(false);
      }
    },
    [persistSessionRemote, user.id]
  );

  const loadTrips = useCallback(
    async (preferredTripId?: string | null) => {
      setIsLoadingTrips(true);
      try {
        const list = await fetchTrips();
        setTrips(list);
        saveTripsSnapshot(user.id, list);

        if (preferredTripId && list.some((t) => t._id === preferredTripId)) {
          await selectTrip(preferredTripId, false);
        } else {
          setActiveTrip(null);
          setActiveTripId(null);
        }
      } catch (err) {
        console.warn('Failed to fetch trips, using user-scoped offline snapshot:', err);
        const cachedList = loadSavedTrips(user.id);
        setTrips(cachedList);
        setSyncStatus('offline');
        if (preferredTripId && cachedList.some((t) => t._id === preferredTripId)) {
          await selectTrip(preferredTripId, false);
        }
      } finally {
        setIsLoadingTrips(false);
      }
    },
    [selectTrip, user.id]
  );

  const handleDeleteTrip = useCallback(
    async (tripId: string) => {
      await deleteTrip(tripId);
      removeTripSnapshot(user.id, tripId);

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
            const updated = {
              ...s,
              activeTripId: s.id === activeSessionId ? nextActiveTripId : null,
              updatedAt: new Date().toISOString(),
            };
            persistSessionRemote(updated);
            return updated;
          }
          return s;
        })
      );
    },
    [activeTripId, activeSessionId, selectTrip, trips, persistSessionRemote, user.id]
  );

  const handleUpdateTripPlan = useCallback(
    async (tripId: string, updatedPlan: DayPlan[]) => {
      const savedTrip = await updateTripPlan(tripId, updatedPlan);
      saveTripDetailSnapshot(user.id, savedTrip);
      if (activeTripId === tripId) {
        setActiveTrip(savedTrip);
      }
    },
    [activeTripId, user.id]
  );

  useEffect(() => {
    let isMounted = true;

    async function syncInitialSessionsAndTrips() {
      let resolvedTripId: string | undefined = activeSession?.activeTripId || undefined;
      try {
        setSyncStatus('syncing');
        const remoteSessions = await fetchSessions();
        if (!isMounted) return;

        if (Array.isArray(remoteSessions) && remoteSessions.length > 0) {
          setSessions(remoteSessions);
          try {
            localStorage.setItem(sessionsStorageKey(user.id), JSON.stringify(remoteSessions));
          } catch (e) {
            console.warn('Failed to mirror remote sessions to localStorage:', e);
          }

          const savedActiveId = localStorage.getItem(activeSessionStorageKey(user.id));
          const targetSession =
            (savedActiveId && remoteSessions.find((s) => s.id === savedActiveId)) ||
            remoteSessions[0];
          activeSessionIdRef.current = targetSession.id;
          setActiveSessionId(targetSession.id);
          resolvedTripId = targetSession.activeTripId || undefined;
          setSyncStatus('synced');
        } else {
          const local = loadSavedSessions(user.id);
          if (local.length > 0) {
            try {
              await saveSession(local[0]);
            } catch (err) {
              console.warn('Failed to seed initial session to remote:', err);
            }
          }
          resolvedTripId = local[0]?.activeTripId || undefined;
          setSyncStatus('synced');
        }
      } catch (err) {
        console.warn('Failed to fetch remote sessions, falling back to localStorage:', err);
        setSyncStatus('offline');
      }

      if (isMounted) {
        await loadTrips(resolvedTripId);
      }
    }

    syncInitialSessionsAndTrips();

    return () => {
      isMounted = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user.id]);

  const handleNewSession = () => {
    const newSess = createInitialSession();
    activeSessionIdRef.current = newSess.id;
    setSessions((prev) => [newSess, ...prev]);
    setActiveSessionId(newSess.id);
    setActiveTripId(null);
    setActiveTrip(null);
    setLayout('split');
    persistSessionRemote(newSess);
  };

  const handleSelectSession = (id: string) => {
    activeSessionIdRef.current = id;
    setActiveSessionId(id);
    const target = sessions.find((s) => s.id === id);
    if (target?.activeTripId) {
      void selectTrip(target.activeTripId, false);
    } else {
      setActiveTripId(null);
      setActiveTrip(null);
    }
  };

  const handleDeleteSession = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    const remaining = sessions.filter((s) => s.id !== id);
    if (remaining.length === 0) {
      const fresh = createInitialSession();
      activeSessionIdRef.current = fresh.id;
      setSessions([fresh]);
      setActiveSessionId(fresh.id);
      setActiveTripId(null);
      setActiveTrip(null);
      persistSessionRemote(fresh);
    } else {
      setSessions(remaining);
      if (activeSessionId === id) {
        const target = remaining[0];
        activeSessionIdRef.current = target.id;
        setActiveSessionId(target.id);
        if (target.activeTripId) {
          void selectTrip(target.activeTripId, false);
        } else {
          setActiveTripId(null);
          setActiveTrip(null);
        }
      }
    }

    try {
      await deleteSession(id);
    } catch (err) {
      console.warn(`Failed to delete session ${id} from server:`, err);
    }
  };

  const handleSendMessage = async (text: string) => {
    const userMessage: ChatMessage = { role: 'user', content: text };
    const nextMessages = [...messages, userMessage];

    const shouldRenameTitle =
      activeSession.title === 'New Trip Plan' && nextMessages.filter((m) => m.role === 'user').length === 1;
    const cleanTitle = shouldRenameTitle
      ? text.length > 30
        ? `${text.substring(0, 30)}...`
        : text
      : activeSession.title;

    const userUpdatedSession: Session = {
      ...activeSession,
      title: cleanTitle,
      messages: nextMessages,
      updatedAt: new Date().toISOString(),
    };

    setSessions((prev) =>
      prev.map((s) => (s.id === activeSessionId ? userUpdatedSession : s))
    );
    persistSessionRemote(userUpdatedSession);

    setIsLoadingChat(true);
    let resolvedTripId: string | null = activeSession.activeTripId ?? activeTripId;

    try {
      const previousTripCount = trips.length;
      const response = await sendChat(nextMessages, activeTripId, userLocation);
      const assistantMessage: ChatMessage = {
        role: 'assistant',
        content: response.content,
      };

      const freshTrips = await fetchTrips();
      setTrips(freshTrips);

      if (response.active_trip_id && freshTrips.some((t) => t._id === response.active_trip_id)) {
        resolvedTripId = response.active_trip_id;
      } else if (freshTrips.length > previousTripCount) {
        resolvedTripId = freshTrips[freshTrips.length - 1]._id;
      }

      const finalMessages = [...nextMessages, assistantMessage];
      const assistantUpdatedSession: Session = {
        ...userUpdatedSession,
        activeTripId: resolvedTripId ?? userUpdatedSession.activeTripId,
        messages: finalMessages,
        updatedAt: new Date().toISOString(),
      };

      setSessions((prev) =>
        prev.map((s) => (s.id === activeSessionId ? assistantUpdatedSession : s))
      );
      persistSessionRemote(assistantUpdatedSession);

      if (resolvedTripId) {
        await selectTrip(resolvedTripId, false);
      }
    } catch (err) {
      const errorMessage =
        err instanceof Error ? err.message : 'Unknown network error';
      const errorUpdatedSession: Session = {
        ...userUpdatedSession,
        messages: [
          ...nextMessages,
          {
            role: 'assistant',
            content: `⚠️ Failed to get response: ${errorMessage}.`,
          },
        ],
        updatedAt: new Date().toISOString(),
      };

      setSessions((prev) =>
        prev.map((s) => (s.id === activeSessionId ? errorUpdatedSession : s))
      );
      persistSessionRemote(errorUpdatedSession);
    } finally {
      setIsLoadingChat(false);
      try {
        await loadTrips(resolvedTripId);
      } catch (e) {
        console.warn('Post-turn canvas sync failed:', e);
      }
    }
  };

  return (
    <div className="flex h-dvh w-screen bg-stone-100 overflow-hidden text-stone-900 font-sans">
      <SessionsSidebar
        trips={trips}
        activeTripId={activeTripId}
        onSelectTrip={(id) => {
          if (layout === 'chat-only') {
            setLayout('split');
          }
          setItineraryViewMode('timeline');
          setMobileTab('itinerary');
          void selectTrip(id, false);
        }}
        sessions={sessions}
        activeSessionId={activeSessionId}
        isCollapsed={isSidebarCollapsed}
        onToggleCollapse={() => setIsSidebarCollapsed((prev) => !prev)}
        isMobileOpen={isMobileSidebarOpen}
        onCloseMobile={() => setIsMobileSidebarOpen(false)}
        onSelectSession={(id) => {
          setMobileTab('chat');
          handleSelectSession(id);
        }}
        onNewSession={() => {
          setMobileTab('chat');
          handleNewSession();
        }}
        onDeleteSession={handleDeleteSession}
      />

      <div className="flex-1 flex flex-col h-full overflow-hidden relative">
        <header className="traventure-top-nav h-14 bg-white border-b border-stone-200 px-3 md:px-5 flex items-center justify-between gap-2 z-10 shrink-0">
          <div className="flex items-center gap-2 md:gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setIsMobileSidebarOpen(true)}
              className="md:hidden p-1.5 rounded-lg border border-stone-200 hover:bg-stone-50 text-stone-600 transition-colors cursor-pointer shrink-0"
              aria-label="Open navigation menu"
              title="Open Trips & Chats"
            >
              <Menu className="w-4 h-4" />
            </button>

            <button
              type="button"
              onClick={() => setIsSidebarCollapsed((prev) => !prev)}
              className="hidden md:inline-flex p-1.5 rounded-lg border border-stone-200 hover:bg-stone-50 text-stone-600 transition-colors cursor-pointer shrink-0"
              title="Toggle Sessions Sidebar"
            >
              <PanelLeft className="w-4 h-4" />
            </button>

            <div className="flex items-center gap-1.5 md:gap-2 min-w-0">
              <span className="font-extrabold text-sm tracking-tight text-stone-900 shrink-0">
                TraVenture<span className="text-amber-600 font-bold ml-0.5">AI</span>
              </span>
              <span className="text-stone-300 shrink-0">/</span>
              <span className="text-xs font-semibold text-stone-600 truncate max-w-[110px] sm:max-w-xs md:max-w-md">
                {activeSession.title}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-1.5 md:gap-2 shrink-0">
            {canInstall && (
              <button
                type="button"
                onClick={() => void onInstall()}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-amber-500 hover:bg-amber-400 text-stone-950 text-xs font-semibold transition-colors shadow-2xs cursor-pointer"
                title="Install TraVenture app"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Install</span>
              </button>
            )}

            <button
              type="button"
              onClick={() => setIsWeatherOpen((prev) => !prev)}
              aria-expanded={isWeatherOpen}
              className={`hidden md:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-xs font-semibold transition-colors cursor-pointer ${
                isWeatherOpen
                  ? 'bg-amber-50 border-amber-300 text-amber-900'
                  : 'border-stone-200 hover:bg-stone-50 text-stone-700'
              }`}
              title="Quick-check destination weather"
            >
              <CloudSun className="w-3.5 h-3.5 text-amber-600" />
              <span>Weather</span>
            </button>

            <div className="hidden md:flex items-center bg-stone-100 p-1 rounded-xl border border-stone-200 text-xs">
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

            {syncStatus === 'synced' && (
              <div className="flex items-center gap-1.5 px-2 md:px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200/80 text-emerald-800 text-[11px] font-semibold" title="Synced with MongoDB Atlas">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                <span className="hidden md:inline">Atlas Synced</span>
              </div>
            )}
            {syncStatus === 'syncing' && (
              <div className="flex items-center gap-1.5 px-2 md:px-2.5 py-1 rounded-full bg-amber-50 border border-amber-200/80 text-amber-800 text-[11px] font-semibold animate-pulse" title="Synchronizing with server...">
                <span className="w-1.5 h-1.5 rounded-full bg-amber-500" />
                <span className="hidden md:inline">Syncing...</span>
              </div>
            )}
            {syncStatus === 'offline' && (
              <div className="flex items-center gap-1.5 px-2 md:px-2.5 py-1 rounded-full bg-stone-200/80 border border-stone-300 text-stone-700 text-[11px] font-semibold" title="Operating in offline localStorage fallback mode">
                <span className="w-1.5 h-1.5 rounded-full bg-stone-500" />
                <span className="hidden md:inline">Local Storage</span>
              </div>
            )}

            <div className="flex items-center gap-1.5 pl-1 border-l border-stone-200">
              <span className="hidden lg:inline text-[11px] font-medium text-stone-600 max-w-[130px] truncate" title={user.email}>
                {user.name || user.email}
              </span>
              <button
                type="button"
                onClick={() => void onSignOut()}
                className="inline-flex items-center gap-1.5 px-2 md:px-2.5 py-1 rounded-lg border border-stone-200 hover:border-rose-300 hover:bg-rose-50 text-stone-600 hover:text-rose-700 text-xs font-semibold transition-colors cursor-pointer"
                title="Sign out and clear local session state"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Sign Out</span>
              </button>
            </div>
          </div>
        </header>

        {!isOnline && <OfflineBanner />}

        {isWeatherOpen && (
          <div
            className="no-print hidden md:block absolute top-14 right-5 mt-2 z-30 w-96 max-w-[calc(100vw-2.5rem)] shadow-xl rounded-2xl"
            role="dialog"
            aria-label="Destination weather quick-check"
          >
            <WeatherQuickCheck
              key={activeTrip?.destination ?? 'none'}
              defaultDestination={activeTrip?.destination}
              isOnline={isOnline}
              compact
              onClose={() => setIsWeatherOpen(false)}
            />
          </div>
        )}

        <main className="flex-1 min-h-0 flex flex-col md:flex-row overflow-hidden">
          <section
            className={`traventure-chat-panel h-full min-h-0 flex-col transition-all duration-200 w-full ${
              mobileTab === 'chat' ? 'flex' : 'hidden'
            } ${
              layout === 'itinerary-only'
                ? 'md:hidden'
                : layout === 'chat-only'
                  ? 'md:flex md:w-full'
                  : 'md:flex md:w-[42%] lg:w-[40%] xl:w-[38%] md:shrink-0'
            }`}
          >
            <ChatPanel
              messages={messages}
              isLoading={isLoadingChat}
              userLocation={userLocation}
              onUserLocationChange={setUserLocation}
              onSendMessage={handleSendMessage}
              onFocusItinerary={
                layout === 'split'
                  ? () => {
                      setLayout('itinerary-only');
                      setItineraryViewMode('timeline');
                      setMobileTab('itinerary');
                    }
                  : undefined
              }
            />
          </section>

          <section
            className={`traventure-itinerary-panel h-full min-h-0 flex-col transition-all duration-200 w-full ${
              mobileTab === 'itinerary' || mobileTab === 'map' ? 'flex' : 'hidden'
            } ${
              layout === 'chat-only'
                ? 'md:hidden'
                : layout === 'itinerary-only'
                  ? 'md:flex md:w-full'
                  : 'md:flex md:w-[58%] lg:w-[60%] xl:w-[62%]'
            }`}
          >
            <ItineraryPanel
              key={activeTripId ?? 'none'}
              trips={trips}
              activeTrip={activeTrip}
              activeTripId={activeTripId}
              isLoadingTrips={isLoadingTrips}
              isLoadingDetail={isLoadingDetail}
              isExpandedFull={layout === 'itinerary-only'}
              onToggleExpandFull={() =>
                setLayout((prev) => (prev === 'itinerary-only' ? 'split' : 'itinerary-only'))
              }
              viewMode={itineraryViewMode}
              onViewModeChange={(mode) => {
                setItineraryViewMode(mode);
                setMobileTab(mode === 'map' ? 'map' : 'itinerary');
              }}
              onSelectTrip={(id) => void selectTrip(id, false)}
              onRefresh={() => loadTrips(activeTripId || undefined)}
              onDeleteTrip={handleDeleteTrip}
              onUpdateTripPlan={isOnline ? handleUpdateTripPlan : undefined}
              isOffline={!isOnline}
            />
          </section>

          <section
            className={`${
              mobileTab === 'weather' ? 'flex' : 'hidden'
            } md:hidden flex-1 min-h-0 overflow-y-auto p-3 flex-col`}
            aria-label="Destination weather"
          >
            <WeatherQuickCheck
              key={activeTrip?.destination ?? 'none'}
              defaultDestination={activeTrip?.destination}
              isOnline={isOnline}
            />
          </section>
        </main>

        {/* Mobile 1-Tap Bottom Navigation */}
        <nav
          aria-label="Mobile workspace navigation"
          className="no-print md:hidden shrink-0 bg-white border-t border-stone-200 grid grid-cols-4 pb-[env(safe-area-inset-bottom)] z-20"
        >
          <button
            type="button"
            onClick={() => {
              setMobileTab('itinerary');
              setItineraryViewMode('timeline');
            }}
            className={`flex flex-col items-center justify-center gap-0.5 py-2 text-[11px] font-semibold transition-colors cursor-pointer ${
              mobileTab === 'itinerary' ? 'text-amber-700' : 'text-stone-500 hover:text-stone-800'
            }`}
          >
            <Luggage className="w-4 h-4" />
            <span>Itinerary</span>
          </button>

          <button
            type="button"
            onClick={() => {
              setMobileTab('map');
              setItineraryViewMode('map');
            }}
            className={`flex flex-col items-center justify-center gap-0.5 py-2 text-[11px] font-semibold transition-colors cursor-pointer ${
              mobileTab === 'map' ? 'text-amber-700' : 'text-stone-500 hover:text-stone-800'
            }`}
          >
            <MapIcon className="w-4 h-4" />
            <span>Map</span>
          </button>

          <button
            type="button"
            onClick={() => setMobileTab('chat')}
            className={`flex flex-col items-center justify-center gap-0.5 py-2 text-[11px] font-semibold transition-colors cursor-pointer ${
              mobileTab === 'chat' ? 'text-amber-700' : 'text-stone-500 hover:text-stone-800'
            }`}
          >
            <MessageSquare className="w-4 h-4" />
            <span>Chat</span>
          </button>

          <button
            type="button"
            onClick={() => setMobileTab('weather')}
            className={`flex flex-col items-center justify-center gap-0.5 py-2 text-[11px] font-semibold transition-colors cursor-pointer ${
              mobileTab === 'weather' ? 'text-amber-700' : 'text-stone-500 hover:text-stone-800'
            }`}
          >
            <CloudSun className="w-4 h-4" />
            <span>Weather</span>
          </button>
        </nav>
      </div>
    </div>
  );
};

export const App: React.FC = () => {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [isCheckingAuth, setIsCheckingAuth] = useState<boolean>(true);
  const [isOnline, setIsOnline] = useState<boolean>(() =>
    typeof navigator !== 'undefined' ? navigator.onLine : true
  );
  const [installPrompt, setInstallPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [isInstalled, setIsInstalled] = useState<boolean>(false);
  const [isStandalone] = useState<boolean>(() => {
    if (typeof window === 'undefined') return false;
    return (
      Boolean(window.matchMedia?.('(display-mode: standalone)').matches) ||
      Boolean((navigator as Navigator & { standalone?: boolean }).standalone)
    );
  });
  const currentUserIdRef = useRef<string | undefined>(undefined);

  useEffect(() => {
    currentUserIdRef.current = user?.id;
  }, [user?.id]);

  useEffect(() => {
    const handleOnline = () => setIsOnline(true);
    const handleOffline = () => setIsOnline(false);
    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);
    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, []);

  useEffect(() => {
    const handleBeforeInstallPrompt = (e: Event) => {
      e.preventDefault();
      setInstallPrompt(e as BeforeInstallPromptEvent);
    };
    const handleAppInstalled = () => {
      setInstallPrompt(null);
      setIsInstalled(true);
    };
    window.addEventListener('beforeinstallprompt', handleBeforeInstallPrompt);
    window.addEventListener('appinstalled', handleAppInstalled);
    return () => {
      window.removeEventListener('beforeinstallprompt', handleBeforeInstallPrompt);
      window.removeEventListener('appinstalled', handleAppInstalled);
    };
  }, []);

  const canInstall = Boolean(installPrompt) && !isStandalone && !isInstalled;

  const handleInstall = useCallback(async () => {
    if (!installPrompt) return;
    await installPrompt.prompt();
    await installPrompt.userChoice;
    setInstallPrompt(null);
  }, [installPrompt]);

  const clearClientState = useCallback((targetUserId?: string) => {
    setAccessToken(null);
    clearClientGeoCache();
    clearUserBrowserStorage(targetUserId);
    setUser(null);
  }, []);

  useEffect(() => {
    setOnUnauthorized(() => {
      clearClientState(currentUserIdRef.current);
    });
    return () => {
      setOnUnauthorized(null);
    };
  }, [clearClientState]);

  useEffect(() => {
    let active = true;
    async function restoreSession() {
      const refreshed = await refreshSession();
      if (!active) return;
      if (refreshed?.user) {
        setUser(refreshed.user);
      } else {
        setAccessToken(null);
      }
      setIsCheckingAuth(false);
    }
    void restoreSession();
    return () => {
      active = false;
    };
  }, []);

  const handleSignOut = useCallback(async () => {
    const uid = user?.id;
    await logoutUser();
    clearClientState(uid);
  }, [clearClientState, user?.id]);

  if (isCheckingAuth) {
    return (
      <div className="h-dvh w-screen bg-stone-100 flex flex-col items-center justify-center gap-2 text-stone-600 text-xs">
        <div className="w-9 h-9 rounded-xl bg-stone-900 text-amber-400 flex items-center justify-center animate-pulse">
          <Compass className="w-5 h-5" />
        </div>
        <span className="font-semibold">Restoring TraVenture session...</span>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="min-h-dvh flex flex-col bg-stone-100">
        {!isOnline && <OfflineBanner />}
        <AuthScreen onAuthenticated={(authedUser) => setUser(authedUser)} />
      </div>
    );
  }

  return (
    <AuthenticatedWorkspace
      key={user.id}
      user={user}
      onSignOut={handleSignOut}
      isOnline={isOnline}
      canInstall={canInstall}
      onInstall={handleInstall}
    />
  );
};

export default App;
