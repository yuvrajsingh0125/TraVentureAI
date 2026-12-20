import React, { useState, useRef, useEffect } from 'react';
import Markdown from 'react-markdown';
import { 
  Send, 
  Sparkles, 
  Loader2, 
  Bot, 
  User, 
  Hotel, 
  Compass, 
  Navigation,
  ChevronRight,
  LocateFixed
} from 'lucide-react';
import type { ChatMessage, UserLocation } from '../types';

interface ChatPanelProps {
  messages: ChatMessage[];
  isLoading: boolean;
  userLocation?: UserLocation | null;
  onUserLocationChange?: (loc: UserLocation | null) => void;
  onSendMessage: (text: string) => Promise<void>;
  onFocusItinerary?: () => void;
  singleTripMode?: boolean;
}

const QUICK_PROMPTS = [
  { label: 'Plan 3-day Jaipur Trip', icon: Sparkles, text: 'Plan a 3-day budget trip to Jaipur for two' },
  { label: 'Find Hotels in McLeod Ganj', icon: Hotel, text: 'Find top-rated boutique hotels in McLeod Ganj' },
  { label: 'List Saved Trips', icon: Compass, text: 'What trips do I currently have saved?' },
  { label: 'Get Directions in Jaipur', icon: Navigation, text: 'Get directions from Hawa Mahal to Amber Fort in Jaipur' },
];

