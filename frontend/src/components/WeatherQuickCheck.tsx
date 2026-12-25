import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  Cloud,
  CloudLightning,
  CloudRain,
  CloudSnow,
  CloudSun,
  Droplets,
  MapPin,
  RefreshCw,
  Search,
  Sun,
  WifiOff,
  X,
} from 'lucide-react';
import { fetchWeather } from '../api';
import type { WeatherResponse } from '../types';

interface WeatherQuickCheckProps {
  defaultDestination?: string | null;
  isOnline: boolean;
  compact?: boolean;
  onClose?: () => void;
}

function renderConditionIcon(condition: string, code?: number | null) {
  const lower = condition.toLowerCase();
  if (lower.includes('thunder') || lower.includes('storm') || (code != null && code >= 95)) {
    return <CloudLightning className="w-5 h-5 text-amber-600" />;
  }
  if (lower.includes('snow') || lower.includes('sleet') || lower.includes('ice')) {
    return <CloudSnow className="w-5 h-5 text-sky-600" />;
  }
  if (lower.includes('rain') || lower.includes('drizzle') || lower.includes('shower')) {
    return <CloudRain className="w-5 h-5 text-sky-700" />;
  }
  if (lower.includes('clear') || lower.includes('sun')) {
    return <Sun className="w-5 h-5 text-amber-500" />;
  }
  if (lower.includes('partly') || lower.includes('mostly')) {
    return <CloudSun className="w-5 h-5 text-amber-600" />;
  }
  return <Cloud className="w-5 h-5 text-stone-500" />;
}

