import React, { lazy, Suspense, useState } from 'react';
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
  X,
  FileDown,
  Printer,
  Map as MapIcon,
  Pencil,
  Plus,
  ArrowUp,
  ArrowDown,
  Check,
  BedDouble,
  Route,
  Star,
  ExternalLink
} from 'lucide-react';
import type { Activity, DayPlan, Stop, TripDetail, TripSummary } from '../types';

const MapCanvas = lazy(() => import('./MapCanvas').then((m) => ({ default: m.MapCanvas })));

interface ItineraryPanelProps {
  trips: TripSummary[];
  activeTrip: TripDetail | null;
  activeTripId: string | null;
  isLoadingTrips: boolean;
  isLoadingDetail: boolean;
  isExpandedFull?: boolean;
  onToggleExpandFull?: () => void;
  viewMode?: 'timeline' | 'map';
  onViewModeChange?: (mode: 'timeline' | 'map') => void;
  onSelectTrip: (id: string) => Promise<void> | void;
  onRefresh: () => Promise<void>;
  onDeleteTrip: (tripId: string) => Promise<void> | void;
  onUpdateTripPlan?: (tripId: string, tripPlan: DayPlan[]) => Promise<void>;
  isOffline?: boolean;
}

interface EditingItemState {
  dayNumber: number;
  kind: 'activity' | 'stop';
  index: number | null; // null = creating new item
  place: string;
  time: string;
  type: string;
  reason: string;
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

// Format clean Markdown document for downloading
function generateMarkdownItinerary(trip: TripDetail): string {
  const lines: string[] = [];
  lines.push(`# ${trip.title}`);
  lines.push(`**Destination:** ${trip.destination || 'N/A'}`);
  lines.push(`**Duration:** ${trip.duration || 'N/A'} Days`);
  lines.push(`**Budget:** ${trip.budget || 'Flexible'}`);
  lines.push(`**Status:** ${trip.status}`);
  if (trip.created_at) {
    lines.push(`**Generated:** ${new Date(trip.created_at).toLocaleDateString()}`);
  }
  lines.push('');
  if (trip.description) {
    lines.push('## Overview');
    lines.push(trip.description);
    lines.push('');
  }

  if (trip.routeOverview?.returnGuidance) {
    lines.push('## Route & Return Path');
    lines.push(
      `**Start Hub:** ${trip.routeOverview.startHub || trip.destination || 'Origin'} -> **End Zone:** ${trip.routeOverview.endHub || trip.destination || 'Destination'}`
    );
    lines.push(trip.routeOverview.returnGuidance);
    lines.push('');
  }

  if (trip.budgetBreakdown?.categories && trip.budgetBreakdown.categories.length > 0) {
    lines.push(`## Budget Breakdown (${trip.budgetBreakdown.totalEstimate || trip.budget || 'Estimated'})`);
    if (trip.budgetBreakdown.summary) {
      lines.push(trip.budgetBreakdown.summary);
    }
    trip.budgetBreakdown.categories.forEach((cat) => {
      const pct = cat.percentage != null ? ` (${cat.percentage}%)` : '';
      const notes = cat.notes ? ` — ${cat.notes}` : '';
      lines.push(`- **${cat.category}**: ${cat.estimatedAmount}${pct}${notes}`);
    });
    lines.push('');
  }

  if (trip.recommendedStays && trip.recommendedStays.length > 0) {
    lines.push('## Recommended Stay Hubs');
    trip.recommendedStays.forEach((hub) => {
      lines.push(`### ${hub.nightsLabel || 'Stay'} • ${hub.hubArea}`);
      if (hub.reason) lines.push(`*${hub.reason}*`);
      hub.hotels?.forEach((h) => {
        const meta = [h.rating ? `${h.rating}★` : '', h.priceLevel || ''].filter(Boolean).join(' • ');
        lines.push(`- **${h.name}**${meta ? ` (${meta})` : ''}`);
      });
      lines.push('');
    });
  }

  if (trip.tripPlan && trip.tripPlan.length > 0) {
    lines.push('## Detailed Day-by-Day Schedule');
    lines.push('');
    trip.tripPlan.forEach((day) => {
      const kmNote = day.estimatedTravelKm != null ? ` (~${day.estimatedTravelKm} km route)` : '';
      lines.push(`### Day ${day.dayNumber}: ${day.dayType || 'Exploration'}${kmNote}`);
      lines.push('');
      if (day.activities && day.activities.length > 0) {
        lines.push('#### Key Activities & Highlights');
        day.activities.forEach((act) => {
          const timeStr = act.time ? ` (${act.time})` : '';
          const typeStr = act.type ? ` [${act.type}]` : '';
          lines.push(`- **${act.place}**${timeStr}${typeStr}`);
          if (act.reason) {
            lines.push(`  - *Note:* ${act.reason}`);
          }
        });
        lines.push('');
      }
      if (day.stops && day.stops.length > 0) {
        lines.push('#### Transit & Custom Stops');
        day.stops.forEach((stop) => {
          const timeStr = stop.time ? ` (${stop.time})` : '';
          const typeStr = stop.type ? ` [${stop.type}]` : '';
          lines.push(`- **${stop.place}**${timeStr}${typeStr}`);
        });
        lines.push('');
      }
    });
  }

  if (trip.diningOptions && trip.diningOptions.length > 0) {
    lines.push('## Flexible Places to Eat (Choose Anytime Near Your Route)');
    lines.push('');
    trip.diningOptions.forEach((d) => {
      const daysTag = d.dayNumbers?.length ? `Near Days ${d.dayNumbers.join(', ')}` : d.area || '';
      const meta = [d.rating ? `${d.rating}★` : '', d.priceLevel || ''].filter(Boolean).join(' • ');
      lines.push(`- **${d.name}**${daysTag ? ` (${daysTag})` : ''}${meta ? ` — ${meta}` : ''}`);
    });
    lines.push('');
  }

  lines.push('---');
  lines.push('*Generated by TraVenture AI — Autonomous Travel Intelligence & Itinerary Engine*');
  return lines.join('\n');
}

export const ItineraryPanel: React.FC<ItineraryPanelProps> = ({
  trips,
  activeTrip,
  activeTripId,
  isLoadingTrips,
  isLoadingDetail,
  isExpandedFull,
  onToggleExpandFull,
  viewMode: controlledViewMode,
  onViewModeChange,
  onSelectTrip,
  onRefresh,
  onDeleteTrip,
  onUpdateTripPlan,
  isOffline = false,
}) => {
  const [internalViewMode, setInternalViewMode] = useState<'timeline' | 'map'>('timeline');
  const viewMode = controlledViewMode ?? internalViewMode;
  const setViewMode = (mode: 'timeline' | 'map') => {
    setInternalViewMode(mode);
    onViewModeChange?.(mode);
  };
  const [expandedDays, setExpandedDays] = useState<Record<number, boolean>>({});
  const [showDeleteModal, setShowDeleteModal] = useState<boolean>(false);
  const [isDeleting, setIsDeleting] = useState<boolean>(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [editingItem, setEditingItem] = useState<EditingItemState | null>(null);
  const [isSavingPlan, setIsSavingPlan] = useState<boolean>(false);
  const [planEditError, setPlanEditError] = useState<string | null>(null);
  const [diningDayFilter, setDiningDayFilter] = useState<number | null>(null);

  const applyPlanChange = async (nextPlan: DayPlan[]): Promise<boolean> => {
    if (!activeTrip || !onUpdateTripPlan) return false;
    setIsSavingPlan(true);
    setPlanEditError(null);
    try {
      await onUpdateTripPlan(activeTrip._id, nextPlan);
      return true;
    } catch (err) {
      setPlanEditError(err instanceof Error ? err.message : 'Failed to save itinerary changes');
      return false;
    } finally {
      setIsSavingPlan(false);
    }
  };

  const updateDayList = (
    dayNumber: number,
    kind: 'activity' | 'stop',
    updater: (items: (Activity | Stop)[]) => (Activity | Stop)[]
  ): DayPlan[] => {
    const currentPlan = activeTrip?.tripPlan || [];
    return currentPlan.map((day) => {
      if (day.dayNumber !== dayNumber) return day;
      if (kind === 'activity') {
        return { ...day, activities: updater([...(day.activities || [])]) as Activity[] };
      }
      return { ...day, stops: updater([...(day.stops || [])]) as Stop[] };
    });
  };

  const handleMoveItem = (dayNumber: number, kind: 'activity' | 'stop', index: number, delta: -1 | 1) => {
    const nextPlan = updateDayList(dayNumber, kind, (list) => {
      const targetIdx = index + delta;
      if (targetIdx < 0 || targetIdx >= list.length) return list;
      const copy = [...list];
      [copy[index], copy[targetIdx]] = [copy[targetIdx], copy[index]];
      return copy;
    });
    void applyPlanChange(nextPlan);
  };

  const handleRemoveItem = (dayNumber: number, kind: 'activity' | 'stop', index: number) => {
    const nextPlan = updateDayList(dayNumber, kind, (list) => list.filter((_, i) => i !== index));
    void applyPlanChange(nextPlan);
  };

  const startEditItem = (dayNumber: number, kind: 'activity' | 'stop', index: number, item: Activity | Stop) => {
    setPlanEditError(null);
    setEditingItem({
      dayNumber,
      kind,
      index,
      place: item.place || '',
      time: item.time || '',
      type: item.type || '',
      reason: 'reason' in item && item.reason ? item.reason : '',
    });
  };

  const startAddItem = (dayNumber: number, kind: 'activity' | 'stop') => {
    setPlanEditError(null);
    setEditingItem({
      dayNumber,
      kind,
      index: null,
      place: '',
      time: '',
      type: kind === 'activity' ? 'Sightseeing' : 'Meal',
      reason: '',
    });
  };

  const handleSaveEditingItem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingItem || !editingItem.place.trim()) return;

    const cleanItem: Activity = {
      place: editingItem.place.trim(),
      ...(editingItem.time.trim() ? { time: editingItem.time.trim() } : {}),
      ...(editingItem.type.trim() ? { type: editingItem.type.trim() } : {}),
      ...(editingItem.kind === 'activity' && editingItem.reason.trim()
        ? { reason: editingItem.reason.trim() }
        : {}),
    };

    const nextPlan = updateDayList(editingItem.dayNumber, editingItem.kind, (list) => {
      if (editingItem.index === null) {
        return [...list, cleanItem];
      }
      return list.map((entry, idx) => (idx === editingItem.index ? cleanItem : entry));
    });

    const ok = await applyPlanChange(nextPlan);
    if (ok) {
      setEditingItem(null);
    }
  };