export const ChatPanel: React.FC<ChatPanelProps> = ({
  messages,
  isLoading,
  userLocation,
  onUserLocationChange,
  onSendMessage,
  onFocusItinerary,
  singleTripMode = false,
}) => {
  const [input, setInput] = useState('');
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [isLocating, setIsLocating] = useState(false);
  const [locationError, setLocationError] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const handleToggleLocation = () => {
    if (!onUserLocationChange) return;
    if (userLocation) {
      onUserLocationChange(null);
      setLocationError(null);
      return;
    }
    if (!navigator.geolocation) {
      setLocationError('Geolocation not supported in this browser.');
      return;
    }
    setIsLocating(true);
    setLocationError(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        onUserLocationChange({
          lat: Number(pos.coords.latitude.toFixed(6)),
          lng: Number(pos.coords.longitude.toFixed(6)),
          accuracy: Math.round(pos.coords.accuracy),
        });
        setIsLocating(false);
      },
      (err) => {
        setLocationError(err.message || 'Location permission denied.');
        setIsLocating(false);
      },
      { enableHighAccuracy: false, timeout: 8000 }
    );
  };

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  useEffect(() => {
    if (!isLoading) return;
    const startedAt = Date.now();
    const timer = window.setInterval(() => {
      setElapsedSeconds(Math.floor((Date.now() - startedAt) / 1000));
    }, 1000);
    return () => {
      clearInterval(timer);
    };
  }, [isLoading]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isLoading) return;
    setInput('');
    setElapsedSeconds(0);
    void onSendMessage(trimmed);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e);
    }
  };

  return (
    <div className="flex flex-col h-full bg-white border-r border-stone-200">
      {/* Panel Top Header */}
      <div className="px-5 py-3.5 border-b border-stone-200 flex items-center justify-between bg-stone-50/70">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-stone-900 text-white flex items-center justify-center shadow-xs">
            <Bot className="w-4 h-4 text-amber-400" />
          </div>
          <div>
            <h2 className="text-xs font-bold text-stone-900 tracking-tight flex items-center gap-1.5">
              Traventure Agent
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
            </h2>
            <p className="text-[11px] text-stone-500">Autonomous Travel Concierge</p>
          </div>
        </div>

        {onFocusItinerary && (
          <button
            type="button"
            onClick={onFocusItinerary}
            className="hidden md:flex items-center gap-1 text-[11px] font-medium text-stone-500 hover:text-stone-900 bg-stone-100 hover:bg-stone-200/70 px-2.5 py-1 rounded-md transition-colors cursor-pointer"
            title="Expand Itinerary Canvas to full view"
          >
            <span>Canvas View</span>
            <ChevronRight className="w-3 h-3" />
          </button>
        )}
      </div>

      {/* Message Stream */}
      <div className="flex-1 overflow-y-auto p-5 space-y-4">
        {messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center px-4 max-w-sm mx-auto">
            <div className="w-12 h-12 rounded-2xl bg-amber-50 border border-amber-200/80 flex items-center justify-center mb-3 text-amber-700 shadow-2xs">
              <Sparkles className="w-6 h-6" />
            </div>
            <h3 className="text-sm font-bold text-stone-900">Your AI Travel Companion</h3>
            <p className="text-xs text-stone-500 mt-1.5 leading-relaxed">
              Design multi-day adventures, discover verified hotels, culinary stops, or calculate route distances in real time.
            </p>

            <div className="mt-5 flex flex-col gap-2 w-full text-left">
              {QUICK_PROMPTS.filter((p) => !(singleTripMode && p.label === 'List Saved Trips')).map((p, idx) => {
                const Icon = p.icon;
                return (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => {
                      setElapsedSeconds(0);
                      void onSendMessage(p.text);
                    }}
                    className="group text-left text-xs p-2.5 rounded-xl border border-stone-200 hover:border-amber-400 hover:bg-amber-50/50 text-stone-700 transition-all flex items-center gap-2.5 cursor-pointer shadow-2xs"
                  >
                    <div className="w-6 h-6 rounded-md bg-stone-100 group-hover:bg-amber-100 text-stone-600 group-hover:text-amber-800 flex items-center justify-center shrink-0">
                      <Icon className="w-3.5 h-3.5" />
                    </div>
                    <span className="font-medium truncate flex-1">{p.label}</span>
                    <ChevronRight className="w-3.5 h-3.5 text-stone-400 group-hover:text-amber-700 opacity-60" />
                  </button>
                );
              })}
            </div>
          </div>
        ) : (
          messages.map((msg, idx) => {
            const isUser = msg.role === 'user';
            return (
              <div
                key={idx}
                className={`flex gap-2.5 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}
              >
                {/* Role Icon Avatar */}
                <div
                  className={`w-6 h-6 rounded-md shrink-0 flex items-center justify-center text-[10px] font-bold mt-1 ${
                    isUser
                      ? 'bg-stone-800 text-amber-300'
                      : 'bg-amber-100 text-amber-900 border border-amber-200'
                  }`}
                >
                  {isUser ? <User className="w-3.5 h-3.5" /> : <Bot className="w-3.5 h-3.5" />}
                </div>

                <div className={`flex flex-col max-w-[85%] ${isUser ? 'items-end' : 'items-start'}`}>
                  <span className="text-[10px] text-stone-400 font-semibold mb-1 px-1">
                    {isUser ? 'You' : 'Traventure'}
                  </span>

                  <div
                    className={`rounded-2xl px-4 py-3 text-xs leading-relaxed ${
                      isUser
                        ? 'bg-stone-900 text-stone-100 rounded-tr-xs shadow-xs'
                        : 'bg-stone-50 border border-stone-200/90 text-stone-800 rounded-tl-xs shadow-2xs'
                    }`}
                  >
                    {isUser ? (
                      <p className="whitespace-pre-wrap">{msg.content}</p>
                    ) : (
                      <div className="markdown-content text-stone-800 text-xs">
                        <Markdown>{msg.content}</Markdown>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            );
          })
        )}

        {isLoading && (
          <div className="flex gap-2.5 items-start">
            <div className="w-6 h-6 rounded-md bg-amber-100 text-amber-900 border border-amber-200 shrink-0 flex items-center justify-center mt-1">
              <Bot className="w-3.5 h-3.5" />
            </div>
            <div className="flex flex-col items-start">
              <span className="text-[10px] text-stone-400 font-semibold mb-1 px-1">Traventure</span>
              <div className="rounded-2xl rounded-tl-xs px-4 py-3 bg-stone-50 border border-stone-200 text-stone-600 text-xs flex items-center gap-2.5 shadow-2xs">
                <Loader2 className="w-3.5 h-3.5 animate-spin text-amber-600" />
                <span>
                  Querying travel tools & synthesizing response... ({elapsedSeconds}s)
                </span>
              </div>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Input Area */}
      <form onSubmit={handleSubmit} className="p-3.5 border-t border-stone-200 bg-stone-50/50">
        <div className="relative flex items-center">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="E.g. Plan a 3-day trip to Manali, add dinner on day 2, or find budget hotels..."
            rows={2}
            disabled={isLoading}
            className="w-full resize-none rounded-xl border border-stone-300/80 bg-white px-3.5 py-2.5 pr-11 text-xs text-stone-900 placeholder:text-stone-400 focus:border-stone-900 focus:outline-hidden focus:ring-1 focus:ring-stone-900 transition-all disabled:opacity-50 shadow-2xs"
          />
          <button
            type="submit"
            disabled={!input.trim() || isLoading}
            className="absolute right-2.5 bottom-2.5 p-2 rounded-lg bg-stone-900 text-white hover:bg-stone-800 disabled:opacity-25 disabled:hover:bg-stone-900 transition-all cursor-pointer shadow-xs"
            aria-label="Send message"
          >
            <Send className="w-3.5 h-3.5" />
          </button>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 mt-2 px-1">
          <div className="flex items-center gap-2.5">
            <span className="text-[10px] text-stone-400">Enter to send • Shift+Enter for new line</span>
            {onUserLocationChange && (
              <button
                type="button"
                onClick={handleToggleLocation}
                disabled={isLocating || isLoading}
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold border transition-colors cursor-pointer ${
                  userLocation
                    ? 'bg-emerald-50 text-emerald-800 border-emerald-200 hover:bg-emerald-100'
                    : 'bg-white text-stone-500 border-stone-200 hover:text-stone-800 hover:border-stone-300'
                }`}
                title={
                  userLocation
                    ? `Sharing coordinates (${userLocation.lat}, ${userLocation.lng}) — click to turn off`
                    : 'Share current GPS location for "near me" discovery'
                }
              >
                <LocateFixed className={`w-3 h-3 ${isLocating ? 'animate-pulse text-amber-600' : ''}`} />
                <span>
                  {isLocating
                    ? 'Locating...'
                    : userLocation
                      ? 'Location Active'
                      : 'Share Location'}
                </span>
              </button>
            )}
            {locationError && (
              <span className="text-[10px] text-rose-600">{locationError}</span>
            )}
          </div>
          {messages.length > 0 && !singleTripMode && (
            <button
              type="button"
              onClick={() => onSendMessage('What trips do I currently have saved?')}
              className="text-[10px] text-amber-700 hover:text-amber-800 font-semibold hover:underline cursor-pointer"
            >
              Saved Trips Summary
            </button>
          )}
        </div>
      </form>
    </div>
  );
};
