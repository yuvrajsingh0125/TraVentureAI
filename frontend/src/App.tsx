import React, { useState, useEffect, useCallback } from 'react';
import { ChatPanel } from './components/ChatPanel';
import { ItineraryPanel } from './components/ItineraryPanel';
import { sendChat, fetchTrips, fetchTripDetail } from './api';
import type { ChatMessage, TripDetail, TripSummary } from './types';
import { Compass } from 'lucide-react';

export const App: React.FC = () => {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [trips, setTrips] = useState<TripSummary[]>([]);
  const [activeTripId, setActiveTripId] = useState<string | null>(null);
  const [activeTrip, setActiveTrip] = useState<TripDetail | null>(null);

  const [isLoadingChat, setIsLoadingChat] = useState<boolean>(false);
  const [isLoadingTrips, setIsLoadingTrips] = useState<boolean>(false);
  const [isLoadingDetail, setIsLoadingDetail] = useState<boolean>(false);

  // Load specific trip detail
  const selectTrip = useCallback(async (tripId: string) => {
    setActiveTripId(tripId);
    setIsLoadingDetail(true);
    try {
      const detail = await fetchTripDetail(tripId);
      setActiveTrip(detail);
    } catch (err) {
      console.error('Failed to load trip detail:', err);
    } finally {
      setIsLoadingDetail(false);
    }
  }, []);

  // Fetch all trips and optionally select initial/newest
  const loadTrips = useCallback(async (preferredTripId?: string) => {
    setIsLoadingTrips(true);
    try {
      const list = await fetchTrips();
      setTrips(list);

      if (list.length > 0) {
        // If preferred specified and exists, select it
        if (preferredTripId && list.some((t) => t._id === preferredTripId)) {
          await selectTrip(preferredTripId);
        } else if (activeTripId && list.some((t) => t._id === activeTripId)) {
          // Re-fetch currently active trip to keep in sync
          await selectTrip(activeTripId);
        } else {
          // Default to latest trip
          const latest = list[list.length - 1];
          await selectTrip(latest._id);
        }
      } else {
        setActiveTrip(null);
        setActiveTripId(null);
      }
    } catch (err) {
      console.error('Failed to fetch trips:', err);
    } finally {
      setIsLoadingTrips(false);
    }
  }, [activeTripId, selectTrip]);

  // Initial load on mount
  useEffect(() => {
    loadTrips();
  }, []);

  // Chat Submission Handler
  const handleSendMessage = async (text: string) => {
    const userMessage: ChatMessage = { role: 'user', content: text };
    const nextMessages = [...messages, userMessage];
    setMessages(nextMessages);
    setIsLoadingChat(true);

    try {
      const previousTripCount = trips.length;
      const response = await sendChat(nextMessages);
      const assistantMessage: ChatMessage = {
        role: 'assistant',
        content: response.content,
      };
      setMessages([...nextMessages, assistantMessage]);

      // Re-sync trips and itinerary after chat completion
      // Check if a new trip was generated
      const freshTrips = await fetchTrips();
      setTrips(freshTrips);

      if (freshTrips.length > previousTripCount) {
        // A new trip was inserted, select the newest
        const newestTrip = freshTrips[freshTrips.length - 1];
        await selectTrip(newestTrip._id);
      } else if (activeTripId) {
        // Re-fetch current trip to reflect potential updates
        await selectTrip(activeTripId);
      }
    } catch (err) {
      const errorMessage =
        err instanceof Error ? err.message : 'Unknown network error';
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: `⚠️ Failed to get a response: ${errorMessage}. Please check that the FastAPI backend is running on port 8000.`,
        },
      ]);
    } finally {
      setIsLoadingChat(false);
    }
  };

  return (
    <div className="flex flex-col h-screen w-screen bg-stone-100 overflow-hidden text-stone-900 font-sans">
      {/* Top Navbar */}
      <header className="h-13 bg-white border-b border-stone-200 px-6 flex items-center justify-between z-10 shrink-0">
        <div className="flex items-center gap-3">
          <div className="w-7 h-7 rounded-lg bg-stone-900 flex items-center justify-center text-amber-400">
            <Compass className="w-4 h-4" />
          </div>
          <span className="font-bold text-base tracking-tight text-stone-900">
            TraVenture<span className="text-amber-600 font-medium ml-0.5">AI</span>
          </span>
          <span className="hidden sm:inline-block text-xs text-stone-400 border-l border-stone-200 pl-3">
            Autonomous Travel Intelligence & Itinerary Engine
          </span>
        </div>

        <div className="flex items-center gap-4 text-xs">
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-emerald-500" />
            <span className="text-stone-600 font-medium">FastAPI Engine</span>
          </div>
          <span className="text-stone-300">|</span>
          <span className="text-stone-500">MongoDB Atlas Synced</span>
        </div>
      </header>

      {/* Main Workspace Split-Screen */}
      <main className="flex-1 flex flex-col md:flex-row overflow-hidden">
        {/* Left Panel: Conversational Concierge (42% width) */}
        <section className="w-full md:w-[42%] lg:w-[40%] xl:w-[38%] h-1/2 md:h-full shrink-0">
          <ChatPanel
            messages={messages}
            isLoading={isLoadingChat}
            onSendMessage={handleSendMessage}
          />
        </section>

        {/* Right Panel: Active Itinerary Canvas (58% width) */}
        <section className="w-full md:w-[58%] lg:w-[60%] xl:w-[62%] h-1/2 md:h-full">
          <ItineraryPanel
            trips={trips}
            activeTrip={activeTrip}
            activeTripId={activeTripId}
            isLoadingTrips={isLoadingTrips}
            isLoadingDetail={isLoadingDetail}
            onSelectTrip={selectTrip}
            onRefresh={() => loadTrips(activeTripId || undefined)}
          />
        </section>
      </main>
    </div>
  );
};

export default App;