  const renderItemEditor = () => {
    if (!editingItem) return null;
    const isActivity = editingItem.kind === 'activity';
    return (
      <form
        onSubmit={handleSaveEditingItem}
        className="no-print p-3 rounded-xl bg-amber-50/70 border border-amber-300/80 space-y-2.5 text-xs shadow-2xs"
      >
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
          <input
            type="text"
            required
            autoFocus
            value={editingItem.place}
            onChange={(e) => setEditingItem({ ...editingItem, place: e.target.value })}
            placeholder={isActivity ? 'Place / attraction name*' : 'Cafe / restaurant / stop*'}
            className="sm:col-span-1 px-2.5 py-1.5 rounded-lg bg-white border border-stone-300 text-stone-900 font-semibold focus:outline-hidden focus:ring-1 focus:ring-amber-600"
          />
          <input
            type="text"
            value={editingItem.time}
            onChange={(e) => setEditingItem({ ...editingItem, time: e.target.value })}
            placeholder="Time (e.g. 10:30 AM)"
            className="px-2.5 py-1.5 rounded-lg bg-white border border-stone-300 text-stone-800 focus:outline-hidden focus:ring-1 focus:ring-amber-600"
          />
          <input
            type="text"
            value={editingItem.type}
            onChange={(e) => setEditingItem({ ...editingItem, type: e.target.value })}
            placeholder={isActivity ? 'Category (e.g. Cultural)' : 'Type (e.g. Lunch)'}
            className="px-2.5 py-1.5 rounded-lg bg-white border border-stone-300 text-stone-800 focus:outline-hidden focus:ring-1 focus:ring-amber-600"
          />
        </div>
        {isActivity && (
          <input
            type="text"
            value={editingItem.reason}
            onChange={(e) => setEditingItem({ ...editingItem, reason: e.target.value })}
            placeholder="Short note / why visit (optional)"
            className="w-full px-2.5 py-1.5 rounded-lg bg-white border border-stone-300 text-stone-700 focus:outline-hidden focus:ring-1 focus:ring-amber-600"
          />
        )}
        <div className="flex items-center justify-end gap-2 pt-1">
          <button
            type="button"
            onClick={() => setEditingItem(null)}
            disabled={isSavingPlan}
            className="px-3 py-1.5 sm:py-1 rounded-lg bg-white border border-stone-300 text-stone-600 hover:bg-stone-100 font-semibold cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={isSavingPlan || !editingItem.place.trim()}
            className="px-3.5 py-1.5 sm:py-1 rounded-lg bg-stone-900 text-white hover:bg-stone-800 font-semibold inline-flex items-center gap-1 disabled:opacity-50 cursor-pointer"
          >
            <Check className="w-3.5 h-3.5 sm:w-3 sm:h-3" />
            <span>{isSavingPlan ? 'Saving...' : 'Save'}</span>
          </button>
        </div>
      </form>
    );
  };

