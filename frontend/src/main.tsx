import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import "./index.css";
import { useSession } from "./store/session";

const client = new QueryClient({ defaultOptions: { queries: { retry: 1 } } });

// Never show one account's cached data to another.
useSession.subscribe((state, previous) => {
  if (previous.user && state.user?.id !== previous.user.id) client.clear();
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
