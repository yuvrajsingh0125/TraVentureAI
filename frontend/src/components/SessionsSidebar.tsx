import React, { useEffect, useMemo } from 'react';
import {
  MessageSquare,
  Plus,
  Trash2,
  PanelLeftClose,
  PanelLeftOpen,
  Compass,
  CheckCircle2,
  Calendar,
  Luggage,
  MapPin,
  X,
} from 'lucide-react';
import type { Session, TripSummary } from '../types';

interface SessionsSidebarProps {
  trips: TripSummary[];
  activeTripId: string | null;
  onSelectTrip: (tripId: string) => void;
  sessions: Session[];
  activeSessionId: string;
  isCollapsed: boolean;
  onToggleCollapse: () => void;
  isMobileOpen?: boolean;
  onCloseMobile?: () => void;
  onSelectSession: (id: string) => void;
  onNewSession: () => void;
  onDeleteSession: (id: string, e: React.MouseEvent) => void;
}

export const SessionsSidebar: React.FC<SessionsSidebarProps> = ({
  trips,
  activeTripId,
  onSelectTrip,
  sessions,
  activeSessionId,
  isCollapsed,
  onToggleCollapse,
  isMobileOpen = false,
  onCloseMobile,
  onSelectSession,
  onNewSession,
  onDeleteSession,
}) => {
  const effectiveCollapsed = isCollapsed && !isMobileOpen;

  useEffect(() => {
    if (!isMobileOpen || !onCloseMobile) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onCloseMobile();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isMobileOpen, onCloseMobile]);

  useEffect(() => {
    if (!onCloseMobile || typeof window === 'undefined' || !window.matchMedia) return;
    const mql = window.matchMedia('(min-width: 768px)');
    const handleResize = (e: MediaQueryListEvent) => {
      if (e.matches && isMobileOpen) {
        onCloseMobile();
      }
    };
    mql.addEventListener('change', handleResize);
    return () => mql.removeEventListener('change', handleResize);
  }, [isMobileOpen, onCloseMobile]);

  const tripTitleById = useMemo(() => {
    const map = new Map<string, string>();
    trips.forEach((t) => map.set(t._id, t.title));
    return map;
  }, [trips]);

  return (
    <>
      {isMobileOpen && (
        <div
          className="no-print fixed inset-0 z-30 bg-stone-950/50 backdrop-blur-xs md:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}

      <aside
        className={`traventure-sessions-sidebar fixed inset-y-0 left-0 z-40 w-72 max-w-[85vw] transform transition-all duration-200 ease-in-out md:static md:translate-x-0 ${
          isMobileOpen ? 'translate-x-0' : '-translate-x-full'
        } ${isCollapsed ? 'md:w-16' : 'md:w-64'} h-full bg-stone-900 text-stone-300 flex flex-col border-r border-stone-800 shrink-0 select-none`}
      >
        {/* Top Header / Branding & Collapse Button */}
        <div className="h-14 px-3 flex items-center justify-between border-b border-stone-800 shrink-0">
          {!effectiveCollapsed && (
            <div className="flex items-center gap-2.5 px-2">
              <div className="w-7 h-7 rounded-lg bg-amber-500/10 border border-amber-500/30 flex items-center justify-center text-amber-400">
                <Compass className="w-4 h-4" />
              </div>
              <div className="flex flex-col">
                <span className="text-xs font-bold text-white tracking-tight">TraVenture</span>
                <span className="text-[10px] text-stone-400">Trips & Chats</span>
              </div>
            </div>
          )}

          <button
            type="button"
            onClick={onToggleCollapse}
            className={`hidden md:inline-flex p-1.5 rounded-lg text-stone-400 hover:text-white hover:bg-stone-800 transition-colors cursor-pointer ${
              effectiveCollapsed ? 'mx-auto' : ''
            }`}
            title={isCollapsed ? 'Expand Sidebar' : 'Collapse Sidebar'}
          >
            {isCollapsed ? (
              <PanelLeftOpen className="w-4 h-4 text-stone-300" />
            ) : (
              <PanelLeftClose className="w-4 h-4 text-stone-400" />
            )}
          </button>

          {onCloseMobile && (
            <button
              type="button"
              onClick={onCloseMobile}
              className="md:hidden p-1.5 rounded-lg text-stone-400 hover:text-white hover:bg-stone-800 transition-colors cursor-pointer"
              aria-label="Close navigation drawer"
              title="Close menu"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        {/* 1. Saved Trips Pane (Independent of Active Chat) */}
        <div className={`${effectiveCollapsed ? 'px-2 py-2.5' : 'px-2.5 pt-3 pb-2 max-h-[38%] flex flex-col'} border-b border-stone-800/90 shrink-0`}>
          {effectiveCollapsed ? (
            <button
              type="button"
              onClick={onToggleCollapse}
              className="w-full flex items-center justify-center p-2 rounded-xl text-amber-400 hover:bg-stone-800 transition-colors cursor-pointer"
              title={`Saved Trips (${trips.length})`}
            >
              <Luggage className="w-4 h-4" />
            </button>
          ) : (
            <>
              <div className="px-2 pb-1.5 flex items-center justify-between">
                <span className="text-[10px] uppercase font-bold tracking-wider text-stone-400 flex items-center gap-1.5">
                  <Luggage className="w-3 h-3 text-amber-400" />
                  Trips
                </span>
                <span className="text-[10px] font-semibold px-1.5 py-0.2 rounded-full bg-stone-800 text-stone-400">
                  {trips.length}
                </span>
              </div>
              <div className="overflow-y-auto space-y-1 pr-0.5">
                {trips.length === 0 ? (
                  <div className="px-2.5 py-3 text-[11px] text-stone-500">
                    No saved trips yet.
                  </div>
                ) : (
                  trips.map((trip) => {
                    const isSelected = trip._id === activeTripId;
                    return (
                      <button
                        key={trip._id}
                        type="button"
                        onClick={() => {
                          onSelectTrip(trip._id);
                          onCloseMobile?.();
                        }}
                        className={`w-full text-left flex items-start gap-2 rounded-xl px-2.5 py-2 text-xs transition-colors cursor-pointer border ${
                          isSelected
                            ? 'bg-amber-500/15 border-amber-500/40 text-white shadow-2xs'
                            : 'border-transparent text-stone-300 hover:bg-stone-800/70 hover:text-white'
                        }`}
                        title={`${trip.title}${trip.destination ? ` • ${trip.destination}` : ''}`}
                      >
                        <MapPin
                          className={`w-3.5 h-3.5 shrink-0 mt-0.5 ${
                            isSelected ? 'text-amber-400' : 'text-stone-500'
                          }`}
                        />
                        <div className="min-w-0 flex-1">
                          <p className="truncate font-semibold leading-tight text-[11.5px]">
                            {trip.title}
                          </p>
                          <div className="flex items-center gap-1.5 mt-0.5 text-[10px] text-stone-400">
                            {trip.destination && (
                              <span className="truncate max-w-[110px]">{trip.destination}</span>
                            )}
                            {trip.duration != null && (
                              <span className="px-1.5 py-0 rounded bg-stone-800/90 text-stone-300 font-medium shrink-0">
                                {trip.duration}d
                              </span>
                            )}
                          </div>
                        </div>
                      </button>
                    );
                  })
                )}
              </div>
            </>
          )}
        </div>

        {/* 2. New Chat CTA + Conversations/Sessions Pane */}
        <div className="p-3 pb-2 shrink-0">
          <button
            type="button"
            onClick={() => {
              onNewSession();
              onCloseMobile?.();
            }}
            className={`w-full flex items-center justify-center gap-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-stone-950 font-semibold text-xs py-2 px-3 transition-colors shadow-xs cursor-pointer ${
              effectiveCollapsed ? 'px-0' : ''
            }`}
            title="Start a new travel planning chat"
          >
            <Plus className="w-4 h-4 shrink-0 stroke-[2.5]" />
            {!effectiveCollapsed && <span>New Trip Chat</span>}
          </button>
        </div>

        {/* Sessions List */}
        <div className="flex-1 min-h-0 overflow-y-auto px-2 py-1 space-y-1">
          {!effectiveCollapsed && (
            <div className="px-2 py-1 text-[10px] uppercase font-bold tracking-wider text-stone-500">
              Conversations
            </div>
          )}

          {sessions.length === 0 ? (
            !effectiveCollapsed && (
              <div className="px-3 py-6 text-center text-stone-500 text-xs">
                No conversations yet.
              </div>
            )
          ) : (
            sessions.map((sess) => {
              const isActive = sess.id === activeSessionId;
              const linkedTripName = sess.activeTripId ? tripTitleById.get(sess.activeTripId) : null;
              return (
                <div
                  key={sess.id}
                  onClick={() => {
                    onSelectSession(sess.id);
                    onCloseMobile?.();
                  }}
                  className={`group relative flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs transition-colors cursor-pointer ${
                    isActive
                      ? 'bg-stone-800 text-white font-medium shadow-2xs'
                      : 'text-stone-400 hover:bg-stone-800/60 hover:text-stone-200'
                  } ${effectiveCollapsed ? 'justify-center px-0' : ''}`}
                  title={sess.title}
                >
                  <MessageSquare className={`w-4 h-4 shrink-0 ${isActive ? 'text-amber-400' : 'text-stone-500'}`} />

                  {!effectiveCollapsed && (
                    <div className="flex-1 min-w-0 pr-6">
                      <p className="truncate leading-tight text-xs">{sess.title}</p>
                      <div className="flex items-center gap-1.5 mt-0.5 text-[10px] text-stone-500">
                        <span className="inline-flex items-center gap-1 shrink-0">
                          <Calendar className="w-2.5 h-2.5" />
                          {new Date(sess.updatedAt).toLocaleDateString([], {
                            month: 'short',
                            day: 'numeric',
                          })}
                        </span>
                        {linkedTripName && (
                          <span className="truncate text-amber-400/80">
                            • {linkedTripName}
                          </span>
                        )}
                      </div>
                    </div>
                  )}

                  {!effectiveCollapsed && sessions.length > 1 && (
                    <button
                      type="button"
                      onClick={(e) => onDeleteSession(sess.id, e)}
                      className="absolute right-2 opacity-0 group-hover:opacity-100 p-1 text-stone-500 hover:text-rose-400 rounded transition-all cursor-pointer"
                      title="Delete session"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              );
            })
          )}
        </div>

        {/* Footer Info / Engine Status */}
        <div className="p-3 border-t border-stone-800 text-xs text-stone-400 bg-stone-900/50">
          {!effectiveCollapsed ? (
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-1.5 text-[11px]">
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                <span>FastAPI & Atlas</span>
              </div>
              <span className="text-[10px] text-stone-500 font-mono">v1.2</span>
            </div>
          ) : (
            <div className="flex justify-center" title="Backend Connected">
              <span className="w-2 h-2 rounded-full bg-emerald-400" />
            </div>
          )}
        </div>
      </aside>
    </>
  );
};

