import React, { useEffect, useRef, useState, useMemo } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import {
  Layers,
  Maximize,
  AlertCircle,
  Utensils,
  BedDouble,
} from 'lucide-react';
import type { TripDetail, GeocodeResult, GeocodeBatchResponse } from '../types';
import { batchGeocode } from '../api';

interface MapCanvasProps {
  trip: TripDetail;
}

interface MappedPlace {
  place: string;
  dayNumber: number;
  stepIndex: number;
  time?: string;
  type?: string;
  reason?: string;
  category: 'activity' | 'stop';
  lat: number;
  lng: number;
  source: string;
}

// Persistent client-side cache & in-flight deduplication (survives Timeline <-> Map toggles & StrictMode double mounts)
const _CLIENT_COORD_CACHE = new Map<
  string,
  { results: Record<string, GeocodeResult | null>; destinationCoords: GeocodeResult | null }
>();
const _INFLIGHT_BATCH = new Map<string, Promise<GeocodeBatchResponse>>();

// Day color palette (consistent with TraVenture styling)
const DAY_COLORS = [
  { hex: '#d97706', bg: 'bg-amber-600', lightBg: 'bg-amber-50', text: 'text-amber-800', border: 'border-amber-300' }, // Day 1
  { hex: '#4f46e5', bg: 'bg-indigo-600', lightBg: 'bg-indigo-50', text: 'text-indigo-800', border: 'border-indigo-300' }, // Day 2
  { hex: '#059669', bg: 'bg-emerald-600', lightBg: 'bg-emerald-50', text: 'text-emerald-800', border: 'border-emerald-300' }, // Day 3
  { hex: '#e11d48', bg: 'bg-rose-600', lightBg: 'bg-rose-50', text: 'text-rose-800', border: 'border-rose-300' }, // Day 4
  { hex: '#7c3aed', bg: 'bg-purple-600', lightBg: 'bg-purple-50', text: 'text-purple-800', border: 'border-purple-300' }, // Day 5
  { hex: '#0891b2', bg: 'bg-cyan-600', lightBg: 'bg-cyan-50', text: 'text-cyan-800', border: 'border-cyan-300' }, // Day 6+
];

