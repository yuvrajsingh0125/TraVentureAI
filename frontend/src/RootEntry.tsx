import React, { lazy, Suspense } from 'react';

const App = lazy(() => import('./App.tsx'));
const EmbedChatApp = lazy(() => import('./EmbedChatApp.tsx'));

const isEmbedChat =
  new URLSearchParams(window.location.search).get('embed') === 'chat' ||
  window.location.pathname === '/embed/chat';

export const RootEntry: React.FC = () => (
  <Suspense
    fallback={
      <div className="h-screen w-screen flex items-center justify-center bg-stone-50 text-xs text-stone-500">
        Loading TraVenture...
      </div>
    }
  >
    {isEmbedChat ? <EmbedChatApp /> : <App />}
  </Suspense>
);

export default RootEntry;
