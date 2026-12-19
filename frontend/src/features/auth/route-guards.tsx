import { Navigate, Outlet, useLocation } from "react-router";
import { Spinner } from "@/components/ui/spinner";
import { useAuthStore } from "@/stores/auth";

function FullPageLoader() {
  return (
    <div className="grid min-h-dvh place-items-center">
      <Spinner className="size-6 text-muted-foreground" label="Loading LifeOS" />
    </div>
  );
}

/** Renders children only for signed-in users; otherwise redirects to /login. */
export function ProtectedRoute() {
  const status = useAuthStore((s) => s.status);
  const location = useLocation();
  if (status === "unknown") return <FullPageLoader />;
  if (status === "anonymous") {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }
  return <Outlet />;
}

/** Sends signed-in users away from the login and register pages. */
export function PublicOnlyRoute() {
  const status = useAuthStore((s) => s.status);
  if (status === "unknown") return <FullPageLoader />;
  if (status === "authenticated") return <Navigate to="/" replace />;
  return <Outlet />;
}
