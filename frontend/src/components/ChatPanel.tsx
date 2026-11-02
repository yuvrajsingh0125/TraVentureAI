import React, { useState, useRef, useEffect } from 'react';
import { Send, Sparkles, Loader2, Compass } from 'lucide-react';
import type { ChatMessage } from '../types';

interface ChatPanelProps {
  messages: ChatMessage[];
  isLoading: boolean;
  onSendMessage: (text: string) => Promise<void>;
}

const QUICK_PROMPTS = [
  'Plan a 3-day budget trip to Jaipur',
  'Find hotels near McLeod Ganj',
  'What trips do I have saved?',
  'Get directions from Hawa Mahal to Amber Fort',
];

export const ChatPanel: React.FC<ChatPanelProps> = ({
  messages,
  isLoading,
  onSendMessage,
}) => {
  const [input, setInput] = useState('');
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isLoading]);

  useEffect(() => {
    let timer: number | undefined;
    if (isLoading) {
      setElapsedSeconds(0);
      timer = window.setInterval(() => {
        setElapsedSeconds((prev) => prev + 1);
      }, 1000);
    } else {
      setElapsedSeconds(0);
    }
    return () => {
      if (timer) clearInterval(timer);
    };
  }, [isLoading]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isLoading) return;
    setInput('');
    onSendMessage(trimmed);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e);
    }
  };

  return (
    <div className="flex flex-col h-full bg-white border-r border-stone-200">
      {/* Panel Header */}
      <div className="px-6 py-4 border-b border-stone-200 flex items-center justify-between bg-stone-50/50">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-stone-900 text-white flex items-center justify-center shadow-xs">
            <Compass className="w-4 h-4 text-amber-400" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-stone-900 tracking-tight">Traventure Agent</h2>
            <p className="text-xs text-stone-500">Autonomous Travel Concierge</p>
          </div>
        </div>
        <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-medium">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
          Connected
        </div>
      </div>

      {/* Message Stream */}
      <div className="flex-1 overflow-y-auto p-6 space-y-4">
        {messages.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center px-4 max-w-sm mx-auto">
            <div className="w-12 h-12 rounded-xl bg-amber-50 border border-amber-200/60 flex items-center justify-center mb-4 text-amber-700">
              <Sparkles className="w-6 h-6" />
            </div>
            <h3 className="text-base font-semibold text-stone-900">Where are you heading next?</h3>
            <p className="text-xs text-stone-500 mt-1.5 leading-relaxed">
              Ask for personalized multi-day itineraries, verified hotels, local culinary spots, or live road routes.
            </p>
            <div className="mt-6 flex flex-col gap-2 w-full">
              {QUICK_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => onSendMessage(prompt)}
                  className="text-left text-xs px-3.5 py-2.5 rounded-lg border border-stone-200 hover:border-amber-400 hover:bg-amber-50/40 text-stone-700 transition-colors cursor-pointer"
                >
                  "{prompt}"
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg, idx) => {
            const isUser = msg.role === 'user';
            return (
              <div
                key={idx}
                className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}
              >
                <div className="text-[10px] uppercase tracking-wider font-semibold text-stone-400 mb-1 px-1">
                  {isUser ? 'You' : 'Traventure'}
                </div>
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
                    isUser
                      ? 'bg-stone-900 text-stone-100 rounded-br-xs shadow-xs'
                      : 'bg-stone-50 border border-stone-200 text-stone-800 rounded-bl-xs'
                  }`}
                >
                  {msg.content}
                </div>
              </div>
            );
          })
        )}

        {isLoading && (
          <div className="flex flex-col items-start">
            <div className="text-[10px] uppercase tracking-wider font-semibold text-stone-400 mb-1 px-1">
              Traventure
            </div>
            <div className="rounded-2xl rounded-bl-xs px-4 py-3 bg-stone-50 border border-stone-200 text-stone-600 text-sm flex items-center gap-3">
              <Loader2 className="w-4 h-4 animate-spin text-amber-600" />
              <span>
                Consulting tools & crafting response... ({elapsedSeconds}s)
              </span>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Input Box */}
      <form onSubmit={handleSubmit} className="p-4 border-t border-stone-200 bg-stone-50/30">
        <div className="relative flex items-center">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Plan a trip, add a museum on day 2, or find hotels..."
            rows={2}
            disabled={isLoading}
            className="w-full resize-none rounded-xl border border-stone-200 bg-white px-4 py-3 pr-12 text-sm text-stone-900 placeholder:text-stone-400 focus:border-stone-900 focus:outline-hidden focus:ring-1 focus:ring-stone-900 transition-all disabled:opacity-50"
          />
          <button
            type="submit"
            disabled={!input.trim() || isLoading}
            className="absolute right-3 bottom-3 p-2 rounded-lg bg-stone-900 text-white hover:bg-stone-800 disabled:opacity-30 disabled:hover:bg-stone-900 transition-all cursor-pointer"
            aria-label="Send message"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
        <div className="flex items-center justify-between mt-2 px-1">
          <span className="text-[11px] text-stone-400">Press Enter to send, Shift+Enter for new line</span>
          {messages.length > 0 && (
            <button
              type="button"
              onClick={() => onSendMessage('What trips do I currently have?')}
              className="text-[11px] text-amber-700 hover:text-amber-800 font-medium hover:underline"
            >
              List all trips
            </button>
          )}
        </div>
      </form>
    </div>
  );
};

