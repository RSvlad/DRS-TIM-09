import { createContext, useCallback, useEffect, useMemo, useState } from "react";
import { setUnauthorizedHandler } from "../services/api";
import { clearSession, getStoredUser, getToken, saveSession } from "../services/tokenStore";
import { connectSocket, disconnectSocket } from "../services/socket";
import { useToast } from "../hooks/useToast";

export const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const toast = useToast();
  const [token, setToken] = useState(getToken);
  const [user, setUser] = useState(getStoredUser);

  /** Poziva se nakon uspesne prijave (#4) sa tokenom i korisnikom iz odgovora engine-a. */
  const login = useCallback((newToken, newUser) => {
    saveSession(newToken, newUser);
    setToken(newToken);
    setUser(newUser);
  }, []);

  /** Lokalna odjava. Crna lista tokena na serveru (#5) dodaje se u logout poziv kada engine bude imao tu rutu. */
  const logout = useCallback(() => {
    clearSession();
    setToken(null);
    setUser(null);
  }, []);

  /** Azurira prikazane podatke korisnika (npr. nakon izmene profila). */
  const updateUser = useCallback((changes) => {
    setUser((current) => {
      const next = { ...current, ...changes };
      saveSession(getToken(), next);
      return next;
    });
  }, []);

  // Deljena WebSocket konekcija prati sesiju.
  useEffect(() => {
    if (token) connectSocket(token);
    else disconnectSocket();
  }, [token]);

  // Istekla sesija (401 uz token) odjavljuje korisnika; zasticene rute ga vode na prijavu.
  useEffect(() => {
    setUnauthorizedHandler(() => {
      logout();
      toast.error("Sesija je istekla. Prijavite se ponovo.");
    });
  }, [logout, toast]);

  const value = useMemo(
    () => ({
      token,
      user,
      role: user ? user.role : null,
      isAuthenticated: Boolean(token && user),
      login,
      logout,
      updateUser,
    }),
    [token, user, login, logout, updateUser]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
