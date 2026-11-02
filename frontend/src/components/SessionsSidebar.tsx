import React from 'react';
import {
  MessageSquare,
  Plus,
  Trash2,
  PanelLeftClose,
  PanelLeftOpen,
  Compass,
  CheckCircle2,
  Calendar,
} from 'lucide-react';
import type { Session } from '../types';

interface SessionsSidebarProps {
  sessions: Session[];
  activeSessionId: string;
  isCollapsed: boolean;
  onToggleCollapse: () => void;
  onSelectSession: (id: string) => void;
  onNewSession: () => void;
  onDeleteSession: (id: string, e: React.MouseEvent) => void;
}

export const SessionsSidebar: React.FC<SessionsSidebarProps> = ({
  sessions,
  activeSessionId,
  isCollapsed,
  onToggleCollapse,
  onSelectSession,
  onNewSession,
  onDeleteSession,
}) => {
  return (
    <aside
      className={`h-full bg-stone-900 text-stone-300 flex flex-col border-r border-stone-800 transition-all duration-200 ease-in-out shrink-0 select-none ${
        isCollapsed ? 'w-16' : 'w-64'
      }`}
    >
      {/* Top Header / Branding & Collapse Button */}
      <div className="h-14 px-3 flex items-center justify-between border-b border-stone-800">
        {!isCollapsed && (
          <div className="flex items-center gap-2.5 px-2">
            <div className="w-7 h-7 rounded-lg bg-amber-500/10 border border-amber-500/30 flex items-center justify-center text-amber-400">
              <Compass className="w-4 h-4" />
            </div>
            <div className="flex flex-col">
              <span className="text-xs font-bold text-white tracking-tight">TraVenture</span>
              <span className="text-[10px] text-stone-400">Travel Sessions</span>
            </div>
          </div>
        )}

        <button
          type="button"
          onClick={onToggleCollapse}
          className={`p-1.5 rounded-lg text-stone-400 hover:text-white hover:bg-stone-800 transition-colors cursor-pointer ${
            isCollapsed ? 'mx-auto' : ''
          }`}
          title={isCollapsed ? 'Expand Sessions Sidebar' : 'Collapse Sessions Sidebar'}
        >
          {isCollapsed ? (
            <PanelLeftOpen className="w-4 h-4 text-stone-300" />
          ) : (
            <PanelLeftClose className="w-4 h-4 text-stone-400" />
          )}
        </button>
      </div>

      {/* New Session Action */}
      <div className="p-3">
        <button
          type="button"
          onClick={onNewSession}
          className={`w-full flex items-center justify-center gap-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-stone-950 font-semibold text-xs py-2.5 px-3 transition-colors shadow-xs cursor-pointer ${
            isCollapsed ? 'px-0' : ''
          }`}
          title="Start a new travel planning session"
        >
          <Plus className="w-4 h-4 shrink-0 stroke-[2.5]" />
          {!isCollapsed && <span>New Trip Chat</span>}
        </button>
      </div>

      {/* Sessions List */}
      <div className="flex-1 overflow-y-auto px-2 py-1 space-y-1">
        {!isCollapsed && (
          <div className="px-2 py-1.5 text-[10px] uppercase font-bold tracking-wider text-stone-500">
            Recent Sessions
          </div>
        )}

        {sessions.length === 0 ? (
          !isCollapsed && (
            <div className="px-3 py-6 text-center text-stone-500 text-xs">
              No sessions yet.
            </div>
          )
        ) : (
          sessions.map((sess) => {
            const isActive = sess.id === activeSessionId;
            return (
              <div
                key={sess.id}
                onClick={() => onSelectSession(sess.id)}
                className={`group relative flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs transition-colors cursor-pointer ${
                  isActive
                    ? 'bg-stone-800 text-white font-medium shadow-2xs'
                    : 'text-stone-400 hover:bg-stone-800/60 hover:text-stone-200'
                } ${isCollapsed ? 'justify-center px-0' : ''}`}
                title={sess.title}
              >
                <MessageSquare className={`w-4 h-4 shrink-0 ${isActive ? 'text-amber-400' : 'text-stone-500'}`} />

                {!isCollapsed && (
                  <div className="flex-1 min-w-0 pr-6">
                    <p className="truncate leading-tight text-xs">{sess.title}</p>
                    <span className="text-[10px] text-stone-500 flex items-center gap-1 mt-0.5">
                      <Calendar className="w-2.5 h-2.5" />
                      {new Date(sess.updatedAt).toLocaleDateString([], {
                        month: 'short',
                        day: 'numeric',
                      })}
                    </span>
                  </div>
                )}

                {!isCollapsed && sessions.length > 1 && (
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
        {!isCollapsed ? (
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
  );
};

