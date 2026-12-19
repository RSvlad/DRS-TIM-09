import { useCallback, useEffect, useState } from "react";
import api from "../services/api";
import { useAuth } from "./useAuth";

/**
 * Id-jevi omiljenih lokacija prijavljenog korisnika (#22), da kartice u listi znaju koje srce je popunjeno
 * bez poziva po kartici. `ids` je Set, a dok se ucitava (ili ako ucitavanje nije uspelo) null.
 * `setFavorite(locationId, isFavorite)` uskladjuje Set posle dodavanja ili uklanjanja, a `retry` ponovo ucitava posle greske.
 */
export function useFavoriteIds() {
  const { user } = useAuth();
  const userId = user ? user.id : null;
  const [ids, setIds] = useState(null);
  const [error, setError] = useState(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    setIds(null);
    setError(null);
    if (userId === null) return undefined;
    let cancelled = false;
    api.get("/locations/favorites/ids")
      .then(({ data }) => { if (!cancelled) setIds(new Set(data.ids)); })
      .catch((err) => { if (!cancelled && err.status !== 401) setError(err.message); });
    return () => { cancelled = true; };
  }, [userId, attempt]);

  const setFavorite = useCallback((locationId, isFavorite) => {
    setIds((current) => {
      if (!current) return current;
      const next = new Set(current);
      if (isFavorite) next.add(locationId);
      else next.delete(locationId);
      return next;
    });
  }, []);

  const retry = useCallback(() => {
    setError(null);
    setAttempt((n) => n + 1);
  }, []);

  return { ids, error, setFavorite, retry };
}
