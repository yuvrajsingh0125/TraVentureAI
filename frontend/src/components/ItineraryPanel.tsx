import React, { useState } from 'react';
import { 
  Calendar, 
  MapPin, 
  Clock, 
  Wallet, 
  CheckCircle2, 
  ChevronDown, 
  ChevronUp, 
  RefreshCw, 
  Utensils, 
  Sparkles,
  Luggage,
  Compass,
  ChevronsUpDown,
  Maximize2,
  Minimize2,
  Trash2,
  AlertTriangle,
  X
} from 'lucide-react';
import type { TripDetail, TripSummary } from '../types';

interface ItineraryPanelProps {
  trips: TripSummary[];
  activeTrip: TripDetail | null;
  activeTripId: string | null;
  isLoadingTrips: boolean;
  isLoadingDetail: boolean;
  isExpandedFull?: boolean;
  onToggleExpandFull?: () => void;
  onSelectTrip: (id: string) => Promise<void>;
  onRefresh: () => Promise<void>;
  onDeleteTrip: (tripId: string) => Promise<void> | void;
}

// Color badges for activity types
function getActivityBadge(type?: string) {
  if (!type) return { bg: 'bg-stone-100', text: 'text-stone-700', border: 'border-stone-200' };
  const lower = type.toLowerCase();

  if (lower.includes('cultur') || lower.includes('spirit') || lower.includes('relig') || lower.includes('temple')) {
    return { bg: 'bg-indigo-50', text: 'text-indigo-800', border: 'border-indigo-200/80' };
  }
  if (lower.includes('nature') || lower.includes('trek') || lower.includes('scenic') || lower.includes('advent')) {
    return { bg: 'bg-emerald-50', text: 'text-emerald-800', border: 'border-emerald-200/80' };
  }
  if (lower.includes('food') || lower.includes('din') || lower.includes('lunch') || lower.includes('meal')) {
    return { bg: 'bg-rose-50', text: 'text-rose-800', border: 'border-rose-200/80' };
  }
  if (lower.includes('shop') || lower.includes('market') || lower.includes('craft')) {
    return { bg: 'bg-purple-50', text: 'text-purple-800', border: 'border-purple-200/80' };
  }
  return { bg: 'bg-amber-50', text: 'text-amber-800', border: 'border-amber-200/80' };
}

