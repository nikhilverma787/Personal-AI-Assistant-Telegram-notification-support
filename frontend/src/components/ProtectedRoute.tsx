import { observer } from "mobx-react-lite";
import { useEffect, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useStores } from "../hooks/useStores";

export const ProtectedRoute = observer(function ProtectedRoute({
  children,
}: {
  children: ReactNode;
}) {
  const { authStore } = useStores();
  const location = useLocation();

  useEffect(() => {
    void authStore.initialize();
  }, [authStore]);

  if (!authStore.isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <>{children}</>;
});