  const renderItemActions = (
    dayNumber: number,
    kind: 'activity' | 'stop',
    index: number,
    listLength: number,
    item: Activity | Stop
  ) => {
    if (!onUpdateTripPlan) return null;
    return (
      <div className="no-print flex items-center gap-1 md:gap-0.5 opacity-100 md:opacity-70 md:group-hover:opacity-100 transition-opacity shrink-0">
        <button
          type="button"
          onClick={() => handleMoveItem(dayNumber, kind, index, -1)}
          disabled={isSavingPlan || index === 0}
          className="p-1.5 md:p-1 rounded-md bg-stone-50 md:bg-transparent border border-stone-200/80 md:border-transparent hover:bg-stone-100 text-stone-600 hover:text-stone-900 disabled:opacity-25 cursor-pointer"
          title="Move up"
          aria-label={`Move ${item.place} up`}
        >
          <ArrowUp className="w-3.5 h-3.5 md:w-3 md:h-3" />
        </button>
        <button
          type="button"
          onClick={() => handleMoveItem(dayNumber, kind, index, 1)}
          disabled={isSavingPlan || index === listLength - 1}
          className="p-1.5 md:p-1 rounded-md bg-stone-50 md:bg-transparent border border-stone-200/80 md:border-transparent hover:bg-stone-100 text-stone-600 hover:text-stone-900 disabled:opacity-25 cursor-pointer"
          title="Move down"
          aria-label={`Move ${item.place} down`}
        >
          <ArrowDown className="w-3.5 h-3.5 md:w-3 md:h-3" />
        </button>
        <button
          type="button"
          onClick={() => startEditItem(dayNumber, kind, index, item)}
          disabled={isSavingPlan}
          className="p-1.5 md:p-1 rounded-md bg-amber-50/70 md:bg-transparent border border-amber-200/80 md:border-transparent hover:bg-amber-50 text-amber-800 md:text-stone-500 hover:text-amber-700 cursor-pointer"
          title="Edit item"
          aria-label={`Edit ${item.place}`}
        >
          <Pencil className="w-3.5 h-3.5 md:w-3 md:h-3" />
        </button>
        <button
          type="button"
          onClick={() => handleRemoveItem(dayNumber, kind, index)}
          disabled={isSavingPlan}
          className="p-1.5 md:p-1 rounded-md bg-rose-50/70 md:bg-transparent border border-rose-200/80 md:border-transparent hover:bg-rose-50 text-rose-600 md:text-stone-500 hover:text-rose-600 cursor-pointer"
          title="Remove item"
          aria-label={`Remove ${item.place}`}
        >
          <Trash2 className="w-3.5 h-3.5 md:w-3 md:h-3" />
        </button>
      </div>
    );
  };

