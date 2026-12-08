import { createContext, useCallback, useEffect, useMemo, useState } from "react";
import api, { setUnauthorizedHandler } from "../services/api";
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

  /** Brise sesiju samo na klijentu (koristi se i kad server vec smatra sesiju isteklom). */
  const clearLocalSession = useCallback(() => {
    clearSession();
    setToken(null);
    setUser(null);
  }, []);

  /**
   * Odjava: server stavlja token na crnu listu (#5), pa se stanje na klijentu cisti uvek, i kad server ne odgovori.
   * 401 znaci da token vec ne vazi, pa nema sta da se opoziva i nema poruke.
   */
  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout", null, { skipSessionExpired: true });
    } catch (err) {
      if (err.status !== 401) {
        toast.error("Odjavljeni ste na ovom uredjaju, ali server nije potvrdio odjavu.");
      }
    } finally {
      clearLocalSession();
    }
  }, [clearLocalSession, toast]);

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
      clearLocalSession();
      toast.error("Sesija je istekla. Prijavite se ponovo.");
    });
  }, [clearLocalSession, toast]);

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
