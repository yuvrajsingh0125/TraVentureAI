export interface AuthUser {
  id: string;
  email: string;
  name?: string | null;
}

export interface AuthTokenResponse {
  accessToken: string;
  tokenType: string;
  expiresIn: number;
  user: AuthUser;
}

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
  active_trip_id?: string | null;
}

export interface Activity {
  place: string;
  time?: string;
  type?: string;
  reason?: string;
  lat?: number;
  lng?: number;
  geocodeSource?: string;
}

export interface Stop {
  place: string;
  time?: string;
  type?: string;
  lat?: number;
  lng?: number;
  geocodeSource?: string;
}

export interface DayPlan {
  dayNumber: number;
  dayType?: string;
  hubArea?: string;
  estimatedTravelKm?: number;
  dayRole?: string;
  activities?: Activity[];
  stops?: Stop[];
}

export interface BudgetCategory {
  category: string;
  estimatedAmount: string;
  percentage?: number;
  notes?: string;
}

export interface BudgetBreakdown {
  currency?: string;
  totalEstimate?: string;
  summary?: string;
  categories?: BudgetCategory[];
}

export interface DiningOption {
  name: string;
  area?: string;
  dayNumbers?: number[];
  cuisine?: string;
  priceLevel?: string;
  rating?: number;
  address?: string;
  lat?: number;
  lng?: number;
  googleMapsUrl?: string;
}

export interface StayHotel {
  name: string;
  rating?: number;
  priceLevel?: string;
  address?: string;
  lat?: number;
  lng?: number;
  googleMapsUrl?: string;
}

export interface RecommendedStayHub {
  hubArea: string;
  dayNumbers?: number[];
  nightsLabel?: string;
  distanceFromPreviousKm?: number;
  reason?: string;
  centerLat?: number;
  centerLng?: number;
  hotels?: StayHotel[];
}

export interface RouteOverview {
  startHub?: string;
  endHub?: string;
  originCoords?: GeocodeResult | null;
  returnDistanceKm?: number | null;
  returnGuidance?: string;
}

export interface TripSummary {
  _id: string;
  title: string;
  destination?: string;
  origin?: string;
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
  budgetBreakdown?: BudgetBreakdown;
  diningOptions?: DiningOption[];
  recommendedStays?: RecommendedStayHub[];
  routeOverview?: RouteOverview;
  destinationCoords?: GeocodeResult;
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

export type MobileTab = 'itinerary' | 'map' | 'chat' | 'weather';

export interface WeatherLocation {
  name: string | null;
  latitude: number;
  longitude: number;
  country?: string | null;
  admin1?: string | null;
  timezone?: string | null;
}

export interface WeatherCurrent {
  temperature_c?: number | null;
  humidity_pct?: number | null;
  weather_code?: number | null;
  condition: string;
}

export interface WeatherDailyItem {
  date: string;
  condition: string;
  temp_max_c?: number | null;
  temp_min_c?: number | null;
  precipitation_prob_pct?: number | null;
}

export interface WeatherResponse {
  location: WeatherLocation;
  current: WeatherCurrent;
  daily: WeatherDailyItem[];
  provider: string;
}


