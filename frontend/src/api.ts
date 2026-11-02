import type { ChatMessage, ChatResponse, TripDetail, TripSummary } from './types';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

export async function sendChat(
  messages: ChatMessage[],
  tripId?: string | null
): Promise<ChatResponse> {
  const payload: { messages: ChatMessage[]; trip_id?: string } = { messages };
  if (tripId) {
    payload.trip_id = tripId;
  }
  const res = await fetch(`${API_BASE}/api/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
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