function formatDayLabel(dateStr: string, index: number): string {
  if (index === 0) return 'Today';
  const parsed = new Date(`${dateStr}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return dateStr;
  return parsed.toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' });
}

function formatTemp(value?: number | null): string {
  return typeof value === 'number' && Number.isFinite(value) ? `${Math.round(value)}°` : '—';
}

export const WeatherQuickCheck: React.FC<WeatherQuickCheckProps> = ({
  defaultDestination,
  isOnline,
  compact = false,
  onClose,
}) => {
  const initial = defaultDestination?.trim() || '';
  const [inputValue, setInputValue] = useState<string>(initial);
  const [submittedQuery, setSubmittedQuery] = useState<string>(initial);
  const [retryNonce, setRetryNonce] = useState<number>(0);
  const [result, setResult] = useState<{ query: string; nonce: number; data: WeatherResponse } | null>(null);
  const [fetchError, setFetchError] = useState<{ query: string; nonce: number; message: string } | null>(null);

  const hasQuery = submittedQuery.length > 0;
  const activeData =
    result && result.query === submittedQuery && result.nonce === retryNonce ? result.data : null;
  const activeError =
    fetchError && fetchError.query === submittedQuery && fetchError.nonce === retryNonce
      ? fetchError.message
      : null;
  const isLoading = isOnline && hasQuery && !activeData && !activeError;

  useEffect(() => {
    if (!isOnline || !submittedQuery) return;
    let cancelled = false;
    const targetQuery = submittedQuery;
    const targetNonce = retryNonce;

    async function load() {
      try {
        const data = await fetchWeather(targetQuery, 5);
        if (!cancelled) {
          setResult({ query: targetQuery, nonce: targetNonce, data });
        }
      } catch (err) {
        if (!cancelled) {
          const message = err instanceof Error ? err.message : 'Unable to load weather forecast.';
          setFetchError({ query: targetQuery, nonce: targetNonce, message });
        }
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
  }, [submittedQuery, isOnline, retryNonce]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = inputValue.trim();
    if (!trimmed) return;
    setFetchError(null);
    setResult(null);
    setSubmittedQuery(trimmed);
    setRetryNonce((n) => n + 1);
  };

  const handleRetry = () => {
    if (!submittedQuery) return;
    setFetchError(null);
    setResult(null);
    setRetryNonce((n) => n + 1);
  };

  const locationLabel = activeData
    ? [activeData.location.name, activeData.location.admin1, activeData.location.country]
        .filter(Boolean)
        .join(', ') || submittedQuery
    : submittedQuery;

  const providerLabel =
    activeData?.provider === 'openweathermap' ? 'OpenWeather' : 'Open-Meteo';

  return (
    <div
      className={`bg-white border border-stone-200 rounded-2xl shadow-sm overflow-hidden flex flex-col ${
        compact ? 'max-h-[80vh]' : 'w-full'
      }`}
    >
      {/* Header */}
      <div className="px-4 py-3 border-b border-stone-200 bg-stone-50/80 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <div className="w-7 h-7 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-700 flex items-center justify-center shrink-0">
            <CloudSun className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <h2 className="text-xs font-bold text-stone-900 tracking-tight truncate">
              Weather Quick-Check
            </h2>
            <p className="text-[10px] text-stone-500 truncate">
              Live conditions &amp; 5-day destination outlook
            </p>
          </div>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-stone-400 hover:text-stone-700 hover:bg-stone-200/60 transition-colors cursor-pointer"
            aria-label="Close weather panel"
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>

      {/* Destination Search */}
      <form onSubmit={handleSubmit} className="p-3 border-b border-stone-100 flex items-center gap-2">
        <div className="relative flex-1 min-w-0">
          <Search className="w-3.5 h-3.5 text-stone-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            placeholder="Search city or destination..."
            aria-label="Weather destination"
            className="w-full pl-8 pr-3 py-1.5 text-xs bg-stone-50 border border-stone-200 rounded-xl text-stone-900 placeholder:text-stone-400 focus:outline-hidden focus:border-amber-500 focus:bg-white transition-colors"
          />
        </div>
        <button
          type="submit"
          disabled={!inputValue.trim() || !isOnline}
          className="px-3 py-1.5 rounded-xl bg-stone-900 hover:bg-stone-800 text-white text-xs font-semibold transition-colors disabled:opacity-40 cursor-pointer shrink-0"
        >
          Check
        </button>
      </form>

      {/* Body */}
      <div className={`p-4 space-y-3 overflow-y-auto ${compact ? 'max-h-[60vh]' : ''}`}>
        {!isOnline ? (
          <div className="p-4 rounded-xl bg-amber-50 border border-amber-200/80 text-amber-900 text-xs flex items-start gap-2.5">
            <WifiOff className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
            <div>
              <p className="font-bold">You&apos;re currently offline</p>
              <p className="text-[11px] text-amber-800/90 mt-0.5 leading-relaxed">
                Live destination weather requires a connection. Reconnect to refresh forecasts.
              </p>
            </div>
          </div>
        ) : !hasQuery ? (
          <div className="py-6 px-3 text-center space-y-2">
            <div className="w-10 h-10 rounded-xl bg-stone-100 text-stone-500 flex items-center justify-center mx-auto">
              <CloudSun className="w-5 h-5" />
            </div>
            <p className="text-xs font-semibold text-stone-800">No destination selected</p>
            <p className="text-[11px] text-stone-500 leading-relaxed max-w-xs mx-auto">
              Enter a city above or open one of your saved trips to check live weather and the 5-day forecast.
            </p>
          </div>
        ) : isLoading ? (
          <div className="space-y-3 animate-pulse" aria-busy="true">
            <div className="h-20 rounded-xl bg-stone-100 border border-stone-200/60" />
            <div className="space-y-2">
              <div className="h-9 rounded-lg bg-stone-100" />
              <div className="h-9 rounded-lg bg-stone-100" />
              <div className="h-9 rounded-lg bg-stone-100" />
            </div>
          </div>
        ) : activeError ? (
          <div
            role="alert"
            className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs space-y-2.5"
          >
            <div className="flex items-start gap-2">
              <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
              <div className="min-w-0">
                <p className="font-bold">Could not load weather</p>
                <p className="text-[11px] text-rose-700 mt-0.5 break-words">{activeError}</p>
              </div>
            </div>
            <button
              type="button"
              onClick={handleRetry}
              className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-white border border-rose-200 hover:bg-rose-100/60 text-rose-800 text-[11px] font-semibold transition-colors cursor-pointer"
            >
              <RefreshCw className="w-3 h-3" />
              <span>Retry</span>
            </button>
          </div>
        ) : activeData ? (
          <>
            {/* Current Weather Summary */}
            <div className="p-3.5 rounded-xl bg-stone-900 text-stone-100 space-y-2.5">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-1 text-[11px] text-amber-400 font-semibold">
                    <MapPin className="w-3 h-3 shrink-0" />
                    <span className="truncate">{locationLabel}</span>
                  </div>
                  <div className="mt-1 flex items-baseline gap-2">
                    <span className="text-2xl font-extrabold tracking-tight text-white">
                      {formatTemp(activeData.current.temperature_c)}C
                    </span>
                    <span className="text-xs text-stone-300 font-medium truncate">
                      {activeData.current.condition}
                    </span>
                  </div>
                </div>
                <div className="w-10 h-10 rounded-xl bg-stone-800 border border-stone-700 flex items-center justify-center shrink-0">
                  {renderConditionIcon(activeData.current.condition, activeData.current.weather_code)}
                </div>
              </div>

              <div className="flex items-center justify-between pt-2 border-t border-stone-800 text-[11px] text-stone-400">
                <span className="inline-flex items-center gap-1">
                  <Droplets className="w-3 h-3 text-sky-400" />
                  Humidity:{' '}
                  <strong className="text-stone-200">
                    {activeData.current.humidity_pct != null
                      ? `${Math.round(activeData.current.humidity_pct)}%`
                      : '—'}
                  </strong>
                </span>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-stone-800 text-stone-300 font-medium">
                  {providerLabel}
                </span>
              </div>
            </div>

            {/* 5-Day Forecast */}
            {activeData.daily.length > 0 && (
              <div className="space-y-1.5">
                <h3 className="text-[10px] font-bold uppercase tracking-wider text-stone-400 px-0.5">
                  {activeData.daily.length}-Day Forecast
                </h3>
                <div className="divide-y divide-stone-100 border border-stone-200/80 rounded-xl overflow-hidden bg-stone-50/40">
                  {activeData.daily.map((day, idx) => (
                    <div
                      key={day.date}
                      className="px-3 py-2 flex items-center justify-between gap-2 text-xs bg-white"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="shrink-0">{renderConditionIcon(day.condition)}</span>
                        <div className="min-w-0">
                          <p className="font-semibold text-stone-900 text-[11.5px] truncate">
                            {formatDayLabel(day.date, idx)}
                          </p>
                          <p className="text-[10px] text-stone-500 truncate">{day.condition}</p>
                        </div>
                      </div>

                      <div className="flex items-center gap-2.5 shrink-0">
                        {day.precipitation_prob_pct != null && (
                          <span className="text-[10px] font-semibold text-sky-700 bg-sky-50 border border-sky-200/70 px-1.5 py-0.5 rounded-md">
                            {Math.round(day.precipitation_prob_pct)}%
                          </span>
                        )}
                        <div className="text-right font-semibold tabular-nums text-[11.5px]">
                          <span className="text-stone-900">{formatTemp(day.temp_max_c)}</span>
                          <span className="text-stone-400 mx-0.5">/</span>
                          <span className="text-stone-500">{formatTemp(day.temp_min_c)}</span>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        ) : null}
      </div>
    </div>
  );
};
