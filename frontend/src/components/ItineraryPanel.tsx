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
  Luggage
} from 'lucide-react';
import type { TripDetail, TripSummary } from '../types';

interface ItineraryPanelProps {
  trips: TripSummary[];
  activeTrip: TripDetail | null;
  activeTripId: string | null;
  isLoadingTrips: boolean;
  isLoadingDetail: boolean;
  onSelectTrip: (id: string) => Promise<void>;
  onRefresh: () => Promise<void>;
}

export const ItineraryPanel: React.FC<ItineraryPanelProps> = ({
  trips,
  activeTrip,
  activeTripId,
  isLoadingTrips,
  isLoadingDetail,
  onSelectTrip,
  onRefresh,
}) => {
  const [expandedDays, setExpandedDays] = useState<Record<number, boolean>>({});

  const toggleDay = (dayNum: number) => {
    setExpandedDays((prev) => ({
      ...prev,
      [dayNum]: prev[dayNum] !== undefined ? !prev[dayNum] : false, // default true if undefined
    }));
  };

  const isDayExpanded = (dayNum: number) => {
    return expandedDays[dayNum] !== false; // default open
  };

  return (
    <div className="flex flex-col h-full bg-stone-50 overflow-hidden">
      {/* Header & Trip Selector Bar */}
      <div className="px-6 py-4 bg-white border-b border-stone-200 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-amber-100 text-amber-800 flex items-center justify-center">
            <Luggage className="w-4 h-4" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-stone-900 tracking-tight">Active Itinerary Canvas</h2>
            <p className="text-xs text-stone-500">
              {trips.length} saved trip{trips.length === 1 ? '' : 's'} in Atlas
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {trips.length > 0 && (
            <select
              value={activeTripId || ''}
              onChange={(e) => onSelectTrip(e.target.value)}
              disabled={isLoadingTrips || isLoadingDetail}
              className="text-xs font-medium bg-stone-50 border border-stone-200 rounded-lg px-3 py-1.5 text-stone-700 hover:border-stone-300 focus:outline-hidden focus:ring-1 focus:ring-stone-900"
            >
              {trips.map((t) => (
                <option key={t._id} value={t._id}>
                  {t.title} ({t.duration}d)
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            onClick={onRefresh}
            disabled={isLoadingTrips || isLoadingDetail}
            className="p-1.5 rounded-lg border border-stone-200 hover:bg-stone-50 text-stone-600 hover:text-stone-900 transition-colors cursor-pointer disabled:opacity-50"
            title="Refresh Trips and Active Plan"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoadingTrips || isLoadingDetail ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {/* Main Content Area */}
      <div className="flex-1 overflow-y-auto p-6 space-y-6">
        {isLoadingDetail ? (
          <div className="h-64 flex flex-col items-center justify-center text-stone-400 gap-2">
            <RefreshCw className="w-6 h-6 animate-spin text-stone-500" />
            <span className="text-xs font-medium">Loading itinerary details...</span>
          </div>
        ) : !activeTrip ? (
          <div className="h-full min-h-[400px] flex flex-col items-center justify-center text-center p-8 bg-white border border-stone-200/80 rounded-2xl">
            <div className="w-12 h-12 rounded-xl bg-stone-100 flex items-center justify-center text-stone-400 mb-3">
              <Luggage className="w-6 h-6" />
            </div>
            <h3 className="text-base font-semibold text-stone-800">No Trip Selected</h3>
            <p className="text-xs text-stone-500 max-w-sm mt-1 leading-relaxed">
              Select an existing trip from the dropdown above, or use the chat to create an itinerary with live route and place discovery.
            </p>
          </div>
        ) : (
          <div className="space-y-6 max-w-4xl mx-auto">
            {/* Trip Hero Card */}
            <div className="bg-white border border-stone-200 rounded-2xl p-6 shadow-xs">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-amber-50 text-amber-800 border border-amber-200/60 mb-2">
                    <MapPin className="w-3 h-3 text-amber-600" />
                    {activeTrip.destination || 'Destination'}
                  </div>
                  <h1 className="text-xl font-bold text-stone-900 tracking-tight">
                    {activeTrip.title}
                  </h1>
                </div>
                <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-stone-100 text-stone-700 capitalize">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                  {activeTrip.status}
                </div>
              </div>

              {activeTrip.description && (
                <p className="text-xs text-stone-600 mt-3 leading-relaxed border-t border-stone-100 pt-3">
                  {activeTrip.description}
                </p>
              )}

              {/* Key Metrics */}
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 mt-4 pt-4 border-t border-stone-100 text-xs">
                <div className="flex items-center gap-2 text-stone-600">
                  <Calendar className="w-4 h-4 text-stone-400" />
                  <div>
                    <span className="block text-[10px] uppercase font-semibold text-stone-400">Duration</span>
                    <span className="font-medium text-stone-800">{activeTrip.duration || 'N/A'} Days</span>
                  </div>
                </div>

                <div className="flex items-center gap-2 text-stone-600">
                  <Wallet className="w-4 h-4 text-stone-400" />
                  <div>
                    <span className="block text-[10px] uppercase font-semibold text-stone-400">Budget</span>
                    <span className="font-medium text-stone-800">{activeTrip.budget || 'Flexible'}</span>
                  </div>
                </div>

                <div className="flex items-center gap-2 text-stone-600">
                  <Clock className="w-4 h-4 text-stone-400" />
                  <div>
                    <span className="block text-[10px] uppercase font-semibold text-stone-400">Created</span>
                    <span className="font-medium text-stone-800">
                      {activeTrip.created_at ? new Date(activeTrip.created_at).toLocaleDateString() : 'Recent'}
                    </span>
                  </div>
                </div>
              </div>
            </div>

            {/* Daily Timeline */}
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-bold uppercase tracking-wider text-stone-400">
                  Day-by-Day Schedule ({activeTrip.tripPlan?.length || 0} Days)
                </h3>
                <span className="text-xs text-stone-500">Live synced from MongoDB</span>
              </div>

              {(!activeTrip.tripPlan || activeTrip.tripPlan.length === 0) ? (
                <div className="p-8 text-center bg-white border border-dashed border-stone-300 rounded-xl">
                  <Sparkles className="w-6 h-6 text-stone-400 mx-auto mb-2" />
                  <p className="text-xs text-stone-500">
                    No itinerary days generated yet. Ask the chat agent to generate daily plans for this trip!
                  </p>
                </div>
              ) : (
                activeTrip.tripPlan.map((day) => {
                  const expanded = isDayExpanded(day.dayNumber);
                  return (
                    <div
                      key={day.dayNumber}
                      className="bg-white border border-stone-200 rounded-xl overflow-hidden shadow-xs transition-all"
                    >
                      {/* Day Header Accordion Toggle */}
                      <button
                        type="button"
                        onClick={() => toggleDay(day.dayNumber)}
                        className="w-full px-5 py-4 flex items-center justify-between hover:bg-stone-50/70 transition-colors text-left cursor-pointer"
                      >
                        <div className="flex items-center gap-3">
                          <span className="w-7 h-7 rounded-lg bg-stone-900 text-stone-100 text-xs font-bold flex items-center justify-center">
                            D{day.dayNumber}
                          </span>
                          <div>
                            <h4 className="text-sm font-semibold text-stone-900">
                              Day {day.dayNumber}: {day.dayType || 'Exploration'}
                            </h4>
                            <span className="text-[11px] text-stone-500">
                              {(day.activities?.length || 0)} activities • {(day.stops?.length || 0)} stops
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
                        <div className="px-5 pb-5 pt-2 border-t border-stone-100 space-y-4">
                          {/* Activities */}
                          {day.activities && day.activities.length > 0 && (
                            <div>
                              <div className="text-[11px] font-semibold uppercase tracking-wider text-stone-400 mb-2 flex items-center gap-1.5">
                                <Sparkles className="w-3 h-3 text-amber-500" />
                                Key Activities & Highlights
                              </div>
                              <div className="space-y-2.5">
                                {day.activities.map((act, idx) => (
                                  <div
                                    key={idx}
                                    className="p-3 rounded-lg bg-stone-50 border border-stone-200/80 flex flex-col gap-1 text-xs"
                                  >
                                    <div className="flex items-center justify-between gap-2">
                                      <span className="font-semibold text-stone-900">{act.place}</span>
                                      <div className="flex items-center gap-2">
                                        {act.time && (
                                          <span className="px-2 py-0.5 rounded bg-white border border-stone-200 text-stone-600 font-medium text-[10px]">
                                            {act.time}
                                          </span>
                                        )}
                                        {act.type && (
                                          <span className="px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200/60 font-medium text-[10px]">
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
                                ))}
                              </div>
                            </div>
                          )}

                          {/* Stops & Culinary */}
                          {day.stops && day.stops.length > 0 && (
                            <div>
                              <div className="text-[11px] font-semibold uppercase tracking-wider text-stone-400 mb-2 flex items-center gap-1.5">
                                <Utensils className="w-3 h-3 text-emerald-600" />
                                Stops & Dining
                              </div>
                              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                                {day.stops.map((stop, idx) => (
                                  <div
                                    key={idx}
                                    className="p-2.5 rounded-lg bg-emerald-50/40 border border-emerald-100 flex items-center justify-between text-xs"
                                  >
                                    <div>
                                      <div className="font-medium text-stone-800">{stop.place}</div>
                                      {stop.type && (
                                        <span className="text-[10px] text-emerald-700">{stop.type}</span>
                                      )}
                                    </div>
                                    {stop.time && (
                                      <span className="text-[10px] font-medium text-stone-500 bg-white px-1.5 py-0.5 rounded border border-emerald-200/50">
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
    </div>
  );
};

