import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router-dom";
import { App } from "@/app/App";
import { ThemeProvider } from "./components/ThemeProvider";
import { SessionWatcher } from "./features/auth/session";
import "./index.css";

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 5_000, refetchOnWindowFocus: false, retry: 1 } },
});

// A data router, which blocking navigation needs; the routes themselves are declared in `App`.
const router = createBrowserRouter([
  {
    path: "*",
    element: (
      <SessionWatcher>
        <App />
      </SessionWatcher>
    ),
  },
]);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </ThemeProvider>
  </StrictMode>,
);