function getDayColor(dayNum: number) {
  const idx = Math.max(0, dayNum - 1) % DAY_COLORS.length;
  return DAY_COLORS[idx];
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function isDiningLikeStop(type?: string, place?: string): boolean {
  const hay = `${type || ''} ${place || ''}`.toLowerCase();
  return /meal|dining|lunch|dinner|breakfast|cafe|food|restaurant|dhaba|kulcha|tea|coffee|snack/.test(hay);
}

export const MapCanvas: React.FC<MapCanvasProps> = ({ trip }) => {
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapInstanceRef = useRef<L.Map | null>(null);
  const markersLayerRef = useRef<L.LayerGroup | null>(null);
  const linesLayerRef = useRef<L.LayerGroup | null>(null);

  const [selectedDay, setSelectedDay] = useState<number | null>(null); // null = all days
  const [showDiningLayer, setShowDiningLayer] = useState<boolean>(true);
  const [showStaysLayer, setShowStaysLayer] = useState<boolean>(true);
  const [coordinatesMap, setCoordinatesMap] = useState<Record<string, GeocodeResult | null>>({});
  const [destinationCoords, setDestinationCoords] = useState<GeocodeResult | null>(trip.destinationCoords || null);
  const [isLoadingCoords, setIsLoadingCoords] = useState<boolean>(false);
  const [geocodeError, setGeocodeError] = useState<string | null>(null);

  // Extract inline coordinates already saved in MongoDB + identify only places that still need resolution
  const { inlineCoords, missingPlaces } = useMemo(() => {
    const inline: Record<string, GeocodeResult> = {};
    const missing: string[] = [];

    const recordPlace = (name?: string, lat?: number, lng?: number, source?: string) => {
      if (!name) return;
      if (typeof lat === 'number' && typeof lng === 'number') {
        inline[name] = { lat, lng, name, source: source || 'stored' };
      } else if (!inline[name] && !missing.includes(name)) {
        missing.push(name);
      }
    };

    if (trip.tripPlan) {
      for (const day of trip.tripPlan) {
        day.activities?.forEach((act) => recordPlace(act.place, act.lat, act.lng, act.geocodeSource));
        day.stops?.forEach((stop) => recordPlace(stop.place, stop.lat, stop.lng, stop.geocodeSource));
      }
    }

    return { inlineCoords: inline, missingPlaces: missing };
  }, [trip]);

  // Load coordinates instantly from inline trip JSON / client cache, calling batchGeocode ONLY for missing places
  useEffect(() => {
    let isCancelled = false;

    setSelectedDay(null);
    setGeocodeError(null);

    const cacheKey = `${trip._id}::${missingPlaces.join('|')}`;
    const cached = _CLIENT_COORD_CACHE.get(cacheKey);

    if (missingPlaces.length === 0) {
      setCoordinatesMap(inlineCoords);
      setDestinationCoords(trip.destinationCoords || null);
      setIsLoadingCoords(false);
      return;
    }

    if (cached) {
      setCoordinatesMap({ ...inlineCoords, ...cached.results });
      setDestinationCoords(trip.destinationCoords || cached.destinationCoords);
      setIsLoadingCoords(false);
      return;
    }

    // Populate any inline coords right away while only missing items resolve
    setCoordinatesMap(inlineCoords);
    setDestinationCoords(trip.destinationCoords || null);
    setIsLoadingCoords(true);

    async function loadMissingCoordinates() {
      try {
        let pending = _INFLIGHT_BATCH.get(cacheKey);
        if (!pending) {
          pending = batchGeocode(missingPlaces, trip.destination, trip._id);
          _INFLIGHT_BATCH.set(cacheKey, pending);
        }
        const resp = await pending;
        _INFLIGHT_BATCH.delete(cacheKey);

        const resolvedResults = resp.results || {};
        const resolvedDest = resp.destination_coords || trip.destinationCoords || null;
        _CLIENT_COORD_CACHE.set(cacheKey, {
          results: resolvedResults,
          destinationCoords: resolvedDest,
        });

        if (!isCancelled) {
          setCoordinatesMap({ ...inlineCoords, ...resolvedResults });
          if (resolvedDest) {
            setDestinationCoords(resolvedDest);
          }
        }
      } catch (err: unknown) {
        _INFLIGHT_BATCH.delete(cacheKey);
        if (!isCancelled) {
          const msg = err instanceof Error ? err.message : 'Failed to geocode places';
          setGeocodeError(msg);
        }
      } finally {
        if (!isCancelled) {
          setIsLoadingCoords(false);
        }
      }
    }

    void loadMissingCoordinates();

    return () => {
      isCancelled = true;
    };
  }, [trip._id, trip.destination, trip.destinationCoords, inlineCoords, missingPlaces]);

  // Flatten places into structured mapped list with coordinates
  const mappedPlaces: MappedPlace[] = useMemo(() => {
    const results: MappedPlace[] = [];
    if (!trip.tripPlan) return results;

    trip.tripPlan.forEach((day) => {
      let stepCounter = 1;

      // Add activities
      if (day.activities) {
        day.activities.forEach((act) => {
          const coords = coordinatesMap[act.place];
          if (coords) {
            results.push({
              place: act.place,
              dayNumber: day.dayNumber,
              stepIndex: stepCounter++,
              time: act.time,
              type: act.type,
              reason: act.reason,
              category: 'activity',
              lat: coords.lat,
              lng: coords.lng,
              source: coords.source,
            });
          }
        });
      }

      // Add stops / dining
      if (day.stops) {
        day.stops.forEach((stop) => {
          const coords = coordinatesMap[stop.place];
          if (coords) {
            results.push({
              place: stop.place,
              dayNumber: day.dayNumber,
              stepIndex: stepCounter++,
              time: stop.time,
              type: stop.type,
              category: 'stop',
              lat: coords.lat,
              lng: coords.lng,
              source: coords.source,
            });
          }
        });
      }
    });

    return results;
  }, [trip, coordinatesMap]);

  // Filtered places according to selectedDay
  const filteredPlaces = useMemo(() => {
    if (selectedDay === null) return mappedPlaces;
    return mappedPlaces.filter((p) => p.dayNumber === selectedDay);
  }, [mappedPlaces, selectedDay]);

  // Initialize Leaflet Map once on mount and observe container size changes
  useEffect(() => {
    const container = mapContainerRef.current;
    if (!container || mapInstanceRef.current) return;

    const map = L.map(container, {
      center: [28.6139, 77.2090],
      zoom: 12,
      zoomControl: false,
      zoomAnimation: false,
    });

    // Add zoom control to top-right
    L.control.zoom({ position: 'topright' }).addTo(map);

    // High quality OpenStreetMap tiles
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors',
    }).addTo(map);

    // Layer groups for markers & lines
    const markersLayer = L.layerGroup().addTo(map);
    const linesLayer = L.layerGroup().addTo(map);

    markersLayerRef.current = markersLayer;
    linesLayerRef.current = linesLayer;
    mapInstanceRef.current = map;

    // Keep Leaflet synchronized when layout panels or sidebar toggle resize the container
    const resizeObserver = new ResizeObserver(() => {
      map.invalidateSize({ pan: false });
    });
    resizeObserver.observe(container);

    const initTimer = window.setTimeout(() => {
      map.invalidateSize({ pan: false });
    }, 150);

    return () => {
      window.clearTimeout(initTimer);
      resizeObserver.disconnect();
      map.stop();
      map.remove();
      mapInstanceRef.current = null;
      markersLayerRef.current = null;
      linesLayerRef.current = null;
    };
  }, []);

  // Render markers and polylines whenever filteredPlaces, layer toggles, or trip metadata changes
  useEffect(() => {
    const map = mapInstanceRef.current;
    const markersLayer = markersLayerRef.current;
    const linesLayer = linesLayerRef.current;

    if (!map || !markersLayer || !linesLayer) return;

    markersLayer.clearLayers();
    linesLayer.clearLayers();

    const visibleDining = showDiningLayer
      ? (trip.diningOptions || []).filter(
          (d) =>
            typeof d.lat === 'number' &&
            typeof d.lng === 'number' &&
            (selectedDay === null || !d.dayNumbers?.length || d.dayNumbers.includes(selectedDay))
        )
      : [];

    const visibleStays = showStaysLayer
      ? (trip.recommendedStays || []).filter(
          (s) =>
            typeof s.centerLat === 'number' &&
            typeof s.centerLng === 'number' &&
            (selectedDay === null || !s.dayNumbers?.length || s.dayNumbers.includes(selectedDay))
        )
      : [];

    if (filteredPlaces.length === 0 && visibleDining.length === 0 && visibleStays.length === 0) {
      if (destinationCoords) {
        map.setView([destinationCoords.lat, destinationCoords.lng], 12);
      }
      return;
    }

    const bounds = L.latLngBounds([]);

    // 1. Chronological route points ONLY (exclude dining-type items from numbered route polylines)
    const dayGroups: Record<number, MappedPlace[]> = {};
    const orderedRouteDays: number[] = [];

    filteredPlaces.forEach((p) => {
      const diningStop = p.category === 'stop' && isDiningLikeStop(p.type, p.place);
      if (!diningStop) {
        if (!dayGroups[p.dayNumber]) {
          dayGroups[p.dayNumber] = [];
          orderedRouteDays.push(p.dayNumber);
        }
        dayGroups[p.dayNumber].push(p);
      }

      const color = getDayColor(p.dayNumber);
      const markerHtml = diningStop
        ? `
        <div style="
          display: flex;
          align-items: center;
          justify-content: center;
          width: 28px;
          height: 28px;
          border-radius: 8px;
          background: #0d9488;
          color: #ffffff;
          font-size: 13px;
          box-shadow: 0 3px 6px rgba(13,148,136,0.35);
          border: 2px solid #ccfbf1;
          cursor: pointer;
        ">🍽</div>
      `
        : `
        <div style="
          display: flex;
          align-items: center;
          justify-content: center;
          width: 32px;
          height: 32px;
          border-radius: 9999px;
          background: ${color.hex};
          color: #ffffff;
          font-weight: 700;
          font-size: 11px;
          box-shadow: 0 4px 6px -1px rgba(0,0,0,0.25), 0 2px 4px -2px rgba(0,0,0,0.15);
          border: 2px solid #ffffff;
          cursor: pointer;
          transition: transform 0.15s ease-in-out;
        " onmouseover="this.style.transform='scale(1.15)'" onmouseout="this.style.transform='scale(1)'">
          D${p.dayNumber}
        </div>
      `;

      const customIcon = L.divIcon({
        html: markerHtml,
        className: 'traventure-map-marker',
        iconSize: diningStop ? [28, 28] : [32, 32],
        iconAnchor: diningStop ? [14, 14] : [16, 16],
        popupAnchor: [0, -18],
      });

      const marker = L.marker([p.lat, p.lng], { icon: customIcon });
      const googleMapsQuery = encodeURIComponent(`${p.place}, ${trip.destination || ''}`);
      const safePlace = escapeHtml(p.place);
      const safeTime = p.time ? escapeHtml(p.time) : '';
      const safeType = p.type ? escapeHtml(p.type) : '';
      const safeReason = p.reason ? escapeHtml(p.reason) : '';
      const badgeLabel = diningStop
        ? 'Flexible Dining Stop • Anytime'
        : `Day ${p.dayNumber} • Step ${p.stepIndex}`;
      const badgeColor = diningStop ? '#0d9488' : color.hex;

      const popupContent = `
        <div style="font-family: inherit; font-size: 12px; max-width: 260px; padding: 2px 0;">
          <div style="display: flex; align-items: center; justify-content: space-between; gap: 6px; margin-bottom: 4px;">
            <span style="background: ${badgeColor}; color: #fff; font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 4px;">
              ${badgeLabel}
            </span>
            ${safeTime ? `<span style="color: #78716c; font-size: 11px; font-weight: 600;">${safeTime}</span>` : ''}
          </div>
          <h4 style="margin: 4px 0 2px 0; font-weight: 700; font-size: 13px; color: #1c1917;">
            ${safePlace}
          </h4>
          ${safeType ? `
            <div style="display: inline-block; margin-bottom: 6px; padding: 1px 6px; background: #f5f5f4; border: 1px solid #e7e5e4; border-radius: 4px; font-size: 10px; font-weight: 600; color: #57534e;">
              ${safeType}
            </div>
          ` : ''}
          ${safeReason ? `
            <p style="margin: 0 0 8px 0; color: #57534e; font-size: 11px; line-height: 1.4;">
              ${safeReason}
            </p>
          ` : ''}
          <div style="border-top: 1px solid #e7e5e4; padding-top: 6px; margin-top: 4px;">
            <a href="https://www.google.com/maps/search/?api=1&query=${googleMapsQuery}" target="_blank" rel="noopener noreferrer" style="color: #b45309; font-weight: 600; font-size: 11px; text-decoration: none; display: inline-flex; align-items: center; gap: 4px;">
              Open in Google Maps &rarr;
            </a>
          </div>
        </div>
      `;

      marker.bindPopup(popupContent);
      markersLayer.addLayer(marker);
      bounds.extend([p.lat, p.lng]);
    });

    // 2. Render curated Dining Options completely separate from numbered schedule pins & polylines
    visibleDining.forEach((d) => {
      if (typeof d.lat !== 'number' || typeof d.lng !== 'number') return;
      const diningHtml = `
        <div style="
          display: flex;
          align-items: center;
          justify-content: center;
          width: 28px;
          height: 28px;
          border-radius: 8px;
          background: #0d9488;
          color: #ffffff;
          font-size: 13px;
          box-shadow: 0 3px 6px rgba(13,148,136,0.35);
          border: 2px solid #ccfbf1;
          cursor: pointer;
        " title="Place to Eat">🍽</div>
      `;
      const icon = L.divIcon({
        html: diningHtml,
        className: 'traventure-dining-marker',
        iconSize: [28, 28],
        iconAnchor: [14, 14],
        popupAnchor: [0, -16],
      });
      const marker = L.marker([d.lat, d.lng], { icon });
      const mapsUrl =
        d.googleMapsUrl ||
        `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${d.name}, ${d.area || trip.destination || ''}`)}`;
      const safeDays = d.dayNumbers?.length ? `Near Days ${d.dayNumbers.join(', ')}` : 'Flexible Anytime';
      const popup = `
        <div style="font-family: inherit; font-size: 12px; max-width: 250px; padding: 2px 0;">
          <span style="background: #0d9488; color: #fff; font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 4px; display: inline-block; margin-bottom: 4px;">
            Place to Eat • ${escapeHtml(safeDays)}
          </span>
          <h4 style="margin: 2px 0 3px 0; font-weight: 700; font-size: 13px; color: #1c1917;">${escapeHtml(d.name)}</h4>
          ${d.area ? `<div style="font-size: 11px; color: #0f766e; font-weight: 600; margin-bottom: 4px;">Zone: ${escapeHtml(d.area)}</div>` : ''}
          <div style="font-size: 11px; color: #57534e; margin-bottom: 6px;">
            ${d.rating ? `⭐ ${d.rating}` : ''} ${d.priceLevel ? `• ${escapeHtml(d.priceLevel)}` : ''}
          </div>
          ${d.address ? `<div style="font-size: 10px; color: #78716c; margin-bottom: 6px;">${escapeHtml(d.address)}</div>` : ''}
          <a href="${mapsUrl}" target="_blank" rel="noopener noreferrer" style="color: #0f766e; font-weight: 600; font-size: 11px; text-decoration: none;">
            Open in Google Maps &rarr;
          </a>
        </div>
      `;
      marker.bindPopup(popup);
      markersLayer.addLayer(marker);
      bounds.extend([d.lat, d.lng]);
    });

    // 3. Render Stay Hubs (Indigo rounded pins)
    visibleStays.forEach((hub) => {
      if (typeof hub.centerLat !== 'number' || typeof hub.centerLng !== 'number') return;
      const stayHtml = `
        <div style="
          display: flex;
          align-items: center;
          justify-content: center;
          width: 30px;
          height: 30px;
          border-radius: 9px;
          background: #3730a3;
          color: #ffffff;
          font-size: 13px;
          box-shadow: 0 3px 8px rgba(55,48,163,0.35);
          border: 2px solid #e0e7ff;
          cursor: pointer;
        " title="Recommended Stay Hub">🏨</div>
      `;
      const icon = L.divIcon({
        html: stayHtml,
        className: 'traventure-stay-marker',
        iconSize: [30, 30],
        iconAnchor: [15, 15],
        popupAnchor: [0, -16],
      });
      const marker = L.marker([hub.centerLat, hub.centerLng], { icon });
      const hotelItems = (hub.hotels || [])
        .map(
          (h) =>
            `<li style="margin: 2px 0;"><strong>${escapeHtml(h.name)}</strong>${h.rating ? ` (${h.rating}★)` : ''}${h.priceLevel ? ` • ${escapeHtml(h.priceLevel)}` : ''}</li>`
        )
        .join('');
      const popup = `
        <div style="font-family: inherit; font-size: 12px; max-width: 265px; padding: 2px 0;">
          <span style="background: #3730a3; color: #fff; font-size: 10px; font-weight: 700; padding: 1px 6px; border-radius: 4px; display: inline-block; margin-bottom: 4px;">
            Stay Hub • ${escapeHtml(hub.nightsLabel || 'Base Stay')}
          </span>
          <h4 style="margin: 2px 0 4px 0; font-weight: 700; font-size: 13px; color: #1c1917;">${escapeHtml(hub.hubArea)}</h4>
          ${hub.reason ? `<p style="margin: 0 0 6px 0; font-size: 11px; color: #57534e; line-height: 1.35;">${escapeHtml(hub.reason)}</p>` : ''}
          ${hotelItems ? `<ul style="margin: 0; padding-left: 14px; font-size: 11px; color: #312e81;">${hotelItems}</ul>` : ''}
        </div>
      `;
      marker.bindPopup(popup);
      markersLayer.addLayer(marker);
      bounds.extend([hub.centerLat, hub.centerLng]);
    });

    // 4. Draw continuous route polylines across route activities
    Object.entries(dayGroups).forEach(([dayNumStr, places]) => {
      if (places.length < 2) return;
      const dayNum = parseInt(dayNumStr, 10);
      const color = getDayColor(dayNum);
      const latLngs: [number, number][] = places.map((p) => [p.lat, p.lng]);

      const polyline = L.polyline(latLngs, {
        color: color.hex,
        weight: 3,
        opacity: 0.8,
      });
      linesLayer.addLayer(polyline);
    });

    // 5. Connect Start/Departure Gateway & Return Loop Leg (on All Days or final day)
    const originCoords = trip.routeOverview?.originCoords;
    if (originCoords && typeof originCoords.lat === 'number' && typeof originCoords.lng === 'number') {
      const sortedDays = [...orderedRouteDays].sort((a, b) => a - b);
      const lastDayNum = sortedDays[sortedDays.length - 1];
      const lastDayPlaces = lastDayNum ? dayGroups[lastDayNum] : undefined;
      const totalDaysCount = trip.tripPlan?.length || 0;

      if (selectedDay === null || selectedDay === 1 || selectedDay === totalDaysCount) {
        const startIcon = L.divIcon({
          html: `<div style="display:flex;align-items:center;justify-content:center;width:28px;height:28px;border-radius:9999px;background:#1c1917;color:#fbbf24;font-size:13px;border:2px solid #ffffff;box-shadow:0 3px 6px rgba(0,0,0,0.3);">⚑</div>`,
          className: 'traventure-origin-marker',
          iconSize: [28, 28],
          iconAnchor: [14, 14],
        });
        const startMarker = L.marker([originCoords.lat, originCoords.lng], { icon: startIcon });
        startMarker.bindPopup(
          `<div style="font-size:12px;"><strong>Start / Return Gateway:</strong><br/>${escapeHtml(trip.routeOverview?.startHub || originCoords.name || trip.destination || 'Origin')}</div>`
        );
        markersLayer.addLayer(startMarker);
        bounds.extend([originCoords.lat, originCoords.lng]);
      }

      if (lastDayPlaces && lastDayPlaces.length > 0 && (selectedDay === null || selectedDay === totalDaysCount)) {
        const endPt = lastDayPlaces[lastDayPlaces.length - 1];
        const returnLine = L.polyline(
          [
            [endPt.lat, endPt.lng],
            [originCoords.lat, originCoords.lng],
          ],
          {
            color: '#57534e',
            weight: 2.5,
            opacity: 0.7,
            dashArray: '5, 7',
          }
        );
        linesLayer.addLayer(returnLine);
      }
    }

    // Fit map bounds with comfortable padding
    if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [45, 45], maxZoom: 15 });
    }
  }, [filteredPlaces, destinationCoords, trip, selectedDay, showDiningLayer, showStaysLayer]);

  // Recenter button action
  const handleRecenter = () => {
    const map = mapInstanceRef.current;
    if (!map) return;
    map.invalidateSize();
    if (filteredPlaces.length > 0) {
      const bounds = L.latLngBounds(filteredPlaces.map((p) => [p.lat, p.lng]));
      if (bounds.isValid()) {
        map.fitBounds(bounds, { padding: [45, 45], maxZoom: 15 });
      }
    } else if (destinationCoords) {
      map.setView([destinationCoords.lat, destinationCoords.lng], 12);
    }
  };

  const totalDays = trip.tripPlan?.length || 0;
  const hasDiningLayer = (trip.diningOptions?.length || 0) > 0;
  const hasStaysLayer = (trip.recommendedStays?.length || 0) > 0;

  return (
    <div className="flex flex-col h-full bg-white border border-stone-200/90 rounded-2xl shadow-xs overflow-hidden relative">
      {/* Top Controls & Day Selector Filter Bar */}
      <div className="px-5 py-3 border-b border-stone-200 bg-stone-50/70 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-700 flex items-center justify-center shadow-2xs">
            <Layers className="w-3.5 h-3.5" />
          </div>
          <div>
            <h3 className="text-xs font-bold text-stone-900 tracking-tight flex items-center gap-1.5">
              <span>Interactive Route & Landmarks Map</span>
              <span className="text-[10px] font-semibold text-stone-400 bg-white px-2 py-0.5 rounded-full border border-stone-200">
                {mappedPlaces.length} route stops
              </span>
            </h3>
          </div>
        </div>

        {/* Day Filter Pills + Layer Toggles */}
        <div className="flex items-center gap-1.5 flex-wrap">
          <button
            type="button"
            onClick={() => setSelectedDay(null)}
            className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
              selectedDay === null
                ? 'bg-stone-900 text-stone-100 shadow-xs'
                : 'bg-white text-stone-600 hover:bg-stone-100 border border-stone-200'
            }`}
          >
            All Days
          </button>
          {Array.from({ length: totalDays }, (_, i) => i + 1).map((dayNum) => {
            const count = mappedPlaces.filter((p) => p.dayNumber === dayNum).length;
            const isSelected = selectedDay === dayNum;
            const color = getDayColor(dayNum);

            return (
              <button
                key={dayNum}
                type="button"
                onClick={() => setSelectedDay(dayNum)}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-all cursor-pointer ${
                  isSelected
                    ? `${color.bg} text-white shadow-xs`
                    : `bg-white ${color.text} hover:bg-stone-100 border ${color.border}`
                }`}
              >
                <span>D{dayNum}</span>
                <span className={`text-[10px] px-1 rounded-full ${isSelected ? 'bg-white/20 text-white' : 'bg-stone-100 text-stone-600'}`}>
                  {count}
                </span>
              </button>
            );
          })}

          {hasDiningLayer && (
            <button
              type="button"
              onClick={() => setShowDiningLayer((prev) => !prev)}
              className={`px-2.5 py-1 rounded-lg text-xs font-semibold inline-flex items-center gap-1 transition-all cursor-pointer border ${
                showDiningLayer
                  ? 'bg-teal-600 text-white border-teal-700 shadow-xs'
                  : 'bg-white text-teal-800 border-teal-200 hover:bg-teal-50'
              }`}
              title="Toggle Flexible Places to Eat layer"
            >
              <Utensils className="w-3 h-3" />
              <span>Eat ({trip.diningOptions?.length})</span>
            </button>
          )}

          {hasStaysLayer && (
            <button
              type="button"
              onClick={() => setShowStaysLayer((prev) => !prev)}
              className={`px-2.5 py-1 rounded-lg text-xs font-semibold inline-flex items-center gap-1 transition-all cursor-pointer border ${
                showStaysLayer
                  ? 'bg-indigo-800 text-white border-indigo-900 shadow-xs'
                  : 'bg-white text-indigo-800 border-indigo-200 hover:bg-indigo-50'
              }`}
              title="Toggle Recommended Stay Hubs layer"
            >
              <BedDouble className="w-3 h-3" />
              <span>Stays ({trip.recommendedStays?.length})</span>
            </button>
          )}

          <button
            type="button"
            onClick={handleRecenter}
            className="p-1 rounded-lg bg-white border border-stone-200 text-stone-600 hover:text-stone-900 hover:bg-stone-100 transition-colors ml-1 cursor-pointer"
            title="Reset Map View / Fit All Bounds"
          >
            <Maximize className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Geocode warning banner if any */}
      {geocodeError && (
        <div className="px-4 py-2 bg-amber-50 border-b border-amber-200/80 text-amber-800 text-[11px] flex items-center gap-2">
          <AlertCircle className="w-3.5 h-3.5 text-amber-600 shrink-0" />
          <span>Geocoding failed — displaying fallback/no pins ({geocodeError}).</span>
        </div>
      )}

      {/* Map Container */}
      <div className="relative flex-1 min-h-[480px] w-full">
        <div ref={mapContainerRef} className="absolute inset-0 z-0 h-full w-full" />

        {/* Loading Overlay */}
        {isLoadingCoords && (
          <div className="absolute inset-0 bg-white/75 backdrop-blur-[2px] z-10 flex flex-col items-center justify-center gap-2">
            <div className="w-6 h-6 border-2 border-amber-600 border-t-transparent rounded-full animate-spin" />
            <span className="text-xs font-semibold text-stone-700">Resolving place coordinates & routes...</span>
          </div>
        )}

        {/* Legend Badge Overlay */}
        <div className="absolute bottom-3 left-3 z-10 bg-white/95 backdrop-blur-xs border border-stone-200 rounded-xl px-3 py-2 shadow-xs text-[11px] max-w-xs space-y-1 hidden sm:block">
          <div className="font-bold text-stone-800 text-[10px] uppercase tracking-wider mb-1">
            Map Legend
          </div>
          <div className="flex items-center gap-2 text-stone-600">
            <span className="w-3 h-3 rounded-full bg-amber-600 inline-block shrink-0" />
            <span>Route Stops (D1, D2…)</span>
          </div>
          <div className="flex items-center gap-2 text-stone-600">
            <span className="w-3.5 h-3.5 rounded bg-teal-600 text-white text-[9px] inline-flex items-center justify-center shrink-0">🍽</span>
            <span>Places to Eat (Separate • Anytime)</span>
          </div>
          {hasStaysLayer && (
            <div className="flex items-center gap-2 text-stone-600">
              <span className="w-3.5 h-3.5 rounded bg-indigo-800 text-white text-[9px] inline-flex items-center justify-center shrink-0">🏨</span>
              <span>Recommended Stay Hubs</span>
            </div>
          )}
          <div className="flex items-center gap-2 text-stone-600">
            <span className="w-4 border-b-2 border-dashed border-stone-500 inline-block" />
            <span>Return Leg to Gateway</span>
          </div>
        </div>
      </div>
    </div>
  );
};