  const handleExportMarkdown = () => {
    if (!activeTrip) return;
    const md = generateMarkdownItinerary(activeTrip);
    const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    const slug = (activeTrip.title || 'itinerary').toLowerCase().replace(/[^a-z0-9]+/g, '_').slice(0, 32).replace(/^_+|_+$/g, '') || 'trip';
    link.href = url;
    link.download = `${slug}_itinerary.md`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const handlePrintBrief = () => {
    window.print();
  };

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
      <div className="px-3 md:px-6 py-3 md:py-3.5 bg-white border-b border-stone-200 flex flex-wrap items-center justify-between gap-2 md:gap-3">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-800 flex items-center justify-center shadow-2xs">
            <Luggage className="w-4 h-4" />
          </div>
          <div>
            <h2 className="text-xs font-bold text-stone-900 tracking-tight">Active Itinerary Canvas</h2>
            <p className="text-[11px] text-stone-500">
              {trips.length} saved {trips.length === 1 ? 'itinerary' : 'itineraries'} in Atlas
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 sm:gap-2 w-full sm:w-auto min-w-0">
          {activeTrip && (
            <div className="flex items-center bg-stone-100 p-0.5 rounded-lg border border-stone-200 shrink-0">
              <button
                type="button"
                onClick={() => setViewMode('timeline')}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold transition-all cursor-pointer ${
                  viewMode === 'timeline'
                    ? 'bg-white text-stone-900 shadow-2xs'
                    : 'text-stone-500 hover:text-stone-800'
                }`}
                title="Timeline Schedule View"
              >
                <Calendar className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Timeline</span>
              </button>
              <button
                type="button"
                onClick={() => setViewMode('map')}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold transition-all cursor-pointer ${
                  viewMode === 'map'
                    ? 'bg-white text-stone-900 shadow-2xs'
                    : 'text-stone-500 hover:text-stone-800'
                }`}
                title="Interactive Route & Map View"
              >
                <MapIcon className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Map</span>
              </button>
            </div>
          )}

          {trips.length > 0 && (
            <div className="relative flex-1 min-w-0 sm:flex-initial sm:max-w-[230px]">
              <select
                value={activeTripId || ''}
                onChange={(e) => {
                  if (e.target.value) onSelectTrip(e.target.value);
                }}
                disabled={isLoadingTrips || isLoadingDetail}
                className="w-full truncate text-xs font-semibold bg-stone-50 border border-stone-300 rounded-lg pl-2.5 sm:pl-3 pr-7 sm:pr-8 py-1.5 text-stone-800 hover:border-stone-400 focus:outline-hidden focus:ring-1 focus:ring-stone-900 appearance-none cursor-pointer transition-colors"
              >
                {!activeTripId && (
                  <option value="" disabled>
                    Preview saved trip...
                  </option>
                )}
                {trips.map((t) => (
                  <option key={t._id} value={t._id}>
                    {t.title} ({t.duration}d)
                  </option>
                ))}
              </select>
              <ChevronsUpDown className="w-3.5 h-3.5 text-stone-400 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            </div>
          )}

          {activeTrip && (
            <div className="flex items-center gap-1 border-l border-stone-200 pl-1.5">
              <button
                type="button"
                onClick={handleExportMarkdown}
                className="p-1.5 rounded-lg border border-stone-200 hover:bg-stone-50 text-stone-600 hover:text-amber-800 transition-colors cursor-pointer"
                title="Download Itinerary as Markdown (.md)"
                aria-label="Export Markdown"
              >
                <FileDown className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={handlePrintBrief}
                className="p-1.5 rounded-lg border border-stone-200 hover:bg-stone-50 text-stone-600 hover:text-stone-900 transition-colors cursor-pointer"
                title="Print Travel Brief / Export to PDF"
                aria-label="Print Travel Brief"
              >
                <Printer className="w-3.5 h-3.5" />
              </button>
            </div>
          )}

          {isOffline && activeTrip && (
            <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-800 text-[10px] font-semibold shrink-0">
              Offline • Read-Only
            </span>
          )}

          {activeTripId && (
            <button
              type="button"
              onClick={() => {
                setDeleteError(null);
                setShowDeleteModal(true);
              }}
              disabled={isLoadingTrips || isLoadingDetail || isDeleting || isOffline}
              className="p-1.5 rounded-lg border border-stone-200 hover:border-rose-300 hover:bg-rose-50 text-stone-500 hover:text-rose-600 transition-colors cursor-pointer disabled:opacity-50"
              title={isOffline ? 'Reconnect to delete itinerary' : 'Delete Active Itinerary'}
              aria-label="Delete Active Itinerary"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          )}

