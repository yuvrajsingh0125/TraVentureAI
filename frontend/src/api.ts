import type { 
  ChatMessage, 
  ChatRequest,
  ChatResponse, 
  DayPlan,
  TripDetail, 
  TripSummary, 
  DeleteTripResponse,
  Session,
  DeleteSessionResponse,
  GeocodeBatchResponse,
  UserLocation,
} from './types';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

export interface SendChatOptions {
  apiBaseOverride?: string;
  authToken?: string;
}

export async function sendChat(
  messages: ChatMessage[],
  tripId?: string | null,
  userLocation?: UserLocation | null,
  options?: SendChatOptions
): Promise<ChatResponse> {
  const payload: ChatRequest = { messages };
  if (tripId) {
    payload.trip_id = tripId;
  }
  if (userLocation) {
    payload.user_location = userLocation;
  }

  const isEmbedded = Boolean(options?.authToken || options?.apiBaseOverride !== undefined);
  const rawBase = isEmbedded ? (options?.apiBaseOverride ?? API_BASE) : API_BASE;
  const baseUrl = rawBase.replace(/\/+$/, '');
  const endpoint = isEmbedded
    ? `${baseUrl}/api/trips/${encodeURIComponent(tripId || 'new')}/chat`
    : `${baseUrl}/api/chat`;

  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (options?.authToken) {
    headers.Authorization = `Bearer ${options.authToken}`;
  }

  const res = await fetch(endpoint, {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const errorText = await res.text();
    throw new Error(`Chat request failed (${res.status}): ${errorText}`);
  }
  return res.json();
}

export async function fetchTrips(): Promise<TripSummary[]> {
  const res = await fetch(`${API_BASE}/api/trips`);
  if (!res.ok) {
    throw new Error(`Failed to fetch trips (${res.status})`);
  }
  return res.json();
}

export async function fetchTripDetail(tripId: string): Promise<TripDetail> {
  const res = await fetch(`${API_BASE}/api/trips/${tripId}`);
  if (!res.ok) {
    throw new Error(`Failed to fetch trip details (${res.status})`);
  }
  return res.json();
}

export async function updateTripPlan(tripId: string, tripPlan: DayPlan[]): Promise<TripDetail> {
  const res = await fetch(`${API_BASE}/api/trips/${tripId}/plan`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ tripPlan }),
  });
  if (!res.ok) {
    const errorText = await res.text();
    throw new Error(`Failed to update trip plan (${res.status}): ${errorText}`);
  }
  return res.json();
}

export async function deleteTrip(tripId: string): Promise<DeleteTripResponse> {
  const res = await fetch(`${API_BASE}/api/trips/${tripId}`, {
    method: 'DELETE',
  });
  if (!res.ok) {
    let errorDetail = res.statusText;
    try {
      const errorJson = await res.json();
      if (errorJson && errorJson.detail) {
        errorDetail = errorJson.detail;
      }
    } catch {
      // Fallback to res.statusText if body is not JSON
    }
    throw new Error(`Failed to delete trip (${res.status}): ${errorDetail}`);
  }
  return res.json();
}

export async function fetchSessions(): Promise<Session[]> {
  const res = await fetch(`${API_BASE}/api/sessions`);
  if (!res.ok) {
    let errorDetail = res.statusText;
    try {
      const errorJson = await res.json();
      if (errorJson && errorJson.detail) {
        errorDetail = errorJson.detail;
      }
    } catch {
      // Fallback
    }
    throw new Error(`Failed to fetch sessions (${res.status}): ${errorDetail}`);
  }
  return res.json();
}

export async function getSession(id: string): Promise<Session> {
  const res = await fetch(`${API_BASE}/api/sessions/${encodeURIComponent(id)}`);
  if (!res.ok) {
    let errorDetail = res.statusText;
    try {
      const errorJson = await res.json();
      if (errorJson && errorJson.detail) {
        errorDetail = errorJson.detail;
      }
    } catch {
      // Fallback
    }
    throw new Error(`Failed to get session (${res.status}): ${errorDetail}`);
  }
  return res.json();
}

export async function saveSession(session: Session): Promise<Session> {
  const res = await fetch(`${API_BASE}/api/sessions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(session),
  });
  if (!res.ok) {
    let errorDetail = res.statusText;
    try {
      const errorJson = await res.json();
      if (errorJson && errorJson.detail) {
        errorDetail = errorJson.detail;
      }
    } catch {
      // Fallback
    }
    throw new Error(`Failed to save session (${res.status}): ${errorDetail}`);
  }
  return res.json();
}

export async function deleteSession(id: string): Promise<DeleteSessionResponse> {
  const res = await fetch(`${API_BASE}/api/sessions/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  });
  if (!res.ok) {
    let errorDetail = res.statusText;
    try {
      const errorJson = await res.json();
      if (errorJson && errorJson.detail) {
        errorDetail = errorJson.detail;
      }
    } catch {
      // Fallback
    }
    throw new Error(`Failed to delete session (${res.status}): ${errorDetail}`);
  }
  return res.json();
}

export async function batchGeocode(
  places: string[],
  destination?: string,
  tripId?: string
): Promise<GeocodeBatchResponse> {
  const res = await fetch(`${API_BASE}/api/geocode/batch`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ places, destination, ...(tripId ? { trip_id: tripId } : {}) }),
  });
  if (!res.ok) {
    throw new Error(`Failed to batch geocode (${res.status})`);
  }
  return res.json();
}


