import type {
  AuthTokenResponse,
  AuthUser,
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
  WeatherResponse,
} from './types';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

// In-memory access token only (never stored in localStorage/sessionStorage)
let _accessToken: string | null = null;
let _refreshInFlight: Promise<AuthTokenResponse | null> | null = null;
let _onUnauthorized: (() => void) | null = null;

// Client-side geocode cache & in-flight deduplication (cleared on sign-out)
export const clientCoordCache = new Map<
  string,
  { results: Record<string, GeocodeBatchResponse['results'][string]>; destinationCoords: GeocodeBatchResponse['destination_coords'] | null }
>();
export const inflightGeocodeBatch = new Map<string, Promise<GeocodeBatchResponse>>();

export function clearClientGeoCache(): void {
  clientCoordCache.clear();
  inflightGeocodeBatch.clear();
}

export function setAccessToken(token: string | null): void {
  _accessToken = token;
}

export function getAccessToken(): string | null {
  return _accessToken;
}

export function setOnUnauthorized(handler: (() => void) | null): void {
  _onUnauthorized = handler;
}

async function parseErrorMessage(res: Response, fallback: string): Promise<string> {
  try {
    const data = await res.json();
    if (data && typeof data.detail === 'string') {
      return data.detail;
    }
  } catch {
    // Non-JSON response body
  }
  return `${fallback} (${res.status})`;
}

export async function refreshSession(): Promise<AuthTokenResponse | null> {
  if (_refreshInFlight) {
    return _refreshInFlight;
  }

  _refreshInFlight = (async () => {
    try {
      const res = await fetch(`${API_BASE}/api/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
      });
      if (!res.ok) {
        _accessToken = null;
        return null;
      }
      const data: AuthTokenResponse = await res.json();
      _accessToken = data.accessToken;
      return data;
    } catch {
      return null;
    } finally {
      _refreshInFlight = null;
    }
  })();

  return _refreshInFlight;
}

export async function registerUser(
  email: string,
  password: string,
  name?: string
): Promise<AuthTokenResponse> {
  const res = await fetch(`${API_BASE}/api/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ email, password, ...(name?.trim() ? { name: name.trim() } : {}) }),
  });
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, 'Registration failed'));
  }
  const data: AuthTokenResponse = await res.json();
  _accessToken = data.accessToken;
  return data;
}

export async function loginUser(email: string, password: string): Promise<AuthTokenResponse> {
  const res = await fetch(`${API_BASE}/api/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, 'Sign in failed'));
  }
  const data: AuthTokenResponse = await res.json();
  _accessToken = data.accessToken;
  return data;
}

export async function logoutUser(): Promise<void> {
  _accessToken = null;
  try {
    await fetch(`${API_BASE}/api/auth/logout`, {
      method: 'POST',
      credentials: 'include',
    });
  } catch {
    // Best-effort server cookie revocation
  }
}

export async function fetchCurrentUser(): Promise<AuthUser> {
  const res = await apiFetch(`${API_BASE}/api/auth/me`);
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, 'Failed to fetch current user'));
  }
  return res.json();
}

async function apiFetch(input: string, init: RequestInit = {}, retryOn401: boolean = true): Promise<Response> {
  const headers = new Headers(init.headers);
  if (_accessToken) {
    headers.set('Authorization', `Bearer ${_accessToken}`);
  }

  const res = await fetch(input, {
    ...init,
    headers,
    credentials: 'include',
  });

  if (res.status === 401 && retryOn401) {
    const refreshed = await refreshSession();
    if (refreshed?.accessToken) {
      const retryHeaders = new Headers(init.headers);
      retryHeaders.set('Authorization', `Bearer ${refreshed.accessToken}`);
      return fetch(input, {
        ...init,
        headers: retryHeaders,
        credentials: 'include',
      });
    }
    _accessToken = null;
    _onUnauthorized?.();
  }

  return res;
}

export async function sendChat(
  messages: ChatMessage[],
  tripId?: string | null,
  userLocation?: UserLocation | null
): Promise<ChatResponse> {
  const payload: ChatRequest = { messages };
  if (tripId) {
    payload.trip_id = tripId;
  }
  if (userLocation) {
    payload.user_location = userLocation;
  }
  const res = await apiFetch(`${API_BASE}/api/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, 'Chat request failed'));
  }
  return res.json();
}

export async function fetchTrips(): Promise<TripSummary[]> {
  const res = await apiFetch(`${API_BASE}/api/trips`);
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, 'Failed to fetch trips'));
  }
  return res.json();
}

export async function fetchTripDetail(tripId: string): Promise<TripDetail> {
  const res = await apiFetch(`${API_BASE}/api/trips/${encodeURIComponent(tripId)}`);
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, 'Failed to fetch trip details'));
  }
  return res.json();
}

export async function updateTripPlan(tripId: string, tripPlan: DayPlan[]): Promise<TripDetail> {
  const res = await apiFetch(`${API_BASE}/api/trips/${encodeURIComponent(tripId)}/plan`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ tripPlan }),
  });
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, 'Failed to update trip plan'));
  }
  return res.json();
}

export async function deleteTrip(tripId: string): Promise<DeleteTripResponse> {
  const res = await apiFetch(`${API_BASE}/api/trips/${encodeURIComponent(tripId)}`, {
    method: 'DELETE',
  });
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, 'Failed to delete trip'));
  }
  return res.json();
}

export async function fetchSessions(): Promise<Session[]> {
  const res = await apiFetch(`${API_BASE}/api/sessions`);
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, 'Failed to fetch sessions'));
  }
  return res.json();
}

export async function getSession(id: string): Promise<Session> {
  const res = await apiFetch(`${API_BASE}/api/sessions/${encodeURIComponent(id)}`);
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, 'Failed to get session'));
  }
  return res.json();
}

export async function saveSession(session: Session): Promise<Session> {
  const res = await apiFetch(`${API_BASE}/api/sessions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(session),
  });
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, 'Failed to save session'));
  }
  return res.json();
}

export async function deleteSession(id: string): Promise<DeleteSessionResponse> {
  const res = await apiFetch(`${API_BASE}/api/sessions/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  });
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, 'Failed to delete session'));
  }
  return res.json();
}

export async function batchGeocode(
  places: string[],
  destination?: string,
  tripId?: string
): Promise<GeocodeBatchResponse> {
  const res = await apiFetch(`${API_BASE}/api/geocode/batch`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ places, destination, ...(tripId ? { trip_id: tripId } : {}) }),
  });
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, 'Failed to batch geocode'));
  }
  return res.json();
}

export async function fetchWeather(destination: string, days: number = 5): Promise<WeatherResponse> {
  const query = encodeURIComponent(destination.trim());
  const res = await apiFetch(`${API_BASE}/api/providers/weather?destination=${query}&days=${days}`);
  if (!res.ok) {
    throw new Error(await parseErrorMessage(res, 'Failed to fetch weather forecast'));
  }
  return res.json();
}