          <button
            type="button"
            onClick={onRefresh}
            disabled={isLoadingTrips || isLoadingDetail || isOffline}
            className="p-1.5 rounded-lg border border-stone-200 hover:bg-stone-50 text-stone-600 hover:text-stone-900 transition-colors cursor-pointer disabled:opacity-50"
            title={isOffline ? 'Reconnect to refresh from Atlas' : 'Refresh Trips and Plan from Atlas'}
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
      <div className="flex-1 overflow-y-auto p-3 md:p-6 space-y-6 print-full-width">
        {isLoadingDetail ? (
          <div className="h-64 flex flex-col items-center justify-center text-stone-400 gap-2.5">
            <RefreshCw className="w-6 h-6 animate-spin text-amber-600" />
            <span className="text-xs font-semibold text-stone-600">Syncing itinerary from Atlas...</span>
          </div>
        ) : !activeTrip ? (
          <div className="h-full min-h-[360px] md:min-h-[420px] flex flex-col items-center justify-center text-center p-6 md:p-8 bg-white border border-stone-200 rounded-2xl shadow-xs">
            <div className="w-14 h-14 rounded-2xl bg-amber-50 border border-amber-200/70 flex items-center justify-center text-amber-700 mb-3.5 shadow-2xs">
              <Compass className="w-7 h-7" />
            </div>
            <h3 className="text-base font-bold text-stone-900">No Trip Linked to This Chat Yet</h3>
            <p className="text-xs text-stone-500 max-w-sm mt-1 leading-relaxed">
              Ask Traventure Agent in chat to plan a new trip or open one of your saved itineraries—or preview any saved trip from the selector above.
            </p>
          </div>
        ) : viewMode === 'map' ? (
          <div className="h-full min-h-[360px] md:min-h-[540px]">
            <Suspense
              fallback={
                <div className="h-full min-h-[360px] md:min-h-[540px] flex flex-col items-center justify-center bg-white border border-stone-200/90 rounded-2xl text-stone-400 gap-2.5">
                  <RefreshCw className="w-6 h-6 animate-spin text-amber-600" />
                  <span className="text-xs font-semibold text-stone-600">Loading interactive map...</span>
                </div>
              }
            >
              <MapCanvas key={activeTrip._id} trip={activeTrip} />
            </Suspense>
          </div>
        ) : (
          <div className="space-y-6 max-w-4xl mx-auto print-full-width">
            {/* Trip Hero Card */}
            <div className="bg-white border border-stone-200/90 rounded-2xl p-6 shadow-xs relative overflow-hidden print-avoid-break">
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
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setViewMode('map')}
                    className="no-print hidden sm:inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200/80 transition-colors cursor-pointer"
                  >
                    <MapIcon className="w-3.5 h-3.5 text-amber-700" />
                    <span>View Map</span>
                  </button>
                  <div className="flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-stone-100 text-stone-700 capitalize border border-stone-200/60 shadow-2xs">
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                    {activeTrip.status}
                  </div>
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

              {/* Start-to-End Return Route Banner */}
              {activeTrip.routeOverview?.returnGuidance && (
                <div className="mt-4 pt-3.5 border-t border-stone-100 flex items-start gap-2.5 text-xs">
                  <div className="w-7 h-7 rounded-lg bg-stone-900 text-amber-400 flex items-center justify-center shrink-0">
                    <Route className="w-3.5 h-3.5" />
                  </div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5 font-bold text-stone-800 text-[11px]">
                      <span>Start: {activeTrip.routeOverview.startHub || activeTrip.destination}</span>
                      <span className="text-stone-400">→</span>
                      <span>Wrap-up: {activeTrip.routeOverview.endHub || activeTrip.destination}</span>
                      {activeTrip.routeOverview.returnDistanceKm != null && (
                        <span className="px-1.5 py-0.5 rounded bg-stone-100 border border-stone-200 text-stone-600 text-[10px] font-semibold">
                          ~{activeTrip.routeOverview.returnDistanceKm} km to gateway
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-stone-500 mt-0.5 leading-relaxed">
                      {activeTrip.routeOverview.returnGuidance}
                    </p>
                  </div>
                </div>
              )}
            </div>

            {/* Budget Breakdown Card */}
            {activeTrip.budgetBreakdown?.categories && activeTrip.budgetBreakdown.categories.length > 0 && (
              <div className="bg-white border border-stone-200/90 rounded-2xl p-5 shadow-xs space-y-3.5 print-avoid-break">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <div className="w-7 h-7 rounded-lg bg-amber-50 border border-amber-200/70 flex items-center justify-center text-amber-700">
                      <Wallet className="w-3.5 h-3.5" />
                    </div>
                    <div>
                      <h3 className="text-xs font-bold uppercase tracking-wider text-stone-700">
                        Budget Breakdown
                      </h3>
                      {activeTrip.budgetBreakdown.summary && (
                        <p className="text-[11px] text-stone-500">{activeTrip.budgetBreakdown.summary}</p>
                      )}
                    </div>
                  </div>
                  <div className="px-3 py-1 rounded-full bg-amber-50 border border-amber-200 text-amber-900 text-xs font-bold">
                    Total Est: {activeTrip.budgetBreakdown.totalEstimate || activeTrip.budget || 'Flexible'}
                  </div>
                </div>

                {/* Stacked Bar */}
                <div className="h-2 w-full rounded-full overflow-hidden bg-stone-100 flex">
                  {activeTrip.budgetBreakdown.categories.map((cat, idx) => {
                    const barColors = ['bg-amber-500', 'bg-stone-700', 'bg-teal-500', 'bg-indigo-500', 'bg-stone-400'];
                    const parsedPct = parseFloat(String(cat.percentage ?? 20));
                    const pct = Math.max(4, Number.isFinite(parsedPct) ? parsedPct : 20);
                    return (
                      <div
                        key={cat.category}
                        style={{ width: `${pct}%` }}
                        className={`${barColors[idx % barColors.length]} h-full`}
                        title={`${cat.category}: ${cat.estimatedAmount} (${pct}%)`}
                      />
                    );
                  })}
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                  {activeTrip.budgetBreakdown.categories.map((cat, idx) => {
                    const dotColors = ['bg-amber-500', 'bg-stone-700', 'bg-teal-500', 'bg-indigo-500', 'bg-stone-400'];
                    return (
                      <div
                        key={cat.category}
                        className="p-2.5 rounded-xl bg-stone-50/80 border border-stone-200/70 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-stone-800 flex items-center gap-1.5">
                            <span className={`w-2 h-2 rounded-full ${dotColors[idx % dotColors.length]}`} />
                            {cat.category}
                          </span>
                          <span className="font-bold text-stone-900">{cat.estimatedAmount}</span>
                        </div>
                        {(cat.percentage != null || cat.notes) && (
                          <p className="text-[10px] text-stone-500 mt-1 leading-snug">
                            {cat.percentage != null ? `${cat.percentage}% • ` : ''}
                            {cat.notes || ''}
                          </p>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Recommended Overnight Stay Hubs (Distance-Triggered) */}
            {activeTrip.recommendedStays && activeTrip.recommendedStays.length > 0 && (
              <div className="bg-white border border-stone-200/90 rounded-2xl p-5 shadow-xs space-y-3.5 print-avoid-break">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <div className="w-7 h-7 rounded-lg bg-indigo-50 border border-indigo-200/70 flex items-center justify-center text-indigo-700">
                      <BedDouble className="w-3.5 h-3.5" />
                    </div>
                    <div>
                      <h3 className="text-xs font-bold uppercase tracking-wider text-stone-700">
                        Recommended Stays ({activeTrip.recommendedStays.length} Base {activeTrip.recommendedStays.length === 1 ? 'Hub' : 'Hubs'})
                      </h3>
                      <p className="text-[11px] text-stone-500">
                        Anchored near each travel cluster so you stay close instead of commuting back late
                      </p>
                    </div>
                  </div>
                </div>

                <div className="space-y-3">
                  {activeTrip.recommendedStays.map((hub, hIdx) => (
                    <div
                      key={`${hub.hubArea}-${hIdx}`}
                      className="p-3.5 rounded-xl bg-indigo-50/40 border border-indigo-200/70 space-y-2.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="px-2 py-0.5 rounded-md bg-indigo-800 text-white text-[10px] font-bold">
                            {hub.nightsLabel || `Days ${hub.dayNumbers?.join(', ')}`}
                          </span>
                          <span className="text-xs font-bold text-stone-900">{hub.hubArea}</span>
                        </div>
                        {hub.distanceFromPreviousKm != null && hub.distanceFromPreviousKm >= 25 && (
                          <span className="px-2 py-0.5 rounded-full bg-white border border-indigo-200 text-indigo-800 text-[10px] font-semibold">
                            +{hub.distanceFromPreviousKm} km hub shift
                          </span>
                        )}
                      </div>
                      {hub.reason && (
                        <p className="text-[11px] text-stone-600 leading-relaxed">{hub.reason}</p>
                      )}
                      {hub.hotels && hub.hotels.length > 0 && (
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-1">
                          {hub.hotels.map((hotel) => {
                            const url =
                              hotel.googleMapsUrl ||
                              `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${hotel.name}, ${hub.hubArea}`)}`;
                            return (
                              <a
                                key={hotel.name}
                                href={url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="p-2.5 rounded-lg bg-white border border-indigo-100 hover:border-indigo-300 transition-colors flex flex-col justify-between gap-1 text-xs group"
                              >
                                <div className="font-semibold text-stone-900 group-hover:text-indigo-800 line-clamp-1 flex items-center justify-between gap-1">
                                  <span className="truncate">{hotel.name}</span>
                                  <ExternalLink className="w-3 h-3 shrink-0 opacity-50 group-hover:opacity-100" />
                                </div>
                                <div className="flex items-center gap-2 text-[10px] text-stone-500">
                                  {hotel.rating && (
                                    <span className="inline-flex items-center gap-0.5 text-amber-700 font-semibold">
                                      <Star className="w-2.5 h-2.5 fill-amber-500 text-amber-500" />
                                      {hotel.rating}
                                    </span>
                                  )}
                                  {hotel.priceLevel && <span>{hotel.priceLevel}</span>}
                                </div>
                              </a>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Daily Schedule Timeline */}
            <div className="space-y-3.5">
              {planEditError && (
                <div className="no-print p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <AlertTriangle className="w-4 h-4 shrink-0" />
                    <span>{planEditError}</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setPlanEditError(null)}
                    className="text-rose-500 hover:text-rose-800 cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 min-w-0">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-stone-500">
                    Day-by-Day Schedule ({activeTrip.tripPlan?.length || 0} Days)
                  </h3>
                  <span className="hidden sm:inline w-1 h-1 rounded-full bg-stone-400" />
                  <span className="text-[11px] text-stone-400">
                    {isSavingPlan ? 'Saving to Atlas...' : 'Atlas Real-Time Sync'}
                  </span>
                </div>

                {activeTrip.tripPlan && activeTrip.tripPlan.length > 0 && (
                  <button
                    type="button"
                    onClick={toggleAllDays}
                    className="no-print text-[11px] font-semibold text-amber-700 hover:text-amber-800 transition-colors cursor-pointer whitespace-nowrap shrink-0"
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
                  const activities = day.activities || [];
                  const stops = day.stops || [];
                  const isAddingActivityHere =
                    editingItem?.dayNumber === day.dayNumber &&
                    editingItem?.kind === 'activity' &&
                    editingItem?.index === null;
                  const isAddingStopHere =
                    editingItem?.dayNumber === day.dayNumber &&
                    editingItem?.kind === 'stop' &&
                    editingItem?.index === null;

                  return (
                    <div
                      key={day.dayNumber}
                      className="bg-white border border-stone-200 rounded-xl overflow-hidden shadow-2xs transition-all hover:border-stone-300 print-avoid-break"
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
                            <h4 className="text-xs font-bold text-stone-900 flex flex-wrap items-center gap-2">
                              <span>Day {day.dayNumber}: {day.dayType || 'Exploration'}</span>
                              {day.estimatedTravelKm != null && (
                                <span className="px-2 py-0.5 rounded-full bg-stone-100 border border-stone-200 text-stone-600 font-semibold text-[10px]">
                                  ~{day.estimatedTravelKm} km route
                                </span>
                              )}
                            </h4>
                            <span className="text-[11px] text-stone-500">
                              {activities.length} {activities.length === 1 ? 'stop' : 'stops'}
                              {day.hubArea ? ` • ${day.hubArea} zone` : ''}
                              {stops.length > 0 ? ` • ${stops.length} custom stops` : ''}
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
                          {(activities.length > 0 || onUpdateTripPlan) && (
                            <div>
                              <div className="flex items-center justify-between mb-2.5">
                                <div className="text-[10px] font-bold uppercase tracking-wider text-stone-400 flex items-center gap-1.5">
                                  <Sparkles className="w-3 h-3 text-amber-500" />
                                  Key Activities & Highlights
                                </div>
                                {onUpdateTripPlan && !isAddingActivityHere && (
                                  <button
                                    type="button"
                                    onClick={() => startAddItem(day.dayNumber, 'activity')}
                                    disabled={isSavingPlan}
                                    className="no-print inline-flex items-center gap-1 px-2.5 py-1 md:px-1.5 md:py-0.5 rounded-lg bg-amber-50/80 md:bg-transparent border border-amber-200/80 md:border-transparent text-[11px] font-semibold text-amber-800 hover:text-amber-900 cursor-pointer disabled:opacity-40 shrink-0"
                                  >
                                    <Plus className="w-3 h-3" />
                                    <span>Add Activity</span>
                                  </button>
                                )}
                              </div>
                              <div className="space-y-2">
                                {activities.map((act, idx) => {
                                  const isEditingHere =
                                    editingItem?.dayNumber === day.dayNumber &&
                                    editingItem?.kind === 'activity' &&
                                    editingItem?.index === idx;
                                  if (isEditingHere) {
                                    return <React.Fragment key={idx}>{renderItemEditor()}</React.Fragment>;
                                  }
                                  const badge = getActivityBadge(act.type);
                                  return (
                                    <div
                                      key={idx}
                                      className="group p-3 rounded-xl bg-white border border-stone-200/90 flex flex-col gap-1.5 text-xs shadow-2xs"
                                    >
                                      <div className="font-bold text-stone-900 leading-snug break-words">
                                        {act.place}
                                      </div>
                                      {act.reason && (
                                        <p className="text-stone-500 text-[11px] leading-relaxed">
                                          {act.reason}
                                        </p>
                                      )}
                                      {(act.time || act.type || onUpdateTripPlan) && (
                                        <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
                                          <div className="flex flex-wrap items-center gap-1.5 min-w-0">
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
                                          {renderItemActions(day.dayNumber, 'activity', idx, activities.length, act)}
                                        </div>
                                      )}
                                    </div>
                                  );
                                })}
                                {isAddingActivityHere && renderItemEditor()}
                              </div>
                            </div>
                          )}

                          {/* Stops & Dining */}
                          {(stops.length > 0 || onUpdateTripPlan) && (
                            <div>
                              <div className="flex items-center justify-between mb-2">
                                <div className="text-[10px] font-bold uppercase tracking-wider text-stone-400 flex items-center gap-1.5">
                                  <Utensils className="w-3 h-3 text-emerald-600" />
                                  Stops & Dining
                                </div>
                                {onUpdateTripPlan && !isAddingStopHere && (
                                  <button
                                    type="button"
                                    onClick={() => startAddItem(day.dayNumber, 'stop')}
                                    disabled={isSavingPlan}
                                    className="no-print inline-flex items-center gap-1 px-2.5 py-1 md:px-1.5 md:py-0.5 rounded-lg bg-emerald-50/80 md:bg-transparent border border-emerald-200/80 md:border-transparent text-[11px] font-semibold text-emerald-800 hover:text-emerald-900 cursor-pointer disabled:opacity-40 shrink-0"
                                  >
                                    <Plus className="w-3 h-3" />
                                    <span>Add Stop</span>
                                  </button>
                                )}
                              </div>
                              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                                {stops.map((stop, idx) => {
                                  const isEditingHere =
                                    editingItem?.dayNumber === day.dayNumber &&
                                    editingItem?.kind === 'stop' &&
                                    editingItem?.index === idx;
                                  if (isEditingHere) {
                                    return (
                                      <div key={idx} className="sm:col-span-2">
                                        {renderItemEditor()}
                                      </div>
                                    );
                                  }
                                  return (
                                    <div
                                      key={idx}
                                      className="group p-2.5 rounded-xl bg-white border border-emerald-100/90 flex flex-col gap-1.5 text-xs shadow-2xs"
                                    >
                                      <div className="flex items-start justify-between gap-2">
                                        <div className="font-semibold text-stone-800 leading-snug break-words min-w-0">
                                          {stop.place}
                                        </div>
                                        {stop.type && (
                                          <span className="text-[10px] text-emerald-700 font-semibold bg-emerald-50/80 px-1.5 py-0.5 rounded border border-emerald-200/60 shrink-0">
                                            {stop.type}
                                          </span>
                                        )}
                                      </div>
                                      {(stop.time || onUpdateTripPlan) && (
                                        <div className="flex flex-wrap items-center justify-between gap-2">
                                          <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                                            {stop.time && (
                                              <span className="text-[10px] font-semibold text-stone-600 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200/60">
                                                {stop.time}
                                              </span>
                                            )}
                                          </div>
                                          {renderItemActions(day.dayNumber, 'stop', idx, stops.length, stop)}
                                        </div>
                                      )}
                                    </div>
                                  );
                                })}
                              </div>
                              {isAddingStopHere && <div className="mt-2">{renderItemEditor()}</div>}
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>

            {/* Separate Flexible Places to Eat Around Your Route (Decoupled from Daily Schedule) */}
            {activeTrip.diningOptions && activeTrip.diningOptions.length > 0 && (
              <div className="bg-teal-50/50 border-2 border-teal-200/80 rounded-2xl p-5 shadow-xs space-y-3.5 print-avoid-break">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-xl bg-teal-600 text-white flex items-center justify-center shadow-2xs">
                      <Utensils className="w-4 h-4" />
                    </div>
                    <div>
                      <h3 className="text-xs font-bold uppercase tracking-wider text-teal-950">
                        Places to Eat Near Your Route (Flexible • Choose Anytime)
                      </h3>
                      <p className="text-[11px] text-teal-800/80">
                        Grouped by zone so you don&apos;t travel across town just for meals
                      </p>
                    </div>
                  </div>

                  {activeTrip.tripPlan && activeTrip.tripPlan.length > 1 && (
                    <div className="no-print flex items-center gap-1 flex-wrap">
                      <button
                        type="button"
                        onClick={() => setDiningDayFilter(null)}
                        className={`px-2 py-0.5 rounded-md text-[10px] font-semibold border cursor-pointer transition-colors ${
                          diningDayFilter === null
                            ? 'bg-teal-700 text-white border-teal-800'
                            : 'bg-white text-teal-800 border-teal-200 hover:bg-teal-100'
                        }`}
                      >
                        All Zones
                      </button>
                      {activeTrip.tripPlan.map((d) => (
                        <button
                          key={d.dayNumber}
                          type="button"
                          onClick={() => setDiningDayFilter(d.dayNumber)}
                          className={`px-2 py-0.5 rounded-md text-[10px] font-semibold border cursor-pointer transition-colors ${
                            diningDayFilter === d.dayNumber
                              ? 'bg-teal-700 text-white border-teal-800'
                              : 'bg-white text-teal-800 border-teal-200 hover:bg-teal-100'
                          }`}
                        >
                          D{d.dayNumber}
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {activeTrip.diningOptions
                    .filter(
                      (d) =>
                        diningDayFilter === null ||
                        !d.dayNumbers?.length ||
                        d.dayNumbers.includes(diningDayFilter)
                    )
                    .map((d) => {
                      const mapsUrl =
                        d.googleMapsUrl ||
                        `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${d.name}, ${d.area || activeTrip.destination || ''}`)}`;
                      return (
                        <a
                          key={`${d.name}-${d.area || ''}`}
                          href={mapsUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="p-3 rounded-xl bg-white border border-teal-200/80 hover:border-teal-400 transition-colors flex flex-col justify-between gap-1.5 shadow-2xs group"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <span className="font-bold text-xs text-stone-900 group-hover:text-teal-800">
                              {d.name}
                            </span>
                            {d.dayNumbers && d.dayNumbers.length > 0 && (
                              <span className="px-2 py-0.5 rounded-full bg-teal-50 border border-teal-200 text-teal-800 text-[10px] font-semibold shrink-0">
                                Days {d.dayNumbers.join(', ')}
                              </span>
                            )}
                          </div>
                          {d.area && (
                            <span className="text-[11px] font-medium text-teal-700">
                              Zone: {d.area}
                            </span>
                          )}
                          <div className="flex items-center justify-between gap-2 text-[10px] text-stone-500 pt-0.5">
                            <div className="flex items-center gap-2">
                              {d.rating && (
                                <span className="inline-flex items-center gap-0.5 text-amber-700 font-semibold">
                                  <Star className="w-2.5 h-2.5 fill-amber-500 text-amber-500" />
                                  {d.rating}
                                </span>
                              )}
                              {d.priceLevel && <span>{d.priceLevel}</span>}
                            </div>
                            <span className="text-teal-700 font-semibold inline-flex items-center gap-1">
                              Maps <ExternalLink className="w-2.5 h-2.5" />
                            </span>
                          </div>
                        </a>
                      );
                    })}
                </div>
              </div>
            )}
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
