import { QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { createBrowserRouter, RouterProvider } from "react-router";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { SessionBootstrap } from "@/features/auth/SessionBootstrap";
import { createQueryClient } from "@/services/query-client";
import { useApplyTheme } from "@/stores/theme";
import { routes } from "./routes";

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(createQueryClient);
  useApplyTheme();
  return (
    <QueryClientProvider client={client}>
      <TooltipProvider delayDuration={300}>
        <SessionBootstrap>{children}</SessionBootstrap>
        <Toaster />
      </TooltipProvider>
    </QueryClientProvider>
  );
}

const router = createBrowserRouter(routes);

export default function App() {
  return (
    <Providers>
      <RouterProvider router={router} />
    </Providers>
  );
}
