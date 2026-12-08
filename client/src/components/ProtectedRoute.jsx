import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";

/**
 * Zasticena ruta. Bez `roles` dovoljna je prijava; sa `roles` korisnik mora imati jednu od tih uloga.
 *
 *   <Route element={<ProtectedRoute roles={[ROLES.ADMINISTRATOR]} />}>
 *     <Route path="/admin" element={<AdminPage />} />
 *   </Route>
 */
export default function ProtectedRoute({ roles }) {
  const { isAuthenticated, role } = useAuth();
  const location = useLocation();

  if (!isAuthenticated) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }
  if (roles && !roles.includes(role)) {
    return <Navigate to="/zabranjeno" replace />;
  }
  return <Outlet />;
}
