export interface ChatMessage {
  role: 'user' | 'assistant' | 'system';
  content: string;
  tool_calls?: Record<string, unknown>[];
  tool_call_id?: string;
}

export interface UserLocation {
  lat: number;
  lng: number;
  accuracy?: number;
}

export interface ChatRequest {
  messages: ChatMessage[];
  trip_id?: string;
  user_location?: UserLocation;
}

export interface ChatResponse {
  role: string;
  content: string;
}

export interface Activity {
  place: string;
  time?: string;
  type?: string;
  reason?: string;
}

export interface Stop {
  place: string;
  time?: string;
  type?: string;
}

export interface DayPlan {
  dayNumber: number;
  dayType?: string;
  activities?: Activity[];
  stops?: Stop[];
}

export interface TripSummary {
  _id: string;
  title: string;
  destination?: string;
  duration?: number | string;
  budget?: string;
  status: string;
  created_at?: string | null;
  start_date?: string | null;
  end_date?: string | null;
}

export interface TripDetail extends TripSummary {
  description?: string;
  tripPlan?: DayPlan[];
}

export interface DeleteTripResponse {
  status: string;
  message: string;
  deleted_id: string;
}

export interface DeleteSessionResponse {
  status: string;
  message: string;
  deleted_id: string;
}


export interface Session {
  id: string;
  title: string;
  messages: ChatMessage[];
  activeTripId: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface GeocodeResult {
  lat: number;
  lng: number;
  name?: string;
  source: 'nominatim' | 'open-meteo' | 'destination_approx' | string;
}

export interface GeocodeBatchResponse {
  results: Record<string, GeocodeResult | null>;
  destination_coords?: GeocodeResult | null;
}

export type WorkspaceLayout = 'split' | 'chat-only' | 'itinerary-only';