export const ItineraryPanel: React.FC<ItineraryPanelProps> = ({
  trips,
  activeTrip,
  activeTripId,
  isLoadingTrips,
  isLoadingDetail,
  isExpandedFull,
  onToggleExpandFull,
  onSelectTrip,
  onRefresh,
  onDeleteTrip,
}) => {
  const [expandedDays, setExpandedDays] = useState<Record<number, boolean>>({});
  const [showDeleteModal, setShowDeleteModal] = useState<boolean>(false);
  const [isDeleting, setIsDeleting] = useState<boolean>(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const toggleDay = (dayNum: number) => {
    setExpandedDays((prev) => ({
      ...prev,
      [dayNum]: prev[dayNum] !== undefined ? !prev[dayNum] : false,
    }));
  };

  const isDayExpanded = (dayNum: number) => {
    return expandedDays[dayNum] !== false; // default open
  };

  const toggleAllDays = () => {
    const allDays = activeTrip?.tripPlan || [];
    const hasAnyClosed = allDays.some((d) => !isDayExpanded(d.dayNumber));
    const nextState: Record<number, boolean> = {};
    allDays.forEach((d) => {
      nextState[d.dayNumber] = hasAnyClosed;
    });
    setExpandedDays(nextState);
  };

  return (
    <div className="flex flex-col h-full bg-stone-100/60 overflow-hidden">
      {/* Top Bar / Controls */}
      <div className="px-6 py-3.5 bg-white border-b border-stone-200 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-800 flex items-center justify-center shadow-2xs">
            <Luggage className="w-4 h-4" />
          </div>
          <div>
            <h2 className="text-xs font-bold text-stone-900 tracking-tight">Active Itinerary Canvas</h2>
            <p className="text-[11px] text-stone-500">
              {trips.length} saved itinerary{trips.length === 1 ? '' : 'ies'} in Atlas
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {trips.length > 0 && (
            <div className="relative">
              <select
                value={activeTripId || ''}
                onChange={(e) => onSelectTrip(e.target.value)}
                disabled={isLoadingTrips || isLoadingDetail}
                className="text-xs font-semibold bg-stone-50 border border-stone-300 rounded-lg pl-3 pr-8 py-1.5 text-stone-800 hover:border-stone-400 focus:outline-hidden focus:ring-1 focus:ring-stone-900 appearance-none cursor-pointer transition-colors"
              >
                {trips.map((t) => (
                  <option key={t._id} value={t._id}>
                    {t.title} ({t.duration}d)
                  </option>
                ))}
              </select>
              <ChevronsUpDown className="w-3.5 h-3.5 text-stone-400 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            </div>
          )}

          {activeTripId && (
            <button
              type="button"
              onClick={() => {
                setDeleteError(null);
                setShowDeleteModal(true);
              }}
              disabled={isLoadingTrips || isLoadingDetail || isDeleting}
              className="p-1.5 rounded-lg border border-stone-200 hover:border-rose-300 hover:bg-rose-50 text-stone-500 hover:text-rose-600 transition-colors cursor-pointer disabled:opacity-50"
              title="Delete Active Itinerary"
              aria-label="Delete Active Itinerary"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          )}

          <button
            type="button"
            onClick={onRefresh}
            disabled={isLoadingTrips || isLoadingDetail}
            className="p-1.5 rounded-lg border border-stone-200 hover:bg-stone-50 text-stone-600 hover:text-stone-900 transition-colors cursor-pointer disabled:opacity-50"
            title="Refresh Trips and Plan from Atlas"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoadingTrips || isLoadingDetail ? 'animate-spin text-amber-600' : ''}`} />
          </button>

          {onToggleExpandFull && (
            <button
              type="button"
              onClick={onToggleExpandFull}
              className="p-1.5 rounded-lg border border-stone-200 hover:bg-stone-50 text-stone-600 hover:text-stone-900 transition-colors cursor-pointer"
              title={isExpandedFull ? 'Restore Split View' : 'Maximize Canvas (Full Width)'}
            >
              {isExpandedFull ? (
                <Minimize2 className="w-3.5 h-3.5" />
              ) : (
                <Maximize2 className="w-3.5 h-3.5" />
              )}
            </button>
          )}
        </div>
      </div>

      {/* Main Content Area */}
      <div className="flex-1 overflow-y-auto p-6 space-y-6">
        {isLoadingDetail ? (
          <div className="h-64 flex flex-col items-center justify-center text-stone-400 gap-2.5">
            <RefreshCw className="w-6 h-6 animate-spin text-amber-600" />
            <span className="text-xs font-semibold text-stone-600">Syncing itinerary from Atlas...</span>
          </div>
        ) : !activeTrip ? (
          <div className="h-full min-h-[420px] flex flex-col items-center justify-center text-center p-8 bg-white border border-stone-200 rounded-2xl shadow-xs">
            <div className="w-14 h-14 rounded-2xl bg-amber-50 border border-amber-200/70 flex items-center justify-center text-amber-700 mb-3.5 shadow-2xs">
              <Compass className="w-7 h-7" />
            </div>
            <h3 className="text-base font-bold text-stone-900">No Itinerary Selected</h3>
            <p className="text-xs text-stone-500 max-w-sm mt-1 leading-relaxed">
              Select an existing trip from the dropdown above, or use the chat to create an itinerary with live route and place discovery.
            </p>
          </div>
        ) : (
          <div className="space-y-6 max-w-4xl mx-auto">
            {/* Trip Hero Card */}
            <div className="bg-white border border-stone-200/90 rounded-2xl p-6 shadow-xs relative overflow-hidden">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-800 border border-amber-200/70 mb-2.5">
                    <MapPin className="w-3 h-3 text-amber-600" />
                    {activeTrip.destination || 'Destination'}
                  </div>
                  <h1 className="text-xl font-extrabold text-stone-900 tracking-tight">
                    {activeTrip.title}
                  </h1>
                </div>
                <div className="flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-stone-100 text-stone-700 capitalize border border-stone-200/60 shadow-2xs">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                  {activeTrip.status}
                </div>
              </div>

              {activeTrip.description && (
                <p className="text-xs text-stone-600 mt-3.5 leading-relaxed border-t border-stone-100 pt-3">
                  {activeTrip.description}
                </p>
              )}

              {/* Key Metrics */}
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 mt-4 pt-4 border-t border-stone-100 text-xs">
                <div className="flex items-center gap-2.5 text-stone-600">
                  <div className="w-7 h-7 rounded-lg bg-stone-100 flex items-center justify-center text-stone-500">
                    <Calendar className="w-4 h-4" />
                  </div>
                  <div>
                    <span className="block text-[10px] uppercase font-bold text-stone-400">Duration</span>
                    <span className="font-semibold text-stone-900">{activeTrip.duration || 'N/A'} Days</span>
                  </div>
                </div>

                <div className="flex items-center gap-2.5 text-stone-600">
                  <div className="w-7 h-7 rounded-lg bg-amber-50 flex items-center justify-center text-amber-700 border border-amber-200/60">
                    <Wallet className="w-4 h-4" />
                  </div>
                  <div>
                    <span className="block text-[10px] uppercase font-bold text-stone-400">Budget</span>
                    <span className="font-semibold text-stone-900">{activeTrip.budget || 'Flexible'}</span>
                  </div>
                </div>

                <div className="flex items-center gap-2.5 text-stone-600">
                  <div className="w-7 h-7 rounded-lg bg-stone-100 flex items-center justify-center text-stone-500">
                    <Clock className="w-4 h-4" />
                  </div>
                  <div>
                    <span className="block text-[10px] uppercase font-bold text-stone-400">Created</span>
                    <span className="font-semibold text-stone-900">
                      {activeTrip.created_at ? new Date(activeTrip.created_at).toLocaleDateString() : 'Recent'}
                    </span>
                  </div>
                </div>
              </div>
            </div>

            {/* Daily Schedule Timeline */}
            <div className="space-y-3.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-stone-500">
                    Day-by-Day Schedule ({activeTrip.tripPlan?.length || 0} Days)
                  </h3>
                  <span className="w-1 h-1 rounded-full bg-stone-400" />
                  <span className="text-[11px] text-stone-400">Atlas Real-Time Sync</span>
                </div>

                {activeTrip.tripPlan && activeTrip.tripPlan.length > 0 && (
                  <button
                    type="button"
                    onClick={toggleAllDays}
                    className="text-[11px] font-semibold text-amber-700 hover:text-amber-800 transition-colors cursor-pointer"
                  >
                    Toggle All Days
                  </button>
                )}
              </div>

              {(!activeTrip.tripPlan || activeTrip.tripPlan.length === 0) ? (
                <div className="p-8 text-center bg-white border border-dashed border-stone-300 rounded-2xl shadow-2xs">
                  <Sparkles className="w-6 h-6 text-stone-400 mx-auto mb-2" />
                  <p className="text-xs text-stone-500 font-medium">
                    No itinerary days generated yet. Ask Traventure Agent in the chat to plan days for this trip!
                  </p>
                </div>
              ) : (
                activeTrip.tripPlan.map((day) => {
                  const expanded = isDayExpanded(day.dayNumber);
                  return (
                    <div
                      key={day.dayNumber}
                      className="bg-white border border-stone-200 rounded-xl overflow-hidden shadow-2xs transition-all hover:border-stone-300"
                    >
                      {/* Day Header Accordion Toggle */}
                      <button
                        type="button"
                        onClick={() => toggleDay(day.dayNumber)}
                        className="w-full px-5 py-3.5 flex items-center justify-between hover:bg-stone-50/80 transition-colors text-left cursor-pointer"
                      >
                        <div className="flex items-center gap-3">
                          <span className="w-7 h-7 rounded-lg bg-stone-900 text-stone-100 text-xs font-bold flex items-center justify-center shadow-xs">
                            D{day.dayNumber}
                          </span>
                          <div>
                            <h4 className="text-xs font-bold text-stone-900">
                              Day {day.dayNumber}: {day.dayType || 'Exploration'}
                            </h4>
                            <span className="text-[11px] text-stone-500">
                              {(day.activities?.length || 0)} highlights • {(day.stops?.length || 0)} dining/stops
                            </span>
                          </div>
                        </div>
                        {expanded ? (
                          <ChevronUp className="w-4 h-4 text-stone-400" />
                        ) : (
                          <ChevronDown className="w-4 h-4 text-stone-400" />
                        )}
                      </button>

                      {/* Day Content */}
                      {expanded && (
                        <div className="px-5 pb-5 pt-3 border-t border-stone-100 space-y-4 bg-stone-50/30">
                          {/* Activities */}
                          {day.activities && day.activities.length > 0 && (
                            <div>
                              <div className="text-[10px] font-bold uppercase tracking-wider text-stone-400 mb-2.5 flex items-center gap-1.5">
                                <Sparkles className="w-3 h-3 text-amber-500" />
                                Key Activities & Highlights
                              </div>
                              <div className="space-y-2">
                                {day.activities.map((act, idx) => {
                                  const badge = getActivityBadge(act.type);
                                  return (
                                    <div
                                      key={idx}
                                      className="p-3 rounded-xl bg-white border border-stone-200/90 flex flex-col gap-1 text-xs shadow-2xs"
                                    >
                                      <div className="flex items-center justify-between gap-2">
                                        <span className="font-bold text-stone-900">{act.place}</span>
                                        <div className="flex items-center gap-1.5 shrink-0">
                                          {act.time && (
                                            <span className="px-2 py-0.5 rounded-md bg-stone-100 border border-stone-200/80 text-stone-700 font-semibold text-[10px]">
                                              {act.time}
                                            </span>
                                          )}
                                          {act.type && (
                                            <span className={`px-2 py-0.5 rounded-md ${badge.bg} ${badge.text} border ${badge.border} font-semibold text-[10px]`}>
                                              {act.type}
                                            </span>
                                          )}
                                        </div>
                                      </div>
                                      {act.reason && (
                                        <p className="text-stone-500 text-[11px] leading-relaxed mt-0.5">
                                          {act.reason}
                                        </p>
                                      )}
                                    </div>
                                  );
                                })}
                              </div>
                            </div>
                          )}

                          {/* Stops & Dining */}
                          {day.stops && day.stops.length > 0 && (
                            <div>
                              <div className="text-[10px] font-bold uppercase tracking-wider text-stone-400 mb-2 flex items-center gap-1.5">
                                <Utensils className="w-3 h-3 text-emerald-600" />
                                Stops & Dining
                              </div>
                              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                                {day.stops.map((stop, idx) => (
                                  <div
                                    key={idx}
                                    className="p-2.5 rounded-xl bg-white border border-emerald-100/90 flex items-center justify-between text-xs shadow-2xs"
                                  >
                                    <div className="min-w-0 pr-2">
                                      <div className="font-semibold text-stone-800 truncate">{stop.place}</div>
                                      {stop.type && (
                                        <span className="text-[10px] text-emerald-700 font-medium">{stop.type}</span>
                                      )}
                                    </div>
                                    {stop.time && (
                                      <span className="text-[10px] font-semibold text-stone-600 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200/60 shrink-0">
                                        {stop.time}
                                      </span>
                                    )}
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          </div>
        )}
      </div>

      {/* Delete Trip Confirmation Modal */}
      {showDeleteModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-stone-900/40 backdrop-blur-xs animate-in fade-in"
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-dialog-title"
          onClick={() => !isDeleting && setShowDeleteModal(false)}
        >
          <div
            className="bg-white border border-stone-200 rounded-2xl max-w-md w-full p-6 shadow-xl space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-rose-50 border border-rose-200 text-rose-600 flex items-center justify-center shrink-0">
                  <Trash2 className="w-5 h-5" />
                </div>
                <div>
                  <h3 id="delete-dialog-title" className="text-sm font-bold text-stone-900">
                    Delete Itinerary
                  </h3>
                  <p className="text-xs text-stone-500">
                    This action cannot be undone.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => !isDeleting && setShowDeleteModal(false)}
                disabled={isDeleting}
                className="text-stone-400 hover:text-stone-600 p-1 rounded-lg hover:bg-stone-100 transition-colors disabled:opacity-50 cursor-pointer"
                aria-label="Close dialog"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="text-xs text-stone-600 leading-relaxed bg-stone-50 p-3.5 rounded-xl border border-stone-100">
              Are you sure you want to permanently delete{' '}
              <span className="font-bold text-stone-900">
                "{activeTrip?.title || 'this itinerary'}"
              </span>
              ? This will remove the itinerary and all scheduled days from Atlas.
            </div>

            {deleteError && (
              <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                <span>{deleteError}</span>
              </div>
            )}

            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => setShowDeleteModal(false)}
                disabled={isDeleting}
                className="px-3.5 py-2 text-xs font-semibold text-stone-700 hover:text-stone-900 bg-stone-100 hover:bg-stone-200/80 rounded-xl transition-colors cursor-pointer disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={async () => {
                  if (!activeTripId || !onDeleteTrip) return;
                  setIsDeleting(true);
                  setDeleteError(null);
                  try {
                    await onDeleteTrip(activeTripId);
                    setShowDeleteModal(false);
                  } catch (err) {
                    setDeleteError(err instanceof Error ? err.message : 'Failed to delete trip');
                  } finally {
                    setIsDeleting(false);
                  }
                }}
                disabled={isDeleting}
                className="px-3.5 py-2 text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 rounded-xl shadow-xs transition-colors cursor-pointer disabled:opacity-50 flex items-center gap-1.5"
              >
                {isDeleting ? (
                  <>
                    <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                    <span>Deleting...</span>
                  </>
                ) : (
                  <>
                    <Trash2 className="w-3.5 h-3.5" />
                    <span>Delete Trip</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
