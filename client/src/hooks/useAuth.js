import { useContext } from "react";
import { AuthContext } from "../context/AuthContext";

/** const { user, role, isAuthenticated, login, logout } = useAuth(); */
export function useAuth() {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth mora biti unutar AuthProvider-a.");
  return auth;
}
